"""Trains one MobileNetV3 with two heads (crop identity, wheat-seed quality) and exports it to ONNX."""
import argparse
import json
import random
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from sklearn.metrics import classification_report, confusion_matrix
from torch import nn
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import models
from torchvision.transforms import v2

SIZE = 224
MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
QUALITY_CLASSES = ["Good", "Medium", "Poor"]
CROP_CONFIDENCE_THRESHOLD = 0.5


class Images(Dataset):
    def __init__(self, rows, classes, train):
        self.rows, self.index = rows, {name: i for i, name in enumerate(classes)}
        steps = [v2.ToImage(), v2.ToDtype(torch.float32, scale=True)]
        if train:
            steps = [v2.RandomResizedCrop(SIZE, scale=(0.6, 1.0)), v2.RandomHorizontalFlip(), v2.ColorJitter(0.3, 0.3, 0.2, 0.03), *steps, v2.RandomErasing(p=0.15)]
        self.transform = v2.Compose([*steps, v2.Normalize(MEAN, STD)])

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, position):
        row = self.rows[position]
        with Image.open(row["path"]) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
        return self.transform(ImageOps.fit(image, (SIZE, SIZE), Image.Resampling.BILINEAR)), self.index[row["label"]]


class TwoHeadNet(nn.Module):
    def __init__(self, crops):
        super().__init__()
        base = models.mobilenet_v3_large(weights=models.MobileNet_V3_Large_Weights.IMAGENET1K_V2)
        self.features, self.pool = base.features, base.avgpool
        self.crop_head = nn.Sequential(nn.Dropout(0.3), nn.Linear(960, crops))
        self.quality_head = nn.Sequential(nn.Dropout(0.3), nn.Linear(960, len(QUALITY_CLASSES)))

    def embed(self, images):
        return self.pool(self.features(images)).flatten(1)

    def forward(self, images):
        embedding = self.embed(images)
        return self.crop_head(embedding), self.quality_head(embedding)


def balanced_loader(rows, classes, batch):
    counts = Counter(row["label"] for row in rows)
    sampler = WeightedRandomSampler([1 / counts[row["label"]] for row in rows], len(rows), replacement=True)
    return DataLoader(Images(rows, classes, True), batch_size=batch, sampler=sampler, num_workers=2, persistent_workers=True, drop_last=True)


def plain_loader(rows, classes, batch):
    return DataLoader(Images(rows, classes, False), batch_size=batch, num_workers=2)


@torch.no_grad()
def predict(model, loader, head, device):
    model.eval()
    truth, guesses = [], []
    for images, labels in loader:
        logits = head(model.embed(images.to(device)))
        guesses += logits.argmax(1).cpu().tolist()
        truth += labels.tolist()
    return np.array(truth), np.array(guesses)


def source_groups_ok(rows):
    seen = {}
    for row in rows:
        if seen.setdefault(row["group"], row["split"]) != row["split"]:
            raise SystemExit(f"Group {row['group']} crosses splits; refusing to train on leaked data")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=Path("manifest.json"))
    parser.add_argument("--output", type=Path, default=Path("../../backend/app/ml_models"))
    parser.add_argument("--epochs", type=int, default=14)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    manifest = json.loads(args.manifest.read_text())
    source_groups_ok(manifest["crop"])
    source_groups_ok(manifest["quality"])
    split = lambda task, name: [row for row in manifest[task] if row["split"] == name]
    crops = sorted({row["label"] for row in manifest["crop"]})
    print("device", device, "crops", len(crops), "train images", len(split("crop", "train")), len(split("quality", "train")), flush=True)

    model = TwoHeadNet(len(crops)).to(device)
    for parameter in model.features[:13].parameters():
        parameter.requires_grad = False
    backbone = [p for p in model.features.parameters() if p.requires_grad]
    heads = [*model.crop_head.parameters(), *model.quality_head.parameters()]
    optimizer = torch.optim.AdamW([{"params": heads, "lr": 1e-3}, {"params": backbone, "lr": 1e-4}], weight_decay=1e-4)
    crop_train = balanced_loader(split("crop", "train"), crops, args.batch)
    quality_train = balanced_loader(split("quality", "train"), QUALITY_CLASSES, args.batch)
    crop_val = plain_loader(split("crop", "validation"), crops, 64)
    quality_val = plain_loader(split("quality", "validation"), QUALITY_CLASSES, 64)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.epochs)
    loss_fn = nn.CrossEntropyLoss(label_smoothing=0.1)

    best_score, best_state = -1.0, None
    for epoch in range(1, args.epochs + 1):
        model.train()
        quality_batches = iter(quality_train)
        total = 0.0
        for images, labels in crop_train:
            crop_loss = loss_fn(model.crop_head(model.embed(images.to(device))), labels.to(device))
            try:
                q_images, q_labels = next(quality_batches)
            except StopIteration:
                quality_batches = iter(quality_train)
                q_images, q_labels = next(quality_batches)
            quality_loss = loss_fn(model.quality_head(model.embed(q_images.to(device))), q_labels.to(device))
            optimizer.zero_grad()
            (crop_loss + quality_loss).backward()
            optimizer.step()
            total += float(crop_loss + quality_loss)
        scheduler.step()
        truth, guess = predict(model, crop_val, model.crop_head, device)
        crop_accuracy = float((truth == guess).mean())
        truth, guess = predict(model, quality_val, model.quality_head, device)
        report = classification_report(truth, guess, labels=[0, 1, 2], output_dict=True, zero_division=0)
        quality_f1 = float(report["macro avg"]["f1-score"])
        print(f"epoch {epoch} loss {total / max(len(crop_train), 1):.3f} crop_val_acc {crop_accuracy:.3f} quality_val_macroF1 {quality_f1:.3f}", flush=True)
        if crop_accuracy + quality_f1 > best_score:
            best_score = crop_accuracy + quality_f1
            best_state = {key: value.cpu().clone() for key, value in model.state_dict().items()}

    model.load_state_dict(best_state)
    truth, guess = predict(model, plain_loader(split("crop", "test"), crops, 64), model.crop_head, device)
    crop_report = classification_report(truth, guess, labels=range(len(crops)), target_names=crops, output_dict=True, zero_division=0)
    q_truth, q_guess = predict(model, plain_loader(split("quality", "test"), QUALITY_CLASSES, 64), model.quality_head, device)
    quality_report = classification_report(q_truth, q_guess, labels=[0, 1, 2], target_names=QUALITY_CLASSES, output_dict=True, zero_division=0)

    args.output.mkdir(parents=True, exist_ok=True)
    model.to("cpu").eval()
    onnx_path = args.output / "mandi_vision.onnx"
    torch.onnx.export(model, (torch.zeros(1, 3, SIZE, SIZE),), onnx_path, input_names=["image"],
                      output_names=["crop_logits", "quality_logits"], opset_version=18, dynamo=False)
    metrics = {
        "split_method": "grouped by source photo and perceptual hash; no group crosses a split",
        "crop": {"test_images": len(truth), "accuracy": round(float((truth == guess).mean()), 4),
                 "macro_f1": round(crop_report["macro avg"]["f1-score"], 4),
                 "per_class_f1": {name: round(crop_report[name]["f1-score"], 3) for name in crops},
                 "per_class_support": {name: int(crop_report[name]["support"]) for name in crops}},
        "quality": {"test_images": len(q_truth), "accuracy": round(float((q_truth == q_guess).mean()), 4),
                    "macro_f1": round(quality_report["macro avg"]["f1-score"], 4),
                    "per_class": {name: {key: round(quality_report[name][key], 3) for key in ("precision", "recall", "f1-score", "support")} for name in QUALITY_CLASSES},
                    "confusion_matrix": confusion_matrix(q_truth, q_guess, labels=[0, 1, 2]).tolist()},
    }
    card = {"version": "mobilenetv3-twohead-v1", "input": "RGB 224x224, ImageNet normalization", "crops": crops,
            "quality_classes": QUALITY_CLASSES, "quality_applies_to": ["wheat"], "not_crop_label": "not_crop",
            "crop_confidence_threshold": CROP_CONFIDENCE_THRESHOLD, "metrics": metrics}
    onnx_path.with_suffix(".json").write_text(json.dumps(card, indent=2, ensure_ascii=False))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()

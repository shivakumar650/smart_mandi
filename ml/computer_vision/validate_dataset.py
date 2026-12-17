"""Check class folders, image decoding, and exact-image split leakage."""
import hashlib
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parent / "dataset"
SPLITS = ("train", "validation", "test")
CLASSES = ("good", "medium", "poor")
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

summary = {}
split_hashes = {split: {} for split in SPLITS}
invalid = []
for split in SPLITS:
    for category in CLASSES:
        directory = ROOT / split / category
        if not directory.is_dir():
            raise SystemExit(f"Missing class directory: {directory}")
        images = [path for path in directory.iterdir() if path.suffix.lower() in EXTENSIONS]
        summary[f"{split}/{category}"] = len(images)
        for path in images:
            try:
                with Image.open(path) as image:
                    image.verify()
                split_hashes[split][hashlib.sha256(path.read_bytes()).hexdigest()] = str(path)
            except (OSError, ValueError) as exc:
                invalid.append({"path": str(path), "error": str(exc)})

duplicate_pairs = {}
for left, right in (("train", "validation"), ("train", "test"), ("validation", "test")):
    common = split_hashes[left].keys() & split_hashes[right].keys()
    duplicate_pairs[f"{left}_{right}"] = [
        {left: split_hashes[left][digest], right: split_hashes[right][digest]}
        for digest in common
    ]
result = {"counts": summary, "total": sum(summary.values()), "invalid_images": invalid,
          "exact_duplicates_across_splits": duplicate_pairs}
print(json.dumps(result, indent=2))
if invalid or any(duplicate_pairs.values()):
    raise SystemExit(1)

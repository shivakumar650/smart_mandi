"""Builds leak-free train/validation/test manifests for the two vision tasks.

Two problems in the raw data would inflate accuracy if left alone:
  * WheatVision stores each source photo as three augmented copies, and those copies sit in different
    splits. Grouping by source photo keeps every copy in one split.
  * The public crop datasets reuse the same web images, often flipped. A perceptual hash that ignores
    flips and rotations groups these near-duplicates so none cross a split.
"""
import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageOps

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
PER_CLASS_CAP = 320
NEGATIVE_CAP = 500
WHEAT_SEED_CAP = 220
CACHE_EDGE = 256
SPLITS = {"train": 0.72, "validation": 0.13, "test": 0.15}

# Source folder name -> catalog crop key. Folders not listed (almond, coffee, apple...) are not mandi crops here.
LABELS = {
    "banana": "banana", "chilli": "chilli", "chilli pepper": "chilli", "cotton": "cotton", "gram": "gram",
    "jowar": "jowar", "jute": "jute", "maize": "maize", "corn": "maize", "sweetcorn": "maize",
    "mustard-oil": "mustard", "pearl_millet(bajra)": "bajra", "rice": "rice", "soyabean": "soybean",
    "soy beans": "soybean", "sugarcane": "sugarcane", "sunflower": "sunflower", "tomato": "tomato",
    "vigna-radiati(mung)": "moong", "wheat": "wheat", "cucumber": "cucumber", "cabbage": "cabbage",
    "capsicum": "capsicum", "bell pepper": "capsicum", "cauliflower": "cauliflower", "eggplant": "brinjal",
    "garlic": "garlic", "ginger": "ginger", "mango": "mango", "onion": "onion", "peas": "peas",
    "pomegranate": "pomegranate", "potato": "potato",
}


def perceptual_hash(path: Path) -> int | None:
    """Difference hash, reduced to the smallest value across flips and quarter turns."""
    try:
        with Image.open(path) as image:
            base = ImageOps.exif_transpose(image).convert("L").resize((9, 9), Image.Resampling.BILINEAR)
    except OSError:
        return None
    best = None
    for variant in (base, ImageOps.mirror(base)):
        for turns in range(4):
            pixels = list(variant.rotate(90 * turns).tobytes())
            bits = 0
            for row in range(8):
                for column in range(8):
                    bits = bits << 1 | (pixels[row * 9 + column] > pixels[row * 9 + column + 1])
            best = bits if best is None else min(best, bits)
    return best


def collect_crops(sources: list[Path]) -> dict[str, list[Path]]:
    found = defaultdict(list)
    for source in sources:
        for path in source.rglob("*"):
            if path.suffix.lower() in EXTENSIONS and path.is_file():
                crop = LABELS.get(path.parent.name.casefold())
                if crop:
                    found[crop].append(path)
    return found


def assign_groups(rows: list[dict], rng: random.Random) -> None:
    by_label = defaultdict(lambda: defaultdict(list))
    for row in rows:
        by_label[row["label"]][row["group"]].append(row)
    for groups in by_label.values():
        names = sorted(groups)
        rng.shuffle(names)
        total = sum(len(groups[name]) for name in names)
        assigned = 0
        for name in names:
            fraction = assigned / total
            split = "train" if fraction < SPLITS["train"] else "validation" if fraction < SPLITS["train"] + SPLITS["validation"] else "test"
            for row in groups[name]:
                row["split"] = split
            assigned += len(groups[name])


def crop_manifest(sources: list[Path], wheat_seeds: Path, negatives: Path, rng: random.Random) -> list[dict]:
    rows, seen = [], {}
    for crop, paths in sorted(collect_crops(sources).items()):
        rng.shuffle(paths)
        kept = 0
        for path in paths:
            digest = perceptual_hash(path)
            if digest is None:
                continue
            if digest in seen:
                continue  # Exact or flipped duplicate of an image already kept.
            seen[digest] = crop
            rows.append({"path": str(path), "label": crop, "group": f"{digest:x}"})
            kept += 1
            if kept >= PER_CLASS_CAP:
                break
    # Add real grain close-ups so "wheat" is not learned only from field photos. One copy per source photo.
    sources_seen = {}
    for path in sorted(wheat_seeds.rglob("*.jpg")):
        sources_seen.setdefault(source_photo(path), path)
    picks = sorted(sources_seen.items())
    rng.shuffle(picks)
    rows += [{"path": str(path), "label": "wheat", "group": f"seed-{name}"} for name, path in picks[:WHEAT_SEED_CAP]]
    images = sorted(path for path in negatives.rglob("*") if path.suffix.lower() in EXTENSIONS)
    rng.shuffle(images)
    rows += [{"path": str(path), "label": "not_crop", "group": path.stem} for path in images[:NEGATIVE_CAP]]
    assign_groups(rows, rng)
    return rows


def source_photo(path: Path) -> str:
    match = re.match(r".+?__(.+?)_jpe?g\.rf\.", path.name)
    return match.group(1) if match else path.stem


def quality_manifest(root: Path, rng: random.Random) -> list[dict]:
    rows = []
    for folder, label in (("good", "Good"), ("medium", "Medium"), ("poor", "Poor")):
        for path in root.glob(f"*/{folder}/*.jpg"):
            rows.append({"path": str(path), "label": label, "group": source_photo(path)})
    assign_groups(rows, rng)
    return rows


def cache_images(rows: list[dict], cache: Path) -> None:
    """Decoding full-size photos dominates training time, so each image is shrunk once up front."""
    cache.mkdir(parents=True, exist_ok=True)
    for row in rows:
        target = cache / (hashlib.sha1(row["path"].encode()).hexdigest() + ".jpg")
        if not target.exists():
            with Image.open(row["path"]) as image:
                ImageOps.exif_transpose(image).convert("RGB").resize(
                    fitted_size(image.size), Image.Resampling.BILINEAR
                ).save(target, quality=90)
        row["path"] = str(target)


def fitted_size(size: tuple[int, int]) -> tuple[int, int]:
    scale = CACHE_EDGE / min(size)
    return (round(size[0] * scale), round(size[1] * scale)) if scale < 1 else size


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--crop-sources", type=Path, nargs="+", required=True)
    parser.add_argument("--negatives", type=Path, required=True)
    parser.add_argument("--wheat-dataset", type=Path, default=Path(__file__).parent / "dataset")
    parser.add_argument("--output", type=Path, default=Path("manifest.json"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--cache", type=Path, help="folder for shrunken copies; makes training much faster")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    manifest = {
        "crop": crop_manifest(args.crop_sources, args.wheat_dataset, args.negatives, rng),
        "quality": quality_manifest(args.wheat_dataset, rng),
    }
    if args.cache:
        for rows in manifest.values():
            cache_images(rows, args.cache)
    args.output.write_text(json.dumps(manifest))
    for task, rows in manifest.items():
        leaked = len({row["group"] for row in rows}) - len({(row["group"], row["split"]) for row in rows})
        print(task, len(rows), "images", dict(Counter(row["split"] for row in rows)), "groups crossing splits:", -leaked)
        print("  ", dict(sorted(Counter(row["label"] for row in rows).items())))


if __name__ == "__main__":
    main()

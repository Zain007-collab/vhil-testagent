"""Create a fixed split of pinned upstream EmbedBench identifiers."""

import hashlib
import json
from pathlib import Path
from typing import Any

REVISION = "05b6a6bc7b2982f9b00ec05621c5bafdfb13511b"
DATASET_SHA256 = "5d49f503db84f1a42630c5ae0baa84ff1af74d35ab226ed31315b185bde60d41"
DATASET_URL = f"https://huggingface.co/datasets/xhwl/EmbedBench/resolve/{REVISION}/EmbedBench.json"
SPLIT_KEY = "simloop-embedbench-v1"
DEVELOPMENT_SIZE = 26


def build_split(dataset_bytes: bytes) -> dict[str, Any]:
    digest = hashlib.sha256(dataset_bytes).hexdigest()
    if digest != DATASET_SHA256:
        raise ValueError(f"Dataset checksum mismatch: {digest}")
    dataset = json.loads(dataset_bytes)
    if not isinstance(dataset, list) or len(dataset) != 126:
        raise ValueError("Expected 126 EmbedBench records")
    identifiers = [row.get("id") if isinstance(row, dict) else None for row in dataset]
    if any(type(value) is not int or value < 0 for value in identifiers) or len(set(identifiers)) != len(identifiers):
        raise ValueError("EmbedBench identifiers must be unique nonnegative integers")
    ranked = sorted(identifiers, key=lambda value: hashlib.sha256(f"{SPLIT_KEY}:{value}".encode()).digest())
    return {
        "dataset": "xhwl/EmbedBench",
        "revision": REVISION,
        "url": DATASET_URL,
        "license": "Apache-2.0 (per upstream dataset card)",
        "dataset_sha256": digest,
        "method": "rank identifiers by sha256 of '<split_key>:<id>'; first 26 development, remaining test",
        "split_key": SPLIT_KEY,
        "development": sorted(ranked[:DEVELOPMENT_SIZE]),
        "test": sorted(ranked[DEVELOPMENT_SIZE:]),
        "usage": "Split only; task adapters and official compatible simulator evaluation are not implemented.",
    }


def write_split(dataset: Path, destination: Path) -> None:
    report = build_split(dataset.read_bytes())
    with destination.open("x", encoding="utf-8") as file:
        file.write(json.dumps(report, indent=2) + "\n")

import hashlib
import json
import pytest

from simloop.experiments import embedbench_split


def dataset(ids):
    return json.dumps([{"id": value} for value in ids]).encode()


def test_split_is_deterministic_disjoint_and_complete(monkeypatch):
    data = dataset(range(126))
    monkeypatch.setattr(embedbench_split, "DATASET_SHA256", hashlib.sha256(data).hexdigest())
    split = embedbench_split.build_split(data)
    assert len(split["development"]) == 26
    assert len(split["test"]) == 100
    assert set(split["development"]).isdisjoint(split["test"])
    assert set(split["development"] + split["test"]) == set(range(126))
    assert split == embedbench_split.build_split(data)


def test_wrong_hash_and_duplicate_ids_rejected(monkeypatch):
    with pytest.raises(ValueError, match="checksum"):
        embedbench_split.build_split(b"[]")
    data = dataset([0] * 126)
    monkeypatch.setattr(embedbench_split, "DATASET_SHA256", hashlib.sha256(data).hexdigest())
    with pytest.raises(ValueError, match="unique"):
        embedbench_split.build_split(data)

import hashlib
import os
from pathlib import Path

import pytest

from noteninja.cache import Cache


def test_round_trip(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    key = Cache.key({"stage": "extract", "text": "hello"})
    cache.put("extract", key, {"points": [1, 2], "note": "café"})
    assert cache.get("extract", key) == {"points": [1, 2], "note": "café"}


def test_missing_entry_returns_none(tmp_path: Path) -> None:
    assert Cache(tmp_path).get("extract", "0" * 64) is None


def test_key_is_sha256_of_canonical_json() -> None:
    assert Cache.key({"b": 1, "a": "é"}) == hashlib.sha256('{"a":"é","b":1}'.encode()).hexdigest()


def test_key_ignores_dict_order_and_changes_with_values() -> None:
    a = Cache.key({"model": "m", "seed": 7, "text": "x"})
    b = Cache.key({"text": "x", "seed": 7, "model": "m"})
    c = Cache.key({"model": "m", "seed": 8, "text": "x"})
    assert a == b
    assert a != c


def test_layout(tmp_path: Path) -> None:
    key = Cache.key({"x": 1})
    Cache(tmp_path).put("extract", key, {"v": 1})
    assert (tmp_path / "extract" / key[:2] / f"{key}.json").is_file()


def test_corrupt_entry_ignored_then_overwritten(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    key = Cache.key({"x": 1})
    path = tmp_path / "extract" / key[:2] / f"{key}.json"
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    assert cache.get("extract", key) is None
    path.write_text("[1, 2]", encoding="utf-8")  # valid JSON, but not an object
    assert cache.get("extract", key) is None
    cache.put("extract", key, {"v": 2})
    assert cache.get("extract", key) == {"v": 2}


def test_disabled_cache_reads_and_writes_nothing(tmp_path: Path) -> None:
    key = Cache.key({"x": 1})
    Cache(tmp_path).put("extract", key, {"v": 1})
    disabled = Cache(tmp_path, enabled=False)
    assert disabled.get("extract", key) is None
    disabled.put("compare", key, {"v": 2})
    assert not (tmp_path / "compare").exists()


def test_clear_returns_count(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    for i in range(3):
        cache.put("extract", Cache.key({"i": i}), {"v": i})
    assert cache.clear() == 3
    assert list(tmp_path.rglob("*.json")) == []
    assert Cache(tmp_path / "missing").clear() == 0


def test_clear_leaves_unrelated_files(tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text("{}", encoding="utf-8")
    (tmp_path / "projects").mkdir()
    (tmp_path / "projects" / "data.json").write_text("{}", encoding="utf-8")
    cache = Cache(tmp_path)
    cache.put("extract", Cache.key({"x": 1}), {"v": 1})
    assert cache.clear() == 1
    assert (tmp_path / "settings.json").exists()
    assert (tmp_path / "projects" / "data.json").exists()


def test_failed_write_is_recorded_and_leaves_no_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = Cache(tmp_path)
    key = Cache.key({"x": 1})

    def fail(src: str, dst: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail)
    cache.put("extract", key, {"v": 1})  # a cache that can't be written must not stop a review
    assert cache.write_error is not None
    assert "disk full" in cache.write_error
    folder = tmp_path / "extract" / key[:2]
    assert list(folder.iterdir()) == []
    assert cache.get("extract", key) is None


def test_cache_under_a_file_is_recorded(tmp_path: Path) -> None:
    (tmp_path / "taken").write_text("not a folder", encoding="utf-8")
    cache = Cache(tmp_path / "taken" / "cache")
    cache.put("extract", Cache.key({"x": 1}), {"v": 1})
    assert cache.write_error is not None
    assert cache.get("extract", Cache.key({"x": 1})) is None

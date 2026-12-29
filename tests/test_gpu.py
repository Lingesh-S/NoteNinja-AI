import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from noteninja.sources import gpu


@pytest.fixture
def libraries(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A fake NVIDIA library folder, a GPU, and a loader that accepts every library."""
    folder = tmp_path / "nvidia" / "cublas" / "bin"
    folder.mkdir(parents=True)
    monkeypatch.setenv("PATH", "existing")
    monkeypatch.setattr(gpu, "_library_folders", lambda: [folder])
    monkeypatch.setattr(gpu, "_load", lambda library: None)
    use_gpus(monkeypatch, 1)
    return folder


def use_gpus(monkeypatch: pytest.MonkeyPatch, count: int) -> None:
    fake = SimpleNamespace(get_cuda_device_count=lambda: count)
    monkeypatch.setitem(sys.modules, "ctranslate2", fake)


def test_ready(libraries: Path) -> None:
    assert gpu.cuda_problem() is None


def test_no_gpu(libraries: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_gpus(monkeypatch, 0)
    assert gpu.cuda_problem() == "no NVIDIA GPU was found"


def test_missing_library_names_the_fix(libraries: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(library: str) -> None:
        raise OSError("not found")

    monkeypatch.setattr(gpu, "_load", fail)
    problem = gpu.cuda_problem()
    assert problem is not None
    assert "uv sync --extra audio-gpu" in problem


def test_audio_extra_missing(libraries: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "ctranslate2", None)
    assert gpu.cuda_problem() == "the audio extra isn't installed"


def test_folders_added_to_path_once(libraries: Path) -> None:
    gpu.cuda_problem()
    gpu.cuda_problem()
    assert os.environ["PATH"] == f"{libraries}{os.pathsep}existing"

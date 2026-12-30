"""Finding and checking the NVIDIA libraries that speed up transcription."""

import ctypes
import importlib
import importlib.util
import os
from pathlib import Path

GPU_COMPUTE_TYPE = "int8_float16"
_CUBLAS = "cublas64_12.dll" if os.name == "nt" else "libcublas.so.12"


def library_problem() -> str | None:
    """Why the transcription library can't be loaded at all, or None when it can."""
    try:
        importlib.import_module("ctranslate2")
    except ModuleNotFoundError:
        return "the audio extra isn't installed"
    except (ImportError, OSError) as error:
        return (
            f"a library it needs can't be loaded ({error}). On Windows, install the Microsoft "
            "Visual C++ Redistributable: https://aka.ms/vs/17/release/vc_redist.x64.exe"
        )
    return None


def cuda_problem() -> str | None:
    """Why the GPU can't be used for transcription, or None when it can."""
    folders = _library_folders()
    _add_to_path(folders)
    if problem := library_problem():
        return problem
    ctranslate2 = importlib.import_module("ctranslate2")
    if ctranslate2.get_cuda_device_count() == 0:
        return "no NVIDIA GPU was found"
    if GPU_COMPUTE_TYPE not in ctranslate2.get_supported_compute_types("cuda"):
        return "the NVIDIA GPU is too old for the speech model"
    try:
        # A missing library can end the whole process later on, so it's loaded here first.
        _load(_find_cublas(folders))
    except OSError:
        return "NVIDIA's cuBLAS library is missing (install it with: uv sync --extra audio-gpu)"
    return None


def _library_folders() -> list[Path]:
    """The folders of the NVIDIA libraries that were installed as Python packages."""
    spec = importlib.util.find_spec("nvidia")
    roots = spec.submodule_search_locations if spec else None
    return sorted(
        folder
        for root in roots or ()
        for name in ("bin", "lib")
        for folder in Path(root).glob(f"*/{name}")
    )


def _add_to_path(folders: list[Path]) -> None:
    """CTranslate2 looks for the libraries on PATH, which pip and uv don't set up."""
    current = os.environ.get("PATH", "")
    missing = [str(folder) for folder in folders if str(folder) not in current.split(os.pathsep)]
    if missing:
        os.environ["PATH"] = os.pathsep.join([*missing, current])


def _find_cublas(folders: list[Path]) -> str:
    """The library's full path, also from a system-wide CUDA, or else its name.

    Python doesn't search PATH for a library on Windows, although CTranslate2 does.
    """
    on_path = [Path(entry) for entry in os.environ.get("PATH", "").split(os.pathsep) if entry]
    files = (folder / _CUBLAS for folder in [*folders, *on_path])
    return next((str(file) for file in files if file.is_file()), _CUBLAS)


def _load(library: str) -> None:
    ctypes.CDLL(library, mode=ctypes.RTLD_GLOBAL)

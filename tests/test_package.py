from importlib.metadata import version

import noteninja


def test_version_matches_package_metadata() -> None:
    assert noteninja.__version__ == version("noteninja")

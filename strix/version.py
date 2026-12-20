"""Local distribution metadata. Does not check for releases."""

from importlib.metadata import PackageNotFoundError, version


def get_version() -> str:
    try:
        return version("strix-agent")
    except PackageNotFoundError:
        return "unknown"

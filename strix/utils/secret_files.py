from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


SECRET_FILE_MODE = 0o600


def read_secret_object(path: Path) -> dict[str, Any]:
    """Only an absent file may be treated as an empty store."""
    if path.is_symlink():
        raise ValueError(f"Refusing a linked secret file: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        raise ValueError(f"Invalid JSON in {path}. Repair it before continuing.") from None
    if not isinstance(data, dict):
        raise TypeError(f"Expected a JSON object in {path}")
    return data


def write_secret_text(path: Path, text: str) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing a linked secret file: {path}")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(path)
    except BaseException as exc:
        _cleanup_tmp(tmp, exc)
        raise


def _cleanup_tmp(tmp: Path, cause: BaseException) -> None:
    """Delete the temporary secret file. A failed delete must not stay silent."""
    try:
        tmp.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        message = (
            f"could not store the secret, and the temporary file {tmp} "
            f"still holds it. Delete the file manually."
        )
        raise OSError(message) from cause

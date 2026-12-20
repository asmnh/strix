"""Bound controller reads before parsing or allocating a complete workspace archive."""

from __future__ import annotations

import os
import stat
from typing import TYPE_CHECKING, Any

import yaml


if TYPE_CHECKING:
    from pathlib import Path


def byte_limit(name: str = "STRIX_INPUT_MAX_BYTES", default: int = 16 * 1024 * 1024) -> int:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    if (
        not value.isascii()
        or not value.isdecimal()
        or len(value) > 10
        or not 0 < int(value) < 2**31
    ):
        raise ValueError(f"{name} must be a positive byte count below 2 GiB")
    return int(value)


def read_limited(path: Path, remaining: int | None = None) -> bytes:
    limit = byte_limit() if remaining is None else remaining
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Expected a regular file: {path}")
    if info.st_size > limit:
        raise ValueError(f"Input exceeds {limit} available bytes: {path}")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"Input exceeds {limit} available bytes: {path}")
    return data


def limited_yaml(text: str) -> Any:
    """Check graph expansion before SafeLoader flattens merges or builds values."""
    loader = yaml.SafeLoader(text)
    count = 0
    size = 0

    def visit(node: yaml.Node, depth: int) -> None:
        nonlocal count, size
        count += 1
        if depth > 96 or count > 250000:
            raise yaml.YAMLError("YAML depth or expanded node limit exceeded")
        if isinstance(node, yaml.ScalarNode):
            size += len(node.value)
            if size > maximum:
                raise yaml.YAMLError("Expanded YAML scalar limit exceeded")
        elif isinstance(node, yaml.MappingNode):
            for key, child in node.value:
                visit(key, depth + 1)
                visit(child, depth + 1)
        elif isinstance(node, yaml.SequenceNode):
            for child in node.value:
                visit(child, depth + 1)

    maximum = byte_limit()
    try:
        root = loader.get_single_node()
        if root is None:
            return None
        visit(root, 0)
        return loader.construct_document(root)
    except RecursionError:
        raise yaml.YAMLError("YAML nesting limit exceeded") from None
    finally:
        loader.dispose()

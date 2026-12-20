"""Resolve images on the selected daemon without consulting any registry."""

from typing import Any

from docker.errors import ImageNotFound  # type: ignore[import-untyped, unused-ignore]


def local_image_id(client: Any, image: str) -> str:
    if not image.strip():
        raise ValueError("STRIX_IMAGE must select a locally available sandbox image")
    try:
        identifier = client.images.get(image).id
    except ImageNotFound as exc:
        raise ValueError(
            f"Sandbox image {image!r} is missing from the selected Docker daemon. "
            "Load a reviewed local build into that daemon and set STRIX_IMAGE. "
            "Automatic downloads are disabled."
        ) from exc
    if not isinstance(identifier, str) or not identifier:
        raise ValueError("Docker returned no local image ID")
    return identifier

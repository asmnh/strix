"""Resolve images on the selected daemon without consulting any registry."""

import io
import json
import re
import tarfile
from datetime import UTC, datetime
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from docker.errors import ImageNotFound  # type: ignore[import-untyped, unused-ignore]

from strix.core import storage
from strix.utils.secret_files import read_secret_object


def _approval(identifier: str) -> dict[str, Any]:
    path = storage.settings_dir() / "sandbox-approval.json"
    try:
        record = read_secret_object(path)
        created = datetime.strptime(record["created_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        valid = (
            created <= datetime.now(UTC)
            and re.fullmatch(r"[a-zA-Z0-9._-]{1,64}", record["builder"])
            and re.fullmatch(r"[0-9a-f]{64}", record["ca_sha256"])
        )
    except (OSError, ValueError, TypeError, KeyError):
        raise ValueError(f"Missing or invalid local sandbox approval at {path}") from None
    if not valid:
        raise ValueError(f"Invalid local sandbox approval at {path}")
    if not re.fullmatch("sha256:[0-9a-f]{64}", identifier) or record.get("image_id") != identifier:
        raise ValueError("Selected Docker image ID does not match local sandbox approval")
    return record


def _public_file(container: Any, name: str) -> bytes:
    """Read one bounded public file from a stopped container. Never extract to disk."""
    chunks, _ = container.get_archive(f"/app/certs/{name}")
    buf = io.BytesIO()
    for chunk in chunks:
        if buf.tell() + len(chunk) > 65536:
            raise ValueError("Oversized sandbox CA archive")
        buf.write(chunk)
    buf.seek(0)
    with tarfile.open(fileobj=buf, mode="r:") as archive:
        members = archive.getmembers()
        if (
            len(members) != 1
            or members[0].name != name
            or not members[0].isfile()
            or members[0].size > 8192
        ):
            raise ValueError("Unexpected sandbox CA archive contents")
        stream = archive.extractfile(members[0])
        if stream is None:
            raise ValueError("Missing sandbox CA file")
        with stream:
            return stream.read()


def verify_sandbox_ca(container: Any, identifier: str) -> None:
    record = _approval(identifier)
    marker = json.loads(_public_file(container, "ca.json"))
    if marker != {k: record[k] for k in ("ca_sha256", "created_utc", "builder")}:
        raise ValueError("Sandbox CA marker differs from local approval")
    cert = x509.load_pem_x509_certificate(_public_file(container, "ca.crt"))
    if cert.fingerprint(hashes.SHA256()).hex() != record["ca_sha256"]:
        raise ValueError("Sandbox CA fingerprint differs from local approval")
    if not cert.not_valid_before_utc <= datetime.now(UTC) < cert.not_valid_after_utc:
        raise ValueError("Sandbox CA is not currently valid")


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
    _approval(identifier)
    return identifier

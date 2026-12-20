"""Resolve images on the selected daemon without consulting any registry."""

import io
import json
import re
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from docker.errors import ImageNotFound  # type: ignore[import-untyped, unused-ignore]

from strix.core import storage
from strix.utils.input_limits import read_limited
from strix.utils.secret_files import read_secret_object


def _validate_record(record: dict[str, Any], identifier: str) -> None:
    try:
        created = datetime.strptime(record["created_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        valid = (
            created <= datetime.now(UTC)
            and re.fullmatch(r"[a-zA-Z0-9._-]{1,64}", record["builder"])
            and re.fullmatch(r"[0-9a-f]{64}", record["ca_sha256"])
        )
    except (ValueError, TypeError, KeyError):
        valid = False
    if not valid:
        raise ValueError("Invalid local sandbox approval metadata")
    if not re.fullmatch("sha256:[0-9a-f]{64}", identifier) or record.get("image_id") != identifier:
        raise ValueError("Selected Docker image ID does not match local sandbox approval")


def _approval(identifier: str) -> dict[str, Any]:
    path = storage.settings_dir() / "sandbox-approval.json"
    try:
        record = read_secret_object(path)
    except (OSError, ValueError):
        raise ValueError(f"Invalid local sandbox approval at {path}") from None
    if not record:
        raise ValueError(f"Missing local sandbox approval at {path}. Review the public CA first.")
    _validate_record(record, identifier)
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


def _verify_public_ca(record: dict[str, Any], marker: object, pem: bytes) -> None:
    if marker != {k: record[k] for k in ("ca_sha256", "created_utc", "builder")}:
        raise ValueError("Sandbox CA marker differs from local approval")
    cert = x509.load_pem_x509_certificate(pem)
    if cert.fingerprint(hashes.SHA256()).hex() != record["ca_sha256"]:
        raise ValueError("Sandbox CA fingerprint differs from local approval")
    if not cert.not_valid_before_utc <= datetime.now(UTC) < cert.not_valid_after_utc:
        raise ValueError("Sandbox CA is not currently valid")


def review_public_ca(directory: Path, identifier: str, fingerprint: str) -> dict[str, str]:
    """Format a candidate record without contacting Docker or changing trust."""
    marker_path, cert_path = directory / "ca.json", directory / "ca.crt"
    if directory.is_symlink() or marker_path.is_symlink() or cert_path.is_symlink():
        raise ValueError("Refusing linked CA evidence")
    marker = json.loads(read_limited(marker_path, 8192))
    if not isinstance(marker, dict) or set(marker) != {"builder", "created_utc", "ca_sha256"}:
        raise ValueError("Unexpected sandbox CA marker fields")
    record = {**marker, "image_id": identifier, "ca_sha256": fingerprint}
    _validate_record(record, identifier)
    _verify_public_ca(record, marker, read_limited(cert_path, 8192))
    return record


def verify_sandbox_ca(container: Any, identifier: str) -> None:
    record = _approval(identifier)
    marker = json.loads(_public_file(container, "ca.json"))
    _verify_public_ca(record, marker, _public_file(container, "ca.crt"))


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

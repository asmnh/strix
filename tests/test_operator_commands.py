"""Controller dispatch and public CA review with no daemon, server or trust changes."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from containers.boundary import check_boundary
from strix.interface.ca_review import run_ca_review
from strix.runtime.local_image import review_public_ca


_IMAGE = "sha256:" + "a" * 64
_PIN = "b" * 64


def test_controller_defaults_to_preflight() -> None:
    with patch.object(check_boundary, "check_boundary") as preflight:
        check_boundary.main([])
        preflight.assert_called_once_with()


def test_controller_view_requires_successful_preflight() -> None:
    with (
        patch.object(check_boundary, "check_boundary") as preflight,
        patch("strix.interface.viewer.cli.run_view") as view,
    ):
        preflight.side_effect = SystemExit(17)
        with pytest.raises(SystemExit) as failure:
            check_boundary.main(["view", "--", "--help"])
        assert failure.value.code == 17
        view.assert_not_called()
        preflight.side_effect = None
        check_boundary.main(["strix", "view", "saved"])
        view.assert_called_once_with(["--no-open", "saved"])


def test_controller_metadata_needs_no_daemon() -> None:
    with patch.object(check_boundary, "check_boundary") as preflight:
        for option in ("--help", "--version"):
            check_boundary.main([option])
        with pytest.raises(SystemExit, match="Unsupported"):
            check_boundary.main(["unknown"])
        preflight.assert_not_called()


@pytest.fixture
def public_files(tmp_path: Path) -> Path:
    marker = {"builder": "fixture", "ca_sha256": _PIN, "created_utc": "2025-01-01T00:00:00Z"}
    (tmp_path / "ca.json").write_text(json.dumps(marker))
    (tmp_path / "ca.crt").write_bytes(b"fixture")
    return tmp_path


def test_ca_review_prints_only_checked_fields(
    public_files: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cert = Mock()
    cert.fingerprint.return_value = bytes.fromhex(_PIN)
    now = datetime.now(UTC)
    cert.not_valid_before_utc = now - timedelta(days=1)
    cert.not_valid_after_utc = now + timedelta(days=1)
    before = {path.name: path.read_bytes() for path in public_files.iterdir()}
    with patch("strix.runtime.local_image.x509.load_pem_x509_certificate", return_value=cert):
        run_ca_review([str(public_files), "--image-id", _IMAGE, "--fingerprint", _PIN])
        assert json.loads(capsys.readouterr().out) == {
            **json.loads(before["ca.json"]),
            "image_id": _IMAGE,
        }
        cert.not_valid_after_utc = now - timedelta(seconds=1)
        with pytest.raises(ValueError, match="currently valid"):
            review_public_ca(public_files, _IMAGE, _PIN)
        cert.fingerprint.return_value = bytes.fromhex("c" * 64)
        with pytest.raises(ValueError, match="fingerprint"):
            review_public_ca(public_files, _IMAGE, _PIN)
    assert before == {path.name: path.read_bytes() for path in public_files.iterdir()}


def test_ca_review_rejects_bad_inputs(public_files: Path) -> None:
    with pytest.raises(ValueError, match="image ID"):
        review_public_ca(public_files, "mutable-tag", _PIN)
    with pytest.raises(ValueError, match="marker"):
        review_public_ca(public_files, _IMAGE, "c" * 64)
    marker = public_files / "ca.json"
    marker.write_text("x" * 8193)
    with pytest.raises(ValueError, match="exceeds"):
        review_public_ca(public_files, _IMAGE, _PIN)
    marker.unlink()
    marker.symlink_to(public_files / "ca.crt")
    with pytest.raises(ValueError, match="linked"):
        review_public_ca(public_files, _IMAGE, _PIN)

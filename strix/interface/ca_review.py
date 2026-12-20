"""Format an approval candidate from public files. No Docker or trust-store writes."""

import argparse
import json
from pathlib import Path

from strix.runtime.local_image import review_public_ca


def run_ca_review(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="strix review-ca",
        description="Check public evidence and print a draft record. Nothing is approved or saved.",
        allow_abbrev=False,
    )
    parser.add_argument("directory", type=Path, help="Directory holding ca.json and ca.crt")
    parser.add_argument("--image-id", required=True, help="Independently reviewed full image ID")
    parser.add_argument("--fingerprint", required=True, help="Expected lowercase DER SHA-256")
    args = parser.parse_args(argv)
    try:
        record = review_public_ca(args.directory, args.image_id, args.fingerprint)
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(f"Cannot verify public CA evidence: {exc}")
    print(json.dumps(record, indent=2))

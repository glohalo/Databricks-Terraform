"""Validate input bytes and check read/write access before inference."""

import hashlib
from pathlib import Path
from uuid import uuid4


def probe(source: Path, expected_hash: str, output_dir: Path) -> str:
    """Read the exact Terraform input and test storage with a temporary marker."""
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_hash:
        raise ValueError("Raw file changed. Check the upload before embedding.")
    text = raw.decode("utf-8-sig")
    if not text.strip():
        raise ValueError("Raw document is empty.")
    marker = output_dir / f"probe-{uuid4().hex}.txt"
    try:
        marker.write_text("ok", encoding="utf-8")
        if marker.read_text(encoding="utf-8") != "ok":
            raise OSError("Output volume failed the write/read check.")
    finally:
        marker.unlink(missing_ok=True)
    return text

# Databricks notebook source
"""Databricks & Terraform: check the volumes, then embed one complete document."""

import hashlib
import json
import math
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4


def probe(source: Path, expected_hash: str, output_dir: Path) -> str:
    """Read the exact Terraform input and test storage before requesting inference."""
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


# COMMAND ----------


def run(
    source: Path,
    expected_hash: str,
    output_dir: Path,
    endpoint: str,
    predict: Callable[[str, str], list[float]],
    probe_only: bool = False,
) -> dict:
    text = probe(source, expected_hash, output_dir)
    summary = {"probe": "passed", "sha256": expected_hash, "characters": len(text)}
    print(json.dumps(summary))
    if probe_only:
        return summary

    vector = predict(endpoint, text)
    if not vector or not all(math.isfinite(x) for x in vector) or not any(vector):
        raise ValueError("Expected a nonzero vector of finite numbers.")
    result = output_dir / f"{source.stem}.json"
    summary.update(source=source.name, model=endpoint, dimensions=len(vector))
    record = {**summary, "embedding": vector}
    result.write_text(json.dumps(record, allow_nan=False), encoding="utf-8")
    if json.loads(result.read_text(encoding="utf-8")) != record:
        raise OSError("Saved embedding failed verification.")
    return summary


# COMMAND ----------


def predict_databricks(endpoint: str, text: str) -> list[float]:
    from databricks.sdk import WorkspaceClient

    response = WorkspaceClient().serving_endpoints.query(name=endpoint, input=[text])
    if not response.data or len(response.data) != 1 or not response.data[0].embedding:
        raise ValueError("Expected exactly one document embedding.")
    return response.data[0].embedding


if __name__ == "__main__":
    # Databricks provides dbutils in the notebook session.
    widget = dbutils.widgets.get  # noqa: F821
    mode = widget("probe_only").lower()
    if mode not in {"true", "false"}:
        raise ValueError("probe_only must be true or false.")
    report = run(
        Path(widget("source_path")),
        widget("source_hash"),
        Path(widget("output_dir")),
        widget("endpoint"),
        predict_databricks,
        probe_only=mode == "true",
    )
    dbutils.notebook.exit(json.dumps(report))  # noqa: F821

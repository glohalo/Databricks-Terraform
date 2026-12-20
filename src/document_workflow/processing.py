"""Run a document probe and optionally persist one verified embedding."""

import json
from collections.abc import Callable
from pathlib import Path

from .embeddings import validate_vector
from .validation import probe


def run(
    source: Path,
    expected_hash: str,
    output_dir: Path,
    endpoint: str,
    predict: Callable[[str, str], list[float]],
    probe_only: bool = False,
) -> dict[str, str | int]:
    """Stop before inference on a failed check or an explicit probe-only run."""
    text = probe(source, expected_hash, output_dir)
    summary: dict[str, str | int] = {
        "probe": "passed",
        "sha256": expected_hash,
        "characters": len(text),
    }
    if probe_only:
        return summary

    vector = predict(endpoint, text)
    validate_vector(vector)
    result = output_dir / f"{source.stem}.json"
    summary.update(source=source.name, model=endpoint, dimensions=len(vector))
    record = {**summary, "embedding": vector}
    result.write_text(json.dumps(record, allow_nan=False), encoding="utf-8")
    if json.loads(result.read_text(encoding="utf-8")) != record:
        raise OSError("Saved embedding failed verification.")
    return summary

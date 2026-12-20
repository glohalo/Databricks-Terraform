# Databricks notebook source
"""Databricks entry point for the installed document-workflow wheel."""

import json
from importlib.metadata import version
from pathlib import Path

from document_workflow import embeddings, processing, validation

if __name__ == "__main__":
    widget = dbutils.widgets.get  # noqa: F821
    mode = widget("probe_only").lower()
    if mode not in {"true", "false"}:
        raise ValueError("probe_only must be true or false.")

    report = processing.run(
        Path(widget("source_path")),
        widget("source_hash"),
        Path(widget("output_dir")),
        widget("endpoint"),
        embeddings.predict_databricks,
        probe_only=mode == "true",
    )
    report["package_version"] = version("document-workflow")
    report["imports"] = [
        module.__name__ for module in (processing, validation, embeddings)
    ]
    dbutils.notebook.exit(json.dumps(report))  # noqa: F821

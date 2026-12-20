"""Deploy only the existing personal bundle from the protected GitHub environment."""

import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline import ROOT, bundle, check_job


def deploy() -> None:
    for key in (
        "DATABRICKS_HOST",
        "DATABRICKS_TOKEN",
        "DEMO_JOB_ID",
        "BUNDLE_VAR_raw_file",
        "BUNDLE_VAR_output_dir",
        "BUNDLE_VAR_source_hash",
    ):
        if not os.environ.get(key):
            raise ValueError(f"Missing environment secret: {key}")
    expected = os.environ["DEMO_JOB_ID"]
    digest = hashlib.sha256((ROOT / "raw/profesores.txt").read_bytes()).hexdigest()
    if not expected.isdigit():
        raise ValueError("Invalid job ID.")
    if digest != os.environ["BUNDLE_VAR_source_hash"]:
        raise ValueError(
            "The article changed. Apply Terraform locally and refresh its outputs."
        )
    bundle("validate", capture=True)
    plan = bundle("plan", "-o", "json", capture=True)
    check_job(json.loads(plan), expected)
    print("Validated the existing job and the raw document checksum.", flush=True)
    with TemporaryDirectory() as work:
        saved = Path(work) / "bundle.json"
        saved.write_text(plan, encoding="utf-8")
        bundle(
            "deploy",
            "--plan",
            str(saved),
            "--fail-on-active-runs",
            "--auto-approve",
            capture=True,
        )
    print("Bundle deployed. Starting the storage probe.", flush=True)
    bundle("run", "embed", "--params", "probe_only=true", capture=True)
    print("Probe passed. No embedding was requested.")


if __name__ == "__main__":
    try:
        deploy()
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            f"Databricks command failed during {error.cmd[2]}. Check access and the job in Databricks."
        ) from None

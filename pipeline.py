"""Run checks, deploy both layers, or start the job using the same TF outputs."""

import argparse
import json
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
INFRA = ROOT / "infra"
BUNDLE = ROOT / "bundle"
TARGET = "personal"


def command(*args: str, cwd: Path = ROOT, capture: bool = False) -> str:
    result = subprocess.run(
        args,
        check=True,
        cwd=cwd,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE
        if capture and os.environ.get("GITHUB_ACTIONS")
        else None,
        text=True,
        encoding="utf-8",
    )
    return result.stdout or ""


def tf(*args: str, capture: bool = False) -> str:
    return command("terraform", *args, cwd=INFRA, capture=capture)


def wheel_path() -> Path:
    return (
        BUNDLE
        / "wheels"
        / f"document_workflow-{version('document-workflow')}-py3-none-any.whl"
    )


def build_wheel() -> None:
    """Stage the wheel before the CLI computes its file sync set."""
    wheel = wheel_path()
    command("uv", "build", "--wheel", "--out-dir", str(wheel.parent))
    if not wheel.is_file():
        raise FileNotFoundError(
            f"Missing wheel for the installed version: {wheel.name}"
        )


def verify_wheel() -> None:
    """Check that the job dependency exists in workspace files before starting compute."""
    config = json.loads(bundle("validate", "-o", "json", capture=True))
    dependency = config["resources"]["jobs"]["embed"]["environments"][0]["spec"][
        "dependencies"
    ][0]
    wheel = wheel_path()
    if not dependency.endswith(f"/wheels/{wheel.name}"):
        raise ValueError("The job does not reference the expected wheel.")
    status = json.loads(
        command(
            "databricks",
            "workspace",
            "get-status",
            dependency,
            "-o",
            "json",
            capture=True,
        )
    )
    if (
        status.get("object_type") != "FILE"
        or status.get("size") != wheel.stat().st_size
    ):
        raise RuntimeError("The deployed wheel is missing or has an unexpected size.")
    print(f"Verified the uploaded wheel: {wheel.name}", flush=True)


def bundle(action: str, *args: str, capture: bool = False) -> str:
    os.environ["BUNDLE_VAR_wheel_file"] = wheel_path().name
    return command(
        "databricks", "bundle", action, "-t", TARGET, *args, cwd=BUNDLE, capture=capture
    )


def check() -> None:
    import jsonschema_rs
    import yaml

    command(sys.executable, "-m", "ruff", "check", ".")
    command(sys.executable, "-m", "ruff", "format", "--check", ".")
    command(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v")
    tf("fmt", "-check")
    tf("init", "-backend=false", "-input=false", "-lockfile=readonly")
    tf("validate")
    schema = json.loads(command("databricks", "bundle", "schema", capture=True))
    config = yaml.safe_load((BUNDLE / "databricks.yml").read_text(encoding="utf-8"))
    jsonschema_rs.validate(schema, config)
    print("Bundle YAML matches the installed CLI schema.")


def configure() -> None:
    profile = os.environ.get("DATABRICKS_CONFIG_PROFILE")
    if not profile or not os.environ.get("TF_VAR_catalog"):
        raise ValueError("Set DATABRICKS_CONFIG_PROFILE and TF_VAR_catalog first.")
    os.environ["TF_VAR_profile"] = profile
    args = []
    state = os.environ.get("TF_STATE_PATH")
    if state:
        path = Path(state)
        if not path.is_absolute() or not path.is_file():
            raise ValueError(
                "TF_STATE_PATH must point to an existing absolute state file."
            )
        args.append(f"-backend-config=path={path}")
    if os.environ.get("GITHUB_ACTIONS") and not state:
        raise ValueError("Use persistent Terraform state outside the runner checkout.")
    tf("init", "-input=false", "-reconfigure", "-lockfile=readonly", *args)


def load_outputs() -> None:
    outputs = json.loads(tf("output", "-json", capture=True))
    for key in ("raw_file", "source_hash", "output_dir"):
        os.environ[f"BUNDLE_VAR_{key}"] = outputs[key]["value"]


def check_changes(plan: dict) -> None:
    for resource in plan.get("resource_changes", []):
        actions = resource["change"]["actions"]
        if not set(actions) <= {"no-op", "read", "create", "update"}:
            raise ValueError(
                f"Review Terraform change manually: {resource['address']} {actions}"
            )


def check_job(plan: dict, expected: str) -> None:
    changes = plan["plan"]
    if set(changes) != {"resources.jobs.embed"}:
        raise ValueError("Expected only the embedding job.")
    job = changes["resources.jobs.embed"]
    if expected:
        if (
            job["action"] not in ("skip", "update")
            or str(job["remote_state"]["job_id"]) != expected
        ):
            raise ValueError("Refusing to replace or duplicate the bound job.")
    elif job["action"] != "create":
        raise ValueError("Bootstrap is only for a new job.")


def probe_bundle() -> None:
    """Check imports in the remote interpreter, not just the runner environment."""
    expected = version("document-workflow")
    output = bundle("run", "embed", "--params", "probe_only=true", capture=True)
    # The CLI prints the notebook exit value as the last line.
    report = json.loads(output.strip().splitlines()[-1] if output.strip() else "{}")
    modules = {
        "document_workflow.processing",
        "document_workflow.validation",
        "document_workflow.embeddings",
    }
    if (
        report.get("probe") != "passed"
        or report.get("package_version") != expected
        or set(report.get("imports", [])) != modules
        or report.get("sha256") != os.environ["BUNDLE_VAR_source_hash"]
        or "dimensions" in report
    ):
        raise RuntimeError(
            "The remote package or storage probe did not match the deployment."
        )
    print(
        f"Databricks verified document-workflow {expected}: {', '.join(sorted(modules))}."
    )


def deploy_package(expected: str) -> None:
    """Deploy the same verified wheel and checked plan locally and on GitHub."""
    quiet = bool(os.environ.get("GITHUB_ACTIONS"))
    build_wheel()
    bundle("validate", capture=quiet)
    plan = bundle("plan", "-o", "json", capture=True)
    check_job(json.loads(plan), expected)
    with TemporaryDirectory() as work:
        saved = Path(work) / "bundle.json"
        saved.write_text(plan, encoding="utf-8")
        bundle(
            "deploy",
            "--plan",
            str(saved),
            "--fail-on-active-runs",
            "--auto-approve",
            capture=quiet,
        )
    verify_wheel()
    if not quiet:
        bundle("summary")
    probe_bundle()


def deploy(bootstrap: bool) -> None:
    expected = os.environ.get("DEMO_JOB_ID", "")
    if bootstrap and (expected or os.environ.get("GITHUB_ACTIONS")):
        raise ValueError("Bootstrap is only for a new local deployment.")
    if not bootstrap:
        if not expected.isdigit():
            raise ValueError("Set DEMO_JOB_ID to the bound job ID.")
        load_outputs()
        summary = json.loads(bundle("summary", "-o", "json", capture=True))
        if str(summary["resources"]["jobs"]["embed"].get("id")) != expected:
            raise ValueError("Check your profile, bundle target and DEMO_JOB_ID.")

    with TemporaryDirectory() as work:
        infra_plan = str(Path(work) / "infra.tfplan")
        tf("plan", "-input=false", f"-out={infra_plan}")
        check_changes(json.loads(tf("show", "-json", infra_plan, capture=True)))
        tf("apply", "-input=false", infra_plan)
        load_outputs()
    deploy_package(expected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["check", "bootstrap", "deploy", "probe", "run"]
    )
    action = parser.parse_args().action
    if action in ("check", "bootstrap", "deploy"):
        check()
    if action == "check":
        return
    configure()
    if action in ("bootstrap", "deploy"):
        deploy(bootstrap=action == "bootstrap")
    else:
        load_outputs()
        if action == "probe":
            probe_bundle()
        else:
            bundle("run", "embed", "--params", "probe_only=false")


if __name__ == "__main__":
    main()

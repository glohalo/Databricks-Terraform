"""Exercise the built wheel and its actual notebook entry point without the checkout."""

import json
import os
import subprocess
import sys
import unittest
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pipeline import ROOT, probe_bundle, verify_wheel

# -I -S keeps the editable install, site packages and checkout off sys.path.
NOTEBOOK_SMOKE = """
import hashlib, json, runpy, sys
from pathlib import Path
from types import SimpleNamespace

wheel, notebook = sys.argv[1:]
sys.path.insert(0, wheel)
source = Path("input.txt")
source.write_bytes(b"fixture")
settings = {
    "source_path": str(source),
    "source_hash": hashlib.sha256(source.read_bytes()).hexdigest(),
    "output_dir": ".",
    "endpoint": "unused",
    "probe_only": "true",
}
utils = SimpleNamespace(
    widgets=SimpleNamespace(get=settings.__getitem__),
    notebook=SimpleNamespace(exit=print),
)
runpy.run_path(notebook, init_globals={"dbutils": utils}, run_name="__main__")
assert not Path("input.json").exists()
"""


class PackageTests(unittest.TestCase):
    def test_isolated_wheel_runs_notebook_probe(self):
        with TemporaryDirectory() as work:
            subprocess.run(
                ["uv", "build", "--wheel", "--out-dir", work], cwd=ROOT, check=True
            )
            (wheel,) = Path(work).glob("*.whl")
            output = subprocess.check_output(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-c",
                    NOTEBOOK_SMOKE,
                    str(wheel),
                    str(ROOT / "bundle" / "embed.py"),
                ],
                cwd=work,
                text=True,
            )
            report = json.loads(output)
            self.assertEqual(report["package_version"], version("document-workflow"))
            self.assertEqual(report["characters"], 7)
            self.assertEqual(report["probe"], "passed")
            self.assertEqual(
                set(report["imports"]),
                {
                    "document_workflow.processing",
                    "document_workflow.validation",
                    "document_workflow.embeddings",
                },
            )
            self.assertNotIn("dimensions", report)

    @patch.dict(os.environ, {"BUNDLE_VAR_source_hash": "valid"})
    @patch("pipeline.bundle")
    def test_remote_probe_checks_the_deployed_modules(self, cli):
        report = {
            "package_version": version("document-workflow"),
            "probe": "passed",
            "sha256": "valid",
            "imports": [
                "document_workflow.processing",
                "document_workflow.validation",
                "document_workflow.embeddings",
            ],
        }
        cli.return_value = json.dumps(report)
        probe_bundle()
        cli.assert_called_once_with(
            "run", "embed", "--params", "probe_only=true", capture=True
        )
        for override in (
            {"imports": []},
            {"package_version": "wrong"},
            {"probe": "failed"},
            {"sha256": "other"},
            {"dimensions": 1024},
        ):
            with self.subTest(override=override), self.assertRaises(RuntimeError):
                cli.return_value = json.dumps({**report, **override})
                probe_bundle()

    @patch("pipeline.command")
    @patch("pipeline.bundle")
    @patch("pipeline.wheel_path")
    def test_require_the_installed_wheel_before_compute(self, local, cli, workspace):
        with TemporaryDirectory() as work:
            wheel = Path(work) / "demo.whl"
            wheel.write_bytes(b"wheel")
            local.return_value = wheel
            environment = {
                "spec": {"dependencies": ["/Workspace/files/wheels/demo.whl"]}
            }
            cli.return_value = json.dumps(
                {"resources": {"jobs": {"embed": {"environments": [environment]}}}}
            )
            workspace.return_value = json.dumps({"object_type": "FILE", "size": 0})
            with self.assertRaises(RuntimeError):
                verify_wheel()
            workspace.return_value = json.dumps({"object_type": "FILE", "size": 5})
            verify_wheel()

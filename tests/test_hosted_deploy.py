import os
import unittest
from unittest.mock import patch

from deploy_bundle import deploy


class HostedDeployTests(unittest.TestCase):
    @patch("deploy_bundle.deploy_package")
    def test_missing_secret_stops_before_workspace_access(self, bundle):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            deploy()
        bundle.assert_not_called()

    @patch("deploy_bundle.deploy_package")
    def test_changed_article_requires_terraform(self, bundle):
        settings = dict(
            DATABRICKS_HOST="test",
            DATABRICKS_TOKEN="test",
            DEMO_JOB_ID="123",
            BUNDLE_VAR_raw_file="input",
            BUNDLE_VAR_output_dir="output",
            BUNDLE_VAR_source_hash="stale",
        )
        with (
            patch.dict(os.environ, settings),
            self.assertRaisesRegex(ValueError, "article changed"),
        ):
            deploy()
        bundle.assert_not_called()

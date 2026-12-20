import unittest

from pipeline import check_changes, check_job


class DeploymentChecks(unittest.TestCase):
    def test_refuse_removal_or_replacement(self):
        for actions in (["forget"], ["delete"], ["delete", "create"]):
            with self.subTest(actions=actions), self.assertRaises(ValueError):
                check_changes(
                    {
                        "resource_changes": [
                            {"address": "demo", "change": {"actions": actions}}
                        ]
                    }
                )

    def test_refuse_duplicate_or_wrong_job(self):
        for action, job_id in (("create", None), ("delete", 1), ("update", 2)):
            with self.subTest(action=action), self.assertRaises(ValueError):
                check_job(
                    {
                        "plan": {
                            "resources.jobs.embed": {
                                "action": action,
                                "remote_state": {"job_id": job_id},
                            }
                        }
                    },
                    "1",
                )

    def test_update_existing_or_explicitly_bootstrap(self):
        check_job({"plan": {"resources.jobs.embed": {"action": "create"}}}, "")
        for action in ("update", "skip"):
            check_job(
                {
                    "plan": {
                        "resources.jobs.embed": {
                            "action": action,
                            "remote_state": {"job_id": 1},
                        }
                    }
                },
                "1",
            )

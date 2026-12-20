import hashlib
import json
import math
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from document_workflow.processing import run


class DemoTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name)
        self.article = Path(__file__).resolve().parents[1] / "raw" / "profesores.txt"
        self.checksum = hashlib.sha256(self.article.read_bytes()).hexdigest()
        self.predict = Mock(return_value=[0.1, -0.5])
        self.result = self.output / "profesores.json"

    def execute(self, **kwargs):
        return run(
            self.article,
            self.checksum,
            self.output,
            "test-model",
            self.predict,
            **kwargs,
        )

    def test_saved_example_matches_article(self):
        path = self.article.parents[1] / "examples" / "profesores.json"
        record = json.loads(path.read_bytes())
        self.assertEqual(record["sha256"], self.checksum)
        self.assertEqual(
            record["characters"], len(self.article.read_text(encoding="utf-8"))
        )
        self.assertEqual(record["dimensions"], 1024)
        vector = record["embedding"]
        self.assertEqual(len(vector), record["dimensions"])
        self.assertTrue(any(vector))
        self.assertTrue(all(math.isfinite(x) for x in vector))

    def test_complete_document_one_vector(self):
        summary = self.execute()
        text = self.article.read_text(encoding="utf-8")
        self.assertIn("educaci\u00f3n", text)
        self.predict.assert_called_once_with("test-model", text)
        self.assertEqual(summary["dimensions"], 2)
        self.assertNotIn("embedding", summary)
        self.assertEqual(
            json.loads(self.result.read_bytes()), {**summary, "embedding": [0.1, -0.5]}
        )

    def test_probe_only(self):
        self.assertEqual(self.execute(probe_only=True)["probe"], "passed")
        self.predict.assert_not_called()
        self.assertEqual(list(self.output.iterdir()), [])

    def test_wrong_document(self):
        self.checksum = "wrong"
        with self.assertRaisesRegex(ValueError, "changed"):
            self.execute()
        self.predict.assert_not_called()

    def test_empty_document(self):
        self.article = self.output / "empty.txt"
        self.article.write_bytes(b"  ")
        self.checksum = hashlib.sha256(b"  ").hexdigest()
        with self.assertRaisesRegex(ValueError, "empty"):
            self.execute()
        self.predict.assert_not_called()

    def test_missing_output_blocks_inference(self):
        self.output = self.output / "missing"
        with self.assertRaises(FileNotFoundError):
            self.execute()
        self.predict.assert_not_called()

    def test_invalid_vector_does_not_replace_previous_result(self):
        self.result.write_bytes(b"previous")
        for bad in ([], [0.0], [float("nan")], [float("inf")]):
            with self.subTest(bad=bad):
                self.predict.return_value = bad
                with self.assertRaises(ValueError):
                    self.execute()
                self.assertEqual(self.result.read_bytes(), b"previous")

"""Offline tests for the lvops reference profile (no external tools required)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lvops import fabric, lake, landing  # noqa: E402


class TestLanding(unittest.TestCase):
    def test_generate_is_deterministic(self):
        a = landing.generate_loans()
        b = landing.generate_loans()
        self.assertEqual(len(a), 120)
        self.assertEqual(a, b)
        self.assertIn("loan_id", a[0])

    def test_batch_id_is_stable(self):
        self.assertEqual(landing.landing_batch_id(), landing.landing_batch_id())
        self.assertEqual(len(landing.landing_batch_id()), 16)

    def test_borrowers_have_pii_fields(self):
        b = landing.generate_borrowers()
        self.assertEqual(len(b), 40)
        self.assertIn("ssn", b[0])


class TestLakeIdempotency(unittest.TestCase):
    def test_append_is_idempotent_by_batch(self):
        with tempfile.TemporaryDirectory() as td:
            table = Path(td) / "bronze_loans"
            rows = landing.generate_loans()
            schema = landing.LOAN_SCHEMA
            b1 = lake.append(table, rows, schema, "batch-1")
            self.assertEqual(b1["rows"], 120)
            self.assertFalse(b1["skipped"])
            b1b = lake.append(table, rows, schema, "batch-1")
            self.assertTrue(b1b["skipped"])
            self.assertEqual(lake.count(table), 120)
            b2 = lake.append(table, rows, schema, "batch-2")
            self.assertEqual(lake.count(table), 240)
            self.assertEqual(lake.version(table), 2)
            self.assertEqual(len(lake.history(table)), 2)
            self.assertEqual(len(lake.read_rows(table, as_of_version=0)), 120)


class TestFabricValidator(unittest.TestCase):
    def _good_folder(self, root: Path):
        nb = root / "nb_land_loans.Notebook"
        nb.mkdir(parents=True)
        (nb / ".platform").write_text(json.dumps({
            "metadata": {"type": "Notebook", "displayName": "nb_land_loans"},
            "config": {"version": "2.0", "logicalId": "11111111-2222-3333-4444-555555555555"},
        }), encoding="utf-8")
        (nb / "notebook-content.py").write_text("# notebook content\n", encoding="utf-8")

    def test_valid_folder_has_no_issues(self):
        with tempfile.TemporaryDirectory() as td:
            self._good_folder(Path(td))
            res = fabric.validate_workspace_folder(Path(td))
            self.assertEqual(res["issues"], [])
            self.assertIn("nb_land_loans.Notebook", res["items"])

    def test_missing_content_and_bad_platform_are_reported(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bad = root / "pl_land_loans.DataPipeline"
            bad.mkdir()
            (bad / ".platform").write_text(json.dumps({"metadata": {"type": "DataPipeline"}}), encoding="utf-8")
            res = fabric.validate_workspace_folder(root)
            joined = " ".join(res["issues"])
            self.assertIn("logicalId", joined)
            self.assertIn("pipeline-content.json", joined)

    def test_templates_export(self):
        out = fabric.export_templates()
        self.assertTrue(Path(out["notebook"]).exists())
        self.assertTrue(Path(out["pipeline"]).exists())


if __name__ == "__main__":
    unittest.main()

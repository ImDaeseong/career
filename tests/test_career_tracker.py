"""Regression tests for evidence and application validation."""

from __future__ import annotations

import copy
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from career_tracker import main, summarize_tracker, validate_tracker  # noqa: E402
from validate_repo import repository_files  # noqa: E402


class CareerTrackerTests(unittest.TestCase):
    """Protect evidence provenance and outcome aggregation rules."""

    def setUp(self) -> None:
        self.data = json.loads((ROOT / "examples/career-tracker.example.json").read_text(encoding="utf-8"))

    def test_example_is_valid_and_report_is_observational(self) -> None:
        self.assertEqual(validate_tracker(self.data), [])
        self.assertEqual(
            summarize_tracker(self.data),
            {"applications": 1, "stages": {"applied": 1}, "requirements": {"covered": 1, "gap": 1}},
        )

    def test_covered_requirement_requires_evidence_for_that_failure_reason(self) -> None:
        invalid = copy.deepcopy(self.data)
        invalid["applications"][0]["requirements"][0]["evidence_ids"] = []
        self.assertEqual(
            validate_tracker(invalid),
            ["applications[0].requirements[0] covered requires evidence"],
        )

    def test_unknown_evidence_reports_the_unknown_identifier(self) -> None:
        invalid = copy.deepcopy(self.data)
        invalid["applications"][0]["requirements"][0]["evidence_ids"] = ["missing"]
        self.assertEqual(
            validate_tracker(invalid),
            ["applications[0].requirements[0] unknown evidence: missing"],
        )

    def test_invalid_container_shapes_return_stable_diagnostics(self) -> None:
        self.assertEqual(validate_tracker([]), ["tracker root must be object"])
        self.assertEqual(
            validate_tracker({"evidence": [None], "applications": [None]}),
            ["evidence[0] must be object", "applications[0] must be object"],
        )
        self.assertEqual(
            validate_tracker({
                "evidence": [],
                "applications": [{"id": "a", "stage": "applied", "requirements": None}],
            }),
            ["applications[0].requirements must be array"],
        )

    def test_invalid_json_fails_with_the_load_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tracker.json"
            path.write_text("{", encoding="utf-8")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                result = main(["validate", str(path)])
        self.assertEqual(result, 1)
        self.assertIn("FAIL unable to load tracker:", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())

    def test_repository_scan_excludes_private_data_and_local_caches(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            public_file = root / "public.md"
            public_file.write_text("public", encoding="utf-8")
            for relative in ("private/secret.json", ".pytest_cache/state", "pkg/__pycache__/module.pyc"):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"private-or-cache")
            scanned = {path.relative_to(root).as_posix() for path in repository_files(root)}
        self.assertEqual(scanned, {"public.md"})


if __name__ == "__main__":
    unittest.main()

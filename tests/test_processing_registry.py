import sqlite3
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from okki_mail_skill.processing_registry import (
    filter_mail_ids_for_run,
    initialize_processing_registry,
    mark_mail_completed,
)


class ProcessingRegistryTests(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        initialize_processing_registry(self.con)

    def tearDown(self):
        self.con.close()

    def test_completed_mail_is_excluded_from_a_later_overlapping_window(self):
        self.assertTrue(mark_mail_completed(self.con, "mail-001", "run-a"))

        decision = filter_mail_ids_for_run(
            self.con, ["mail-001", "mail-002"], current_run_id="run-b"
        )

        self.assertEqual(decision.to_process, ("mail-002",))
        self.assertEqual(decision.already_completed, ("mail-001",))

    def test_incomplete_mail_is_resumed_not_silently_skipped(self):
        self.con.execute(
            "INSERT INTO mail_processing_registry(mail_id,status,first_run_id) VALUES(?,?,?)",
            ("mail-partial", "captured", "run-a"),
        )
        self.con.commit()

        decision = filter_mail_ids_for_run(
            self.con, ["mail-partial"], current_run_id="run-b"
        )

        self.assertEqual(decision.to_process, ())
        self.assertEqual(decision.to_resume, ("mail-partial",))

    def test_mark_completed_is_idempotent_and_preserves_first_run(self):
        self.assertTrue(mark_mail_completed(self.con, "mail-001", "run-a"))
        self.assertFalse(mark_mail_completed(self.con, "mail-001", "run-b"))

        row = self.con.execute(
            "SELECT status,first_run_id,completed_run_id FROM mail_processing_registry WHERE mail_id=?",
            ("mail-001",),
        ).fetchone()
        self.assertEqual(row, ("completed", "run-a", "run-a"))


if __name__ == "__main__":
    unittest.main()

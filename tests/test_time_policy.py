import sys
import unittest
from datetime import date
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from okki_mail_skill.time_policy import AmbiguousTimeWindowError, resolve_time_window


class TimePolicyTests(unittest.TestCase):
    def test_bare_one_to_three_requires_am_pm_confirmation(self):
        with self.assertRaisesRegex(AmbiguousTimeWindowError, "上午.*下午"):
            resolve_time_window(date(2026, 8, 11), "1:00", "3:00")

    def test_explicit_24_hour_window_is_accepted(self):
        window = resolve_time_window(date(2026, 8, 11), "13:00", "16:30")

        self.assertEqual(window.start.isoformat(), "2026-08-11T13:00:00+08:00")
        self.assertEqual(window.end.isoformat(), "2026-08-11T16:30:00+08:00")

    def test_explicit_chinese_period_is_accepted(self):
        window = resolve_time_window(date(2026, 8, 11), "下午1点", "下午3点")

        self.assertEqual(window.start.hour, 13)
        self.assertEqual(window.end.hour, 15)


if __name__ == "__main__":
    unittest.main()

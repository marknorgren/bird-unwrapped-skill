"""Offline solar estimates and year-end checks with invented records."""
from datetime import date, timedelta
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

SCRIPTS = Path(__file__).resolve().parents[1] / "bird-unwrapped/scripts"
sys.path.insert(0, str(SCRIPTS))
import fieldbook
import season


class Season(unittest.TestCase):
    def test_equinox_leap_day_and_station_clock_change(self):
        equinox = season.sunrise(date(2024, 3, 20), 0, 0, ZoneInfo("UTC"))
        self.assertLess(abs((equinox.hour-6)*60+equinox.minute), 10)
        before = date(2026, 3, 7)
        zone = ZoneInfo("America/Chicago")
        a, b = [season.sunrise(before+timedelta(days=i), 40, -90, zone) for i in range(2)]
        self.assertAlmostEqual((b-a).total_seconds()/60, 60+1440, delta=5)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "calendar.csv"
            season.calendar_csv(2024, path, 0, 0, ZoneInfo("UTC"))
            table = fieldbook.sunrise_table(path, 2024, "dawn")
            self.assertEqual(len(table), 366)
            self.assertIn(date(2024, 2, 29), table)
            with self.assertRaises(FileExistsError):
                season.calendar_csv(2024, path, 0, 0, ZoneInfo("UTC"))

    def test_unsupported_polar_year_leaves_no_calendar(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "calendar.csv"
            with self.assertRaisesRegex(ValueError, "sunrise"):
                season.calendar_csv(2026, path, 85, 0, ZoneInfo("UTC"))
            self.assertFalse(path.exists())

    def test_compare_detects_replaced_rows_at_equal_volume_without_printing_times(self):
        with tempfile.TemporaryDirectory() as folder:
            old, fresh = [Path(folder) / name for name in ("before.csv", "after.csv")]
            header = "Date,Time,Sci_Name,Com_Name,Confidence,File_Name\n"
            row = "2026-05-07,07:01:33,Turdus migratorius,American Robin,0.91,recording.wav\n"
            old.write_text(header+row+row)
            fresh.write_text(header+row+row.replace("07:01:33", "19:17:02"))
            command = [sys.executable, "-B", str(SCRIPTS / "season.py"), "compare", "2026",
                       str(old), str(fresh)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("1 earlier row", result.stderr)
            for secret in ("2026-05", "07:01", "recording.wav", "Turdus", folder):
                self.assertNotIn(secret, result.stdout+result.stderr)
            fresh.write_text(header+row+row+row.replace("05-07", "12-31"))
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("1 added", result.stdout)
            self.assertIn("December", result.stdout)
            self.assertIn("January", result.stdout)

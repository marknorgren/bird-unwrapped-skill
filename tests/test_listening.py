"""Small, invented station data. No network, no real locations or recordings."""
import copy
import csv
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bird-unwrapped/scripts"))
import fieldbook as f
import recordings as rec


class Listening(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sun = self.root / "calendar.csv"
        self.sun.write_text("Date,Sunrise\n2026-03-07,06:00\n2026-03-08,07:00:00\n")
        self.source = self.root / "rows.csv"
        with self.source.open("w", newline="") as file:
            rows = csv.writer(file)
            rows.writerow("Date Time Sci_Name Com_Name Confidence File_Name".split())
            for i, (day, time, label) in enumerate([
                (8, "08:30:01", "Robin"), (7, "05:14:59", "Robin"), (7, "05:16:00", "Robin"),
                (8, "06:15:00", "Loon"), (7, "05:15:59", "Robin"), (7, "05:15:00", "Robin"),
                (8, "06:15:00", "Robin"), (8, "08:30:00", "Loon"), (8, "23:00:00", "Loon")
            ]):
                rows.writerow([f"2026-03-{day:02}", time,
                               "Gavia immer" if label == "Loon" else "Turdus migratorius",
                               label, 1 - i / 100, f"clip-{i}.wav"])

    def read(self):
        return f.validate(f.read_csv(self.source, 2026, "dawn", self.sun))

    def test_sunrise_boundaries_ties_unsorted_events_and_privacy(self):
        data = self.read()
        self.assertEqual(data["dawn"]["mornings"], 2)
        self.assertEqual({r["bird"]: (r["first"], r["days"], r["events"])
                          for r in data["dawn"]["rows"]}, {"Robin": (2, 2, 3), "Loon": (1, 1, 2)})
        self.assertEqual(sum(data["months"]), 9)
        private = ("2026-03", "05:15", "06:00", "calendar.csv", "clip-0.wav")
        self.assertFalse(any(s in f.html(data) for s in private))
        self.assertNotIn("dawn", f.read_csv(self.source, 2026, "dawn"))

    def test_incomplete_misdated_or_ambiguous_calendar_fails_closed(self):
        for bad in ("2026-03-07,06:00", "2026-03-07,26:00", "2025-03-08,06:00",
                    "2026-03-07,06:00\n2026-03-07,06:01", "2026-03-08,00:11"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.sun.write_text("Date,Sunrise\n" + bad)
                self.read()
        with self.assertRaises(ValueError):
            f.read_csv(self.source, 2026, "night", self.sun)

    def test_empty_window_is_distinct_from_missing_calendar(self):
        self.sun.write_text("Date,Sunrise\n2026-03-07,10:00\n2026-03-08,10:00\n")
        self.assertEqual(self.read()["dawn"], {"mornings": 0, "rows": []})

    def test_invalid_chart_cannot_ship(self):
        data = self.read()
        for changes in ({"days": 999}, {"first": -1}, {"events": True}, {"clip": 0},
                        {"bird": "Unknown"}, {"time": "06:00"}):
            wrong = copy.deepcopy(data)
            wrong["dawn"]["rows"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                f.validate(wrong)
        for foreign in (True, False):
            wrong = copy.deepcopy(data)
            row = wrong["dawn"]["rows"][0]
            other = "Loon" if row["bird"] == "Robin" else "Robin"
            clip = dict(bird=other, audio="take.wav", month=3, period=1, text="Single note.")
            if not foreign:
                clip.update(bird=row["bird"], source=other)
            wrong["clips"].append(clip)
            row["clip"] = 0
            with self.assertRaises(ValueError):
                f.validate(wrong)

    def test_only_reviewed_window_examples_reach_chart_and_morning_mix(self):
        for i in (0, 3, 4, 8):
            rec.write_wav(self.root / f"clip-{i}.wav", struct.pack("<h", 1000+i)*rec.RATE)
        review = self.root / "review.json"
        rows = rec.review(self.source, self.root, 2026, review, theme="dawn", sunrises=self.sun)
        self.assertEqual([r["file"] for r in rows["primary"] if r["bird"] == "Robin"][0], "clip-4.wav")
        for row in rows["primary"]:
            row.update(reviewed=True, text="A short trill.")
        review.write_text(json.dumps(rows))
        out = self.root / "cuts"
        rec.assemble(self.source, self.root, review, out, seconds=20, sunrises=self.sun)
        data = f.validate(json.loads((out / "book.json").read_text()))
        for row in data["dawn"]["rows"]:
            self.assertEqual(data["clips"][row["clip"]]["bird"], row["bird"])
            self.assertIn(rows["primary"][row["clip"]]["file"], ("clip-3.wav", "clip-4.wav"))
        self.assertEqual(len(data["clips"]), 4)
        self.assertEqual([c["bird"] for c in data["mixes"][0]["cues"]], ["Loon", "Robin"])
        f.build(data, out, self.root / "site")
        self.sun.write_text(self.sun.read_text().replace("06:00", "06:11"))
        for changed in (self.sun, None):
            with self.assertRaisesRegex(ValueError, "calendar"):
                rec.assemble(self.source, self.root, review, self.root / "wrong", sunrises=changed)

    def test_sparse_nights_favor_distinct_evenings_and_never_repeat_a_take(self):
        rows = []
        for i, (day, clock) in enumerate([(8, "14:12"), (8, "21:32"), (9, "01:11"),
                                          (9, "20:01"), (10, "21:00"), (11, "05:59")]):
            rows.append(dict(at=f"2026-03-{day:02} {clock}:00", frames=rec.RATE,
                             sha256=str(i if i != 4 else 3)))
        self.assertEqual(rec.default_plan(rows, "night", None, 300), [1, 3, 5, 2])
        self.assertEqual(rec.default_plan(rows, "field", None, 300), list(range(6)))
        with self.assertRaisesRegex(ValueError, "night"):
            rec.default_plan(rows[:1], "night", None, 300)

    def test_spacing_for_a_five_minute_loop_includes_the_seam(self):
        night = rec.gap_offsets(240*rec.RATE, 11, "night")
        gaps = [b-a for a, b in zip(night, night[1:] + [240*rec.RATE + night[0]])]
        self.assertGreaterEqual(min(gaps), 15*rec.RATE)
        self.assertGreater(max(gaps)-min(gaps), 3*rec.RATE)
        dawn = rec.gap_offsets(160*rec.RATE, 45, "dawn")
        self.assertGreater(dawn[0]+160*rec.RATE-dawn[-1], dawn[22]-dawn[21])
        self.assertEqual(rec.gap_offsets(100, 2, "field"), [25, 75])

    def test_only_ambience_is_cleaned_and_call_samples_survive(self):
        for theme in ("night", "dawn"):
            folder = self.root / theme
            folder.mkdir()
            clip = struct.pack("<h", 21500) * rec.RATE
            bed = struct.pack("<h", 13) * (rec.RATE*10)
            rec.write_wav(folder / "clip.wav", clip)
            rec.write_wav(folder / "bed.wav", bed)
            data = dict(theme=theme, clips=[dict(bird="Loon", audio="clip.wav", month=3,
                                                 period=0, text="Short trill.")], mixes=[])
            with patch.object(rec.ambience, "clean", return_value=bytes(len(bed))) as clean:
                rec.arrange(data, folder, 10, [0], folder / "bed.wav")
            clean.assert_called_once_with(bed, dawn=theme == "dawn")
            cue = data["mixes"][0]["cues"][0]
            with wave.open(str(folder / "track.wav")) as track:
                track.setpos(round(cue["start"]*rec.RATE))
                self.assertEqual(track.readframes(rec.RATE), clip)

    def test_default_night_duration_caps_and_quiet_intervals(self):
        rows = [dict(at=f"2026-03-{i+1:02} 23:00:00", frames=rec.RATE*5, sha256=str(i)) for i in range(18)]
        self.assertEqual(len(rec.default_plan(rows, "night", None, 300)), 11)
        for row in rows:
            row["frames"] = rec.RATE*30
        self.assertEqual(len(rec.default_plan(rows, "night", None, 300)), 6)
        rec.write_wav(self.root/"clip-8.wav", struct.pack("<h", 1200)*rec.RATE)
        review = self.root/"night.json"
        sheet = rec.review(self.source, self.root, 2026, review, theme="night", report=False)
        sheet["primary"][0].update(reviewed=True, text="A short note.")
        review.write_text(json.dumps(sheet))
        folder = self.root/"night"
        with patch.object(rec, "arrange") as mix:
            rec.assemble(self.source, self.root, review, folder, bed=self.root/"bed.wav")
        self.assertEqual(mix.call_args.args[2:4], (300, [0]))

    def test_noise_detection_requires_persistence_and_reduces_the_tone(self):
        rate = rec.RATE
        for hz, dawn in ((367, False), (431, True), (1182, True)):
            phase = 2*math.pi*hz/rate
            samples = [round(3200*math.sin(i*phase)) for i in range(5*rate)]
            pcm = struct.pack(f"<{len(samples)}h", *samples)
            clean = rec.ambience.clean(pcm, dawn=dawn)
            self.assertEqual(len(pcm), len(clean))
            filtered = struct.unpack(f"<{len(samples)}h", clean)
            self.assertLess(sum(v*v for v in filtered[rate:-rate]),
                            sum(v*v for v in samples[rate:-rate])/10)
            brief = pcm[:rate] + bytes(len(pcm)-rate)
            self.assertEqual(rec.ambience.clean(brief, dawn=dawn), brief)

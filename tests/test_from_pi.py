"""Exercise the exact SSH reader with disposable station homes, without a network."""
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
import shlex
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
IMPORT = ROOT / 'bird-unwrapped/scripts/from_pi.py'
SSH = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
fixture = Path(__file__).resolve().parent.parent
(fixture / 'args.json').write_text(json.dumps(sys.argv[1:]))
os.environ['HOME'] = str(fixture / 'station')
os.environ['TZ'] = 'UTC'
if os.environ.get('FAKE_SSH') == 'noisy':
    print('Host key verification failed ' + 'private remote message' * 10000, file=sys.stderr)
    sys.exit(255)
if os.environ.get('FAKE_SSH') == 'unexpected':
    print('["source","pi"]')
    print('["row","2026-03-04","05:23:41","Turdus migratorius","American Robin",0.92]')
    print('["clip",1,"wav","YQ=="]')
    print('["done",1,0]')
    sys.exit(0)
if os.environ.get('FAKE_SSH') == 'diagnostic':
    print(os.environ['MESSAGE'], file=sys.stderr)
    sys.exit(255)
if os.environ.get('FAKE_SSH') == 'fail':
    print('private remote message', file=sys.stderr)
    sys.exit(255)
if os.environ.get('FAKE_SSH') == 'short':
    print('["source","pi"]')
    print('["row","2026-03-04","05:23:41","Turdus migratorius","American Robin",0.92]')
    sys.exit(0)
if sys.argv[-1] != 'python3 -I -B -':
    sys.exit(2)
os.execv(sys.executable, [sys.executable, '-I', '-B', '-'])
'''


def create_db(path, schema, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.executescript(schema)
        connection.executemany('INSERT INTO detections VALUES (' + ','.join('?' * len(records[0])) + ')',
                               records)
        connection.commit()
    finally:
        connection.close()


def audio(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), 'wb') as out:
        out.setparams((1, 2, 24000, 0, 'NONE', ''))
        out.writeframes(b'\x40\x01\xc0\xfe' * 12000)


def fingerprint(folder):
    return {str(f.relative_to(folder)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in folder.rglob('*') if f.is_file() and not f.is_symlink()}


class FromPi(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='private station ')
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.home = self.base / 'station'
        self.home.mkdir()
        self.db = self.home / 'BirdNET-Pi/scripts/birds.db'
        self.go = self.home / 'birdnet-go-app/data'
        self.out = self.base / 'my recap'
        self.by_date = self.home / 'BirdSongs/Extracted/By_Date/2026-03-04/American_Robin'
        fake = self.base / 'bin/ssh'
        fake.parent.mkdir()
        fake.write_text(SSH)
        fake.chmod(0o700)
        self.env = dict(os.environ, PATH=str(fake.parent) + os.pathsep + os.environ['PATH'])

    def pi(self, clips=('dawn.wav',)):
        create_db(self.db, '''
            CREATE TABLE detections (Date TEXT, Time TEXT, Sci_Name TEXT, Com_Name TEXT,
                Confidence REAL, File_Name TEXT, Lat REAL, Lon REAL, Comment TEXT);
        ''', [(day, '05:23:41', 'Turdus migratorius', 'American Robin', .98 - i / 100,
               name, 12.345678, 98.765432, 'private remote message')
              for i, (day, name) in enumerate([('2026-03-04', n) for n in clips] +
                                              [('2025-12-31', 'previous.wav'), ('2027-01-01', '')])])

    def go_db(self, second_source=False):
        # 00:30 UTC on 1 January is still the previous year in Chicago.
        start = int(datetime(2026, 1, 1, 0, 30, tzinfo=timezone.utc).timestamp())
        end = int(datetime(2027, 1, 1, 0, 30, tzinfo=timezone.utc).timestamp())
        create_db(self.go / 'birdnet.db', '''
            CREATE TABLE labels (id INTEGER, scientific_name TEXT, taxonomic_class_id INTEGER);
            INSERT INTO labels VALUES (1,'Gavia immer',3),(2,'Canis lupus',4);
            CREATE TABLE taxonomic_classes (id INTEGER, name TEXT);
            INSERT INTO taxonomic_classes VALUES (3,'Aves'),(4,'Mammalia');
            CREATE TABLE audio_sources (id INTEGER, source_type TEXT);
            INSERT INTO audio_sources VALUES (7,'audio_card'),(8,'import'),(9,'rtsp');
            CREATE TABLE detection_reviews (detection_id INTEGER, verified TEXT);
            INSERT INTO detection_reviews VALUES (4,'false_positive');
            CREATE TABLE detections (id INTEGER, detected_at INTEGER, label_id INTEGER,
                confidence REAL, clip_name TEXT, source_id INTEGER);
        ''', [(1, start, 1, .9, '', 7), (2, end, 1, .91, '2026/12/call.wav', 7),
              (3, end, 1, .9, '', 8), (4, end, 1, .99, '', 7), (5, end, 2, .9, '', 7),
              (6, end, 1, .98, 'birdnetpi-import/old.wav', 7)] +
             ([(7, end, 1, .93, '', 9)] if second_source else []))

    def invoke(self, *options, host='gardenpi', ok=True, year=2026, dest=None):
        output = dest or self.out
        before = fingerprint(self.home)
        result = subprocess.run([sys.executable, '-B', str(IMPORT), host, str(year),
                                 str(output), *options], cwd=self.base, env=self.env,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(before, fingerprint(self.home))
        self.assertNotIn('Traceback', result.stderr)
        self.assertNotIn('private remote message', result.stdout + result.stderr)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())
        return result

    def rows(self):
        with (self.out / 'detections.csv').open(newline='') as f:
            return list(csv.DictReader(f))

    def test_private_sunrises_chart_and_time_preference_keep_all_counts(self):
        self.pi(('road.wav', 'dawn.wav', 'night.wav'))
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE detections SET Time='13:20:00' WHERE File_Name='road.wav'")
            db.execute("UPDATE detections SET Time='06:23:41' WHERE File_Name='dawn.wav'")
            db.execute("UPDATE detections SET Time='21:02:15' WHERE File_Name='night.wav'")
        for name in ('road.wav', 'dawn.wav', 'night.wav'):
            audio(self.by_date / name)
        sun = self.base / 'personal-calendar.csv'
        sun.write_text('Date,Sunrise\n2026-03-04,06:03:37\n')
        self.invoke('--theme', 'dawn', '--sunrises', str(sun), '--clips-per-species', '1')
        site = (self.out / 'site/index.html').read_text()
        self.assertIn('"mornings":1', site)
        self.assertIn('"count":3', site)
        self.assertNotIn('06:03:37', site)
        self.assertNotIn(sun.name, (self.base / 'args.json').read_text() + site)
        primary = json.loads((self.out / 'candidates.json').read_text())['primary']
        self.assertEqual([r['at'] for r in primary], ['2026-03-04 06:23:41'])
        night = self.base / 'night'
        self.invoke('--theme', 'night', '--clips-per-species', '1', dest=night)
        primary = json.loads((night / 'candidates.json').read_text())['primary']
        self.assertEqual([r['at'] for r in primary], ['2026-03-04 21:02:15'])

    def test_bad_calendar_stops_before_ssh(self):
        sun = self.base / 'wrong.csv'
        sun.write_text("Date,Sunrise\n2026-03-04,wrong\n")
        self.invoke('--theme', 'dawn', '--sunrises', str(sun), ok=False)
        self.assertFalse((self.base / 'args.json').exists())

    def test_focus_keeps_full_counts_and_more_than_five_requested_recordings(self):
        names = [f'call-{i}.wav' for i in range(8)]
        self.pi(names)
        for name in names:
            audio(self.by_date / name)
        with sqlite3.connect(self.db) as db:
            db.execute("INSERT INTO detections VALUES ('2026-03-04','13:05:01','Gavia immer',"
                       "'Common Loon',.99,'other.wav',NULL,NULL,NULL)")
        audio(self.by_date.parent / 'Common_Loon/other.wav')
        self.invoke('--theme', 'night', '--clip-species', ' american ROBIN ', '--clips-per-species', '7')
        self.assertEqual(len(self.rows()), 9)
        self.assertEqual(len(list((self.out / 'takes').iterdir())), 7)
        self.assertEqual([r['File_Name'] for r in self.rows() if r['Com_Name'] == 'Common Loon'], [''])
        sheet = json.loads((self.out / 'candidates.json').read_text())
        self.assertEqual(len(sheet['primary']), 7)
        self.assertTrue(all(r['bird'] == 'American Robin' and r['reviewed'] is False for r in sheet['primary']))
        self.assertIn('Common Loon', (self.out / 'site/index.html').read_text())
        self.assertNotIn('ROBIN', (self.base / 'args.json').read_text())

    def test_focus_offers_a_different_date_before_a_nearby_repeat(self):
        self.pi(['a.wav', 'b.wav'])
        for name in ['a.wav', 'b.wav']:
            audio(self.by_date / name)
        with sqlite3.connect(self.db) as db:
            db.execute("INSERT INTO detections VALUES ('2026-08-11','21:05:01','Turdus migratorius',"
                       "'American Robin',.84,'late.wav',NULL,NULL,NULL)")
        audio(self.by_date.parents[1] / '2026-08-11/American_Robin/late.wav')
        self.invoke('--clip-species', 'American Robin', '--clips-per-species', '2')
        self.assertEqual([r['Date'] for r in self.rows() if r['File_Name']], ['2026-03-04', '2026-08-11'])
        self.assertEqual(len(self.rows()), 3)
        sheet = json.loads((self.out / 'candidates.json').read_text())
        self.assertEqual([r['at'] for r in sheet['primary']], ['2026-03-04 05:23:41', '2026-08-11 21:05:01'])
        self.assertNotIn('21:05:01', (self.out / 'site/index.html').read_text())

    def test_go_focus_uses_scientific_name_when_common_name_absent(self):
        self.go_db()
        audio(self.go / 'clips/2026/12/call.wav')
        self.invoke('--source', 'go', '--timezone', 'America/Chicago', '--clip-species', 'gavia IMMER',
                    '--clips-per-species', '12')
        self.assertEqual(len(list((self.out / 'takes').iterdir())), 1)

    def test_local_export_supports_a_deeper_queue_without_dropping_other_birds(self):
        files = [f'take-{i}.wav' for i in range(7)]
        self.pi(files)
        for name in files:
            audio(self.by_date / name)
        self.invoke('--clip-species', 'Turdus migratorius', '--clips-per-species', '7')
        cli = IMPORT.with_name('recordings.py')
        for label, size in [(None, 5), ('American Robin', 7), ('Turdus migratorius', 7), ('Robin', 0)]:
            path = self.out / f'sheet-{label}.json'
            result = subprocess.run([sys.executable, '-B', str(cli), 'review', str(self.out / 'detections.csv'),
                                     str(self.out / 'takes'), '2026', str(path),
                                     *(['--clip-species', label] if label else [])],
                                    cwd=self.base, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(json.loads(path.read_text())['primary']), size)

    def test_ssh_diagnostics_drain_long_messages_without_logging_them(self):
        self.env['FAKE_SSH'] = 'noisy'
        self.assertIn('host key', self.invoke(ok=False).stderr)

    def test_unrequested_audio_stops_the_transfer(self):
        self.env['FAKE_SSH'] = 'unexpected'
        self.assertIn('unexpected station response',
                      self.invoke('--clip-species', 'Gavia immer', '--clips-per-species', '2', ok=False).stderr)

    def test_focus_does_not_fall_back_to_substrings_or_other_species(self):
        self.pi()
        audio(self.by_date / 'dawn.wav')
        result = self.invoke('--clip-species', 'Robin', '--clips-per-species', '3')
        self.assertIn('No matching species', result.stdout)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(list((self.out / 'takes').iterdir()), [])

    def test_focus_requires_an_explicit_bounded_audio_request(self):
        for name, count in [('   ', '1'), ('Bird\nName', '1'), ('Turdus migratorius', '0'),
                            ('Gavia immer', '-1'), ('Common Loon', '501')]:
            self.invoke('--clip-species', name, '--clips-per-species', count, ok=False)
        self.assertFalse((self.base / 'args.json').exists())

    def test_ssh_diagnostics_are_specific_and_redacted(self):
        for diagnostic, expected in [('Connection closed by', 'closed'), ('Permission denied', 'login'),
                                     ('Host key verification failed', 'host key'),
                                     ('Connection timed out', 'reach'), ('No route to host', 'reach'),
                                     ('Could not resolve hostname', 'resolve'), ('python3: not found', 'Python')]:
            with self.subTest(mode=diagnostic):
                self.env['FAKE_SSH'] = 'diagnostic'
                self.env['MESSAGE'] = diagnostic + ' private remote message'
                self.assertIn(expected, self.invoke(ok=False).stderr)
                self.assertFalse(any(self.base.rglob('detections.csv')))

    def test_pi_to_private_site_uses_one_source_and_no_audio_by_default(self):
        self.pi()
        self.go_db()
        audio(self.by_date / 'dawn.wav')
        run = self.invoke()
        self.assertIn('BirdNET-Pi', run.stdout)
        self.assertEqual(self.rows(), [dict(Date='2026-03-04', Time='05:23:41',
                                            Sci_Name='Turdus migratorius', Com_Name='American Robin',
                                            Confidence='0.98', File_Name='')])
        self.assertFalse((self.out / 'takes').exists())
        self.assertFalse((self.out / 'candidates.json').exists())
        page = (self.out / 'site/index.html').read_text()
        self.assertIn('American Robin', page)
        for forbidden in ('2026-03-04', '05:23:41', 'gardenpi', '12.345678', '98.765432',
                          'private remote message', 'dawn.wav', 'Gavia immer', str(self.home)):
            self.assertNotIn(forbidden, page)
        self.assertFalse(self.out.stat().st_mode & 0o077)
        args = json.loads((self.base / 'args.json').read_text())
        self.assertIn('BatchMode=yes', args)
        self.assertIn('StrictHostKeyChecking=yes', args)
        self.assertIn('UpdateHostKeys=no', args)
        self.assertEqual(args[-2:], ['gardenpi', 'python3 -I -B -'])

    def test_go_local_year_filters_imports_rejections_and_nonbirds(self):
        self.go_db()
        self.invoke('--source', 'go', '--timezone', 'America/Chicago')
        self.assertEqual(len(self.rows()), 1)
        row, = self.rows()
        self.assertEqual((row['Date'], row['Time'], row['Sci_Name']),
                         ('2026-12-31', '18:30:00', 'Gavia immer'))
        self.assertIn('Gavia immer', (self.out / 'site/index.html').read_text())

    def test_pi_audio_falls_back_to_an_available_regular_file_and_queues_it(self):
        self.pi(('expired.wav', '../escape.wav', 'external.wav', 'good.wav', 'other.wav'))
        audio(self.by_date.parent / 'escape.wav')
        audio(self.home / 'secret.wav')
        self.by_date.mkdir(exist_ok=True)
        (self.by_date / 'external.wav').symlink_to(self.home / 'secret.wav')
        audio(self.by_date / 'good.wav')
        audio(self.by_date / 'other.wav')
        run = self.invoke('--clips-per-species', '1', '--theme', 'dawn')
        self.assertEqual([row['File_Name'] for row in self.rows()], ['', '', '', 'take-4.wav', ''])
        self.assertEqual([f.name for f in (self.out / 'takes').iterdir()], ['take-4.wav'])
        sheet = json.loads((self.out / 'candidates.json').read_text())
        self.assertEqual(sheet['theme'], 'dawn')
        self.assertEqual(len(sheet['primary']), 1)
        self.assertFalse(sheet['primary'][0]['reviewed'])
        self.assertEqual(sheet['primary'][0]['row'], 5)
        self.assertFalse((self.out / 'site/media').exists())
        self.assertIn('candidates.json', run.stdout)
        self.assertNotIn('missing files', run.stdout)
        command, = [line for line in run.stdout.splitlines() if 'recordings.py' in line]
        result = subprocess.run(shlex.split(command), cwd=self.base, env=self.env,
                                input='\n', text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads((self.out / 'review.json').read_text())['primary'])

    def test_go_requires_a_single_recorder_and_handles_nested_clips(self):
        self.go_db(second_source=True)
        audio(self.go / 'clips/2026/12/call.wav')
        params = ['--source', 'go', '--timezone', 'America/Chicago']
        self.assertIn('--source-id', self.invoke(*params, ok=False).stderr)
        self.invoke(*params, '--source-id', '7', '--clips-per-species', '1')
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0]['File_Name'], 'take-1.wav')
        self.assertFalse(json.loads((self.out / 'candidates.json').read_text())['primary'][0]['reviewed'])

    def test_auto_uses_go_only_if_pi_store_is_absent(self):
        self.go_db()
        self.assertIn('BirdNET-Go', self.invoke().stdout)
        self.assertEqual(self.rows()[0]['Time'], '00:30:00')
        self.pi()
        self.db.write_bytes(b'not a database')
        result = self.invoke(dest=self.base / 'new site', ok=False)
        self.assertIn('SQLite', result.stderr)

    def test_empty_year_or_missing_database_never_creates_a_site(self):
        self.assertIn('database', self.invoke(ok=False).stderr)
        self.pi()
        self.assertIn('year', self.invoke(year=2001, ok=False).stderr)
        self.assertIn('database', self.invoke('--source', 'go', ok=False).stderr)
        self.assertIn('timezone', self.invoke('--source', 'go', '--timezone',
                                             'Bad/Zone', '--database', str(self.db), ok=False).stderr)

    def test_custom_paths_and_identity_stay_out_of_the_remote_command(self):
        self.pi()
        audio(self.by_date / 'dawn.wav')
        key = self.base / 'test key.pub'
        key.touch()
        custom = self.home / "bird's data file.db"
        self.db.rename(custom)
        self.invoke('--source', 'pi', '--database', str(custom), '--clips-dir',
                    str(self.home / 'BirdSongs/Extracted/By_Date'), '--clips-per-species', '1',
                    '--identity', str(key), host='birder@gardenpi')
        self.assertEqual(self.rows()[0]['File_Name'], 'take-1.wav')
        args = json.loads((self.base / 'args.json').read_text())
        self.assertEqual(args[-2:], ['birder@gardenpi', 'python3 -I -B -'])
        self.assertNotIn(str(custom), args)
        self.assertIn('IdentitiesOnly=yes', args)

    def test_bad_target_and_occupied_output_refuse_before_ssh(self):
        for host in ('https://example.invalid', 'password:abc@place', 'a@b@c', 'pi; true',
                     'bird $(echo no)', '-wrong', 'gardenpi/'):
            self.invoke(host=host, ok=False)
        self.invoke('--source-id', '4', ok=False)
        self.invoke('--database', 'relative.db', '--source', 'pi', ok=False)
        self.invoke('--clips-per-species', '6', ok=False)
        self.out.mkdir()
        note = self.out / 'important'
        note.write_text('keep')
        result = subprocess.run([sys.executable, '-B', str(IMPORT), 'gardenpi', '2026', str(self.out)],
                                cwd=self.base, env=self.env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Nothing was overwritten', result.stderr)
        self.assertEqual(note.read_text(), 'keep')
        self.assertFalse((self.base / 'args.json').exists())

    def test_no_ffmpeg_needed_for_silent_recap(self):
        # Leave only Python and the local SSH stand-in on PATH.
        (self.base / 'bin/python3').symlink_to(sys.executable)
        self.env['PATH'] = str(self.base / 'bin')
        self.pi()
        self.assertIn('FFmpeg', self.invoke('--clips-per-species', '1', ok=False).stderr)
        self.assertFalse((self.base / 'args.json').exists())
        self.invoke()

    def test_ssh_failure_or_incomplete_transfer_never_returns_partial_data(self):
        for mode in ('fail', 'short'):
            self.env['FAKE_SSH'] = mode
            result = self.invoke(ok=False)
            self.assertIn('Pi import stopped', result.stderr)
            if mode == 'fail':
                self.assertIn('SSH', result.stderr)
            self.assertFalse(any(self.base.rglob('detections.csv')))

    def test_expired_or_undecodable_audio_keeps_the_site_silent(self):
        self.pi(('gone.wav', 'bad.wav'))
        self.by_date.mkdir(parents=True)
        (self.by_date / 'bad.wav').write_bytes(b'not audio')
        result = self.invoke('--clips-per-species', '1')
        self.assertIn('No playable candidates', result.stdout)
        self.assertNotIn('1 labels with audio', result.stdout)
        self.assertEqual(json.loads((self.out / 'candidates.json').read_text())['primary'], [])
        self.assertIn('American Robin', (self.out / 'site/index.html').read_text())
        self.assertEqual(len(self.rows()), 2)

    def test_compressed_clips_are_converted_into_local_review_wavs(self):
        self.pi(('robin.flac',))
        audio(self.by_date / 'source.wav')
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(self.by_date / 'source.wav'),
                        str(self.by_date / 'robin.flac')], check=True, timeout=10)
        self.invoke('--clips-per-species', '1')
        self.assertEqual(self.rows()[0]['File_Name'], 'take-1.wav')
        with wave.open(str(self.out / 'takes/take-1.wav'), 'rb') as cut:
            self.assertEqual(cut.getnframes(), cut.getframerate())
        self.assertEqual(len(json.loads((self.out / 'candidates.json').read_text())['primary']), 1)

    def test_row_without_a_species_label_is_reported_and_omitted(self):
        self.pi()
        with sqlite3.connect(self.db) as db:
            db.execute("INSERT INTO detections VALUES ('2026-01-01','06:00:00','Noise','Noise',.91,"
                       "NULL,NULL,NULL,NULL)")
        result = self.invoke()
        self.assertIn('Skipped 1 row without', result.stdout)
        self.assertEqual(len(self.rows()), 1)
        self.assertNotIn('Noise', (self.out / 'site/index.html').read_text())

    def test_suspicious_station_labels_are_never_reflected(self):
        self.pi()
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE detections SET Com_Name = '<b>private remote message</b>'")
        self.invoke(ok=False)


if __name__ == '__main__':
    unittest.main()

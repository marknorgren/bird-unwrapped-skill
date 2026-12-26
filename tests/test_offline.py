"""Offline release checks. No browser, account or network access."""
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote, urlsplit

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('demo_builder', ROOT / 'tools/build_demo.py')
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        self.targets.extend(value for key, value in attrs if key in ('href', 'src') and value)


def file_hashes(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob('*') if p.is_file()}


class OfflineRelease(unittest.TestCase):
    def test_portable_skill_is_unchanged(self):
        expected = json.loads((ROOT / 'tests/skill-sha256.json').read_text())
        actual = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (ROOT / 'bird-unwrapped').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
        self.assertEqual(expected, actual)

    def test_invented_first_build_and_occupied_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'first'
            command = [sys.executable, str(ROOT / 'tools/first_build.py'), '--output', str(output)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            book = builder.rendered_book(output)
            self.assertEqual((sum(b['count'] for b in book['birds']), len(book['birds']), book['days']), (4, 3, 3))
            self.assertEqual(book['clips'], [])
            before = file_hashes(output)
            again = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(again.returncode, 0)
            self.assertIn('Nothing was overwritten', again.stderr)
            self.assertEqual(before, file_hashes(output))

    def test_demo_audits_and_reproduces_exactly(self):
        demo = ROOT / 'demo'
        self.assertTrue((demo / 'index.html').is_file(), 'Build the public demo before release.')
        for slug, *_ in builder.EDITIONS:
            book = builder.rendered_book(demo / slug)
            self.assertEqual(book['theme'], slug)
            self.assertEqual(book['unit'], 'detections')
            self.assertGreater(len(book['clips']), 0)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'demo'
            builder.build(demo, output)
            self.assertEqual(file_hashes(demo), file_hashes(output))
            with self.assertRaisesRegex(ValueError, 'Nothing was overwritten'):
                builder.build(demo, output)

    def test_demo_invites_a_listener_and_credits_the_recordings(self):
        root = ROOT / 'demo'
        page = (root / 'index.html').read_text(encoding='utf-8')
        self.assertIn('Upper Midwest', page)
        self.assertNotIn('1 reference portraits', page)
        self.assertNotIn('autoplay', page.lower())
        self.assertIn('https://github.com/marknorgren/bird-unwrapped-skill', page)
        self.assertIn('guide.html#rights', page)
        for slug, *_ in builder.EDITIONS:
            book = builder.rendered_book(root / slug)
            for key in ('photos', 'clips'):
                prop = 'image' if key == 'photos' else 'audio'
                self.assertTrue(any(slug + '/' + row[prop] in page for row in book[key]))
            self.assertIn(f'{slug}/index.html', page)
            self.assertIn('Upper Midwest', book['description'])
            self.assertTrue(all('source' not in c for c in book['clips']))
            self.assertEqual({b['name'] for b in book['birds']}, {c['bird'] for c in book['clips']})
            self.assertEqual({c['bird'] for c in book['clips']}, {p['bird'] for p in book['photos']})
            self.assertEqual(sum(book['periods']), sum(book['months']))
            self.assertNotRegex(json.dumps(book), r'\b\d{4}-\d\d-\d\d\b|\b\d{1,2}:\d{2}:\d{2}\b')

    def test_packaged_skill_contains_only_source_and_license(self):
        import zipfile
        expected = json.loads((ROOT / 'tests/skill-sha256.json').read_text())
        expected['bird-unwrapped/LICENSE'] = hashlib.sha256((ROOT / 'LICENSE').read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bird-unwrapped.zip'
            builder.package_skill(path)
            with zipfile.ZipFile(path) as z:
                self.assertEqual(len(z.infolist()), len(expected))
                self.assertEqual({n: hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()}, expected)
                self.assertTrue(all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in z.infolist()))

    def test_documentation_links_resolve(self):
        for page in ROOT.rglob('*.md'):
            if any(part in ('build', 'private') for part in page.relative_to(ROOT).parts):
                continue
            for target in re.findall(r'\[[^\]]*\]\(([^)]+)\)', page.read_text(encoding='utf-8')):
                parts = urlsplit(target)
                if parts.scheme or not parts.path:
                    continue
                self.assertTrue((page.parent / unquote(parts.path)).exists(), (str(page.relative_to(ROOT)), target))

    def test_demo_local_links_resolve(self):
        demo = ROOT / 'demo'
        pages = list(demo.rglob('*.html'))
        self.assertGreaterEqual(len(pages), 4)
        for page in pages:
            parser = Links()
            parser.feed(page.read_text(encoding='utf-8'))
            for target in parser.targets:
                parts = urlsplit(target)
                if parts.scheme or not parts.path:
                    continue
                path = (page.parent / unquote(parts.path)).resolve()
                self.assertTrue(path.is_relative_to(demo.resolve()), (page.name, target))
                self.assertTrue(path.exists(), (page.name, target))


if __name__ == '__main__':
    unittest.main()

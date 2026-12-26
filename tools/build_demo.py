"""Build or reproduce the offline demo using the portable fieldbook renderer."""
import argparse
import base64
import hashlib
import zipfile
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
from html import escape

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('fieldbook', ROOT / 'bird-unwrapped/scripts/fieldbook.py')
fieldbook = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fieldbook)
EDITIONS = (
    ('dawn', 'The morning chorus', 'American Goldfinch', 'Listen for a trill that gathers speed, then a cascade of higher notes.'),
    ('night', 'Night on the lake', 'Common Loon', 'Hear a low whistle give way to a rippling tremolo and two rising notes.'),
)


def rendered_book(folder):
    fieldbook.audit(folder)
    text = (folder / 'index.html').read_text(encoding='utf-8')
    payload = text.partition(fieldbook.MARKER)[2].partition('</script>')[0]
    return fieldbook.validate(json.loads(payload), rendered=True)


def package_skill(path):
    """Create a deterministic code-only archive from the reviewed file manifest."""
    manifest = json.loads((ROOT / 'tests/skill-sha256.json').read_text(encoding='utf-8'))
    source = ROOT / 'bird-unwrapped'
    entries = {'bird-unwrapped/LICENSE': (ROOT / 'LICENSE').read_bytes()}
    for name, checksum in manifest.items():
        entry = Path(name)
        file = ROOT / entry
        if (entry.parts[:1] != ('bird-unwrapped',) or '..' in entry.parts or
                not file.resolve().is_relative_to(source) or file.is_symlink() or
                entry.as_posix() != name or '\\' in name or name in entries):
            raise ValueError('Invalid source path in the skill manifest.')
        raw = file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != checksum:
            raise ValueError(f'Review the change to {name} before packaging.')
        entries[name] = raw
    with zipfile.ZipFile(path, 'x') as archive:
        for name, data in sorted(entries.items()):
            item = zipfile.ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED)


def shell(template, **values):
    markup = (ROOT / 'tools' / template).read_text(encoding='utf-8')
    for key, value in values.items():
        markup = markup.replace('{{' + key + '}}', value)
    return markup


def landing(books, download=''):
    cards, credits = [], []
    for slug, title, subject, caption in EDITIONS:
        book = books[slug]
        total = sum(b['count'] for b in book['birds'])
        photo = next((p for p in book['photos'] if p['bird'] == subject), None)
        takes = [c for c in book['clips'] if c['bird'] == subject and 'source' not in c]
        if not photo or not takes:
            raise ValueError(f'This demo needs a credited portrait and clip of {subject}.')
        src = f"{slug}/{photo['image']}"
        sample = f"{slug}/{takes[-1]['audio']}"
        license_url, label = (
            ('licenses/by/4.0/', 'CC BY 4.0') if photo['license'] == 'cc-by'
            else ('publicdomain/zero/1.0/', 'CC0')
        )
        credits.append(f"""<p>{escape(subject)} · {escape(photo['credit'])} ·
<a href="https://www.inaturalist.org/photos/{photo['id']}">iNaturalist</a> ·
<a href="https://creativecommons.org/{license_url}">{label}</a></p>""")
        cards.append(f"""<article class="{slug}">
<a class="image" href="{slug}/index.html" aria-label="Open {title.lower()} · {escape(subject)}">
<img src="{src}" alt="{escape(subject)}"></a>
<div class="copy">
<div class="line"><small>{escape(subject)}</small><span>Sample of {total} {book['unit']}</span></div>
<h2><a href="{slug}/index.html">{title}</a></h2>
<p>{caption}</p>
<div class="actions">
<audio src="{sample}" preload="none" data-bird="{escape(subject)}"></audio>
<button type="button" aria-pressed="false" aria-label="Play sample · {escape(subject)}">
<svg width="15" height="16" aria-hidden="true" viewBox="0 0 15 16"><path class="play" d="M3 1v14L14 8Z"/><path class="pause" d="M2 2h4v12H2zm7 0h4v12H9z"/></svg>
<span>Play sample</span></button>
<a class="go" href="{slug}/index.html" aria-label="Open recap · {title}">Open recap <span aria-hidden="true">→</span></a>
</div></div></article>""")
    player = (ROOT / 'bird-unwrapped/scripts/player.html').read_text(encoding='utf-8')
    logo = player.partition('class="brand">')[2].partition('</svg>')[0] + '</svg>'
    page = shell('home.html', CARDS='\n'.join(cards), CREDITS='\n'.join(credits),
                 LOGO=logo, DOWNLOAD=download)
    script = page.partition('<script>')[2].partition('</script>')[0]
    integrity = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return page.replace('{{HASH}}', integrity)


def guide(download=''):
    license_text = (ROOT / 'LICENSE').read_text(encoding='utf-8')
    return shell('guide.html', LICENSE=escape(license_text), DOWNLOAD=download)


def build(source, output, with_skill=False):
    if output.exists() or output.is_symlink():
        raise ValueError(f'{output} already exists. Nothing was overwritten. Choose a new folder with --output.')
    for slug, *_ in EDITIONS:
        if not any((source / slug / name).is_file() for name in ('book.json', 'index.html')):
            raise ValueError(f'Missing {slug} input. Use the full project ZIP or point --input '
                             'at a folder containing both dawn and night.')
    if shutil.which('ffmpeg') is None:
        raise ValueError('Open demo/index.html to listen without rebuilding. To rebuild, install '
                         'FFmpeg and check that ffmpeg -version works in this terminal.')
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError('Cannot create the parent folder. Use --output with a writable directory path.') from exc
    books = {}
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / 'demo'
        stage.mkdir()
        for slug, *_ in EDITIONS:
            folder = source / slug
            if (folder / 'book.json').is_file():
                book = fieldbook.validate(json.loads((folder / 'book.json').read_text(encoding='utf-8')))
                if book['theme'] != slug:
                    raise ValueError('Edition theme does not match its folder.')
                fieldbook.build(book, folder, stage / slug)
                books[slug] = rendered_book(stage / slug)
            else:
                book = rendered_book(folder)
                if book['theme'] != slug:
                    raise ValueError('Edition theme does not match its folder.')
                shutil.copytree(folder, stage / slug)
                (stage / slug / 'index.html').write_text(fieldbook.html(book), encoding='utf-8')
                fieldbook.audit(stage / slug)
                books[slug] = book
        download = ''
        if with_skill:
            package_skill(stage / 'bird-unwrapped.zip')
            download = ' · <a href="bird-unwrapped.zip" download>Download the skill (ZIP)</a>'
        (stage / 'index.html').write_text(landing(books, download), encoding='utf-8')
        (stage / 'guide.html').write_text(guide(download), encoding='utf-8')
        for name in ('LICENSE', 'MEDIA-RIGHTS.md'):
            shutil.copyfile(ROOT / name, stage / name)
        stage.rename(output)
    return books


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'demo', help='Folder with dawn and night native books or generated fieldbooks')
    parser.add_argument('--output', type=Path, default=ROOT / 'build/demo', help='New output folder (defaults to build/demo)')
    parser.add_argument('--with-skill', action='store_true', help='Include the portable source ZIP and MIT license')
    args = parser.parse_args()
    try:
        books = build(args.input, args.output, args.with_skill)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f'Demo build stopped. {exc}\n')
    for slug, book in books.items():
        print(f'{slug} — {sum(b["count"] for b in book["birds"]):,} {book["unit"]}, {len(book["clips"])} reviewed excerpts')
    print(f'Open {args.output / "index.html"}')


if __name__ == '__main__':
    main()

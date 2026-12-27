"""Read one station over SSH. Uses only the Pi's Python standard library.

from_pi.py sends this file to Python on stdin and calls run with typed options.
Return year-scoped fields, never database files, configuration or source paths.
"""
import base64
from collections import Counter
from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
import stat
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_ROWS = 1_000_000
MAX_FOCUSED = 500
MAX_CLIP = 8 * 1024 * 1024
MAX_AUDIO = 96 * 1024 * 1024
AUDIO = {'mp3', 'wav', 'flac', 'ogg', 'opus', 'aac', 'm4a'}


class Stop(Exception):
    """Only fixed error codes may cross the connection."""


def send(*values):
    print(json.dumps(values, allow_nan=False, separators=(',', ':')))


def station(options):
    home = Path.home()
    default = {'pi': home / 'BirdNET-Pi/scripts/birds.db',
               'go': home / 'birdnet-go-app/data/birdnet.db'}
    source = options['source']
    if source == 'auto':
        source = 'pi' if default['pi'].is_file() else 'go'
    database = Path(options['database']) if options['database'] else default[source]
    if not database.is_file():
        raise Stop('missing')
    if options['clips_dir']:
        root = Path(options['clips_dir'])
    else:
        root = home / 'BirdSongs/Extracted/By_Date' if source == 'pi' else database.parent / 'clips'
    return source, database, root


def pi_rows(db, year, audio):
    filename = 'File_Name' if audio else 'NULL'
    sql = f"""SELECT Date, Time, Sci_Name, Com_Name, Confidence, {filename}
              FROM detections WHERE Date >= ? AND Date < ?"""
    if audio:
        sql += ' ORDER BY Confidence DESC, Date, Time'
    for day, clock, sci, common, score, name in db.execute(
            sql, (f'{year}-01-01', f'{year + 1}-01-01')):
        # The Pi database stores local wall time. No second timezone conversion.
        path = None
        if name and common and Path(name).name == name:
            folder = common.replace(' ', '_').replace('/', '_')
            path = Path(day, folder, name)
        yield day, clock, sci, common, score, path


def go_rows(db, year, options):
    zone = ZoneInfo(options['timezone']) if options['timezone'] else None
    bounds = [int(datetime(y, 1, 1, tzinfo=zone).timestamp()) for y in (year, year + 1)]
    common = 'l.common_name' if any(
        col[1].lower() == 'common_name' for col in db.execute('PRAGMA table_info(labels)')) else 'NULL'
    sql = f"""SELECT d.detected_at, l.scientific_name, {common}, d.confidence,
                     d.clip_name, d.source_id
              FROM detections d JOIN labels l ON l.id = d.label_id
              JOIN taxonomic_classes c ON c.id = l.taxonomic_class_id
              LEFT JOIN audio_sources a ON a.id = d.source_id
              WHERE d.detected_at >= ? AND d.detected_at < ? AND c.name = 'Aves'
                AND lower(coalesce(a.source_type,'')) != 'import'
                AND lower(coalesce(d.clip_name,'')) NOT LIKE 'birdnetpi-import/%'
                AND NOT EXISTS (SELECT 1 FROM detection_reviews r WHERE r.detection_id = d.id
                    AND lower(r.verified) IN ('false_positive', 'false positive', 'rejected'))"""
    if options['source_id'] is not None:
        sql += ' AND d.source_id = ?'
        bounds.append(options['source_id'])
    if options['clips_per_species']:
        sql += ' ORDER BY d.confidence DESC, d.detected_at'
    sources = set()
    for stamp, sci, name, score, clip, source in db.execute(sql, bounds):
        sources.add(source)
        if len(sources) > 1:
            raise Stop('multiple')
        local = datetime.fromtimestamp(stamp, zone)
        path = Path(clip) if options['clips_per_species'] and clip else None
        yield local.date().isoformat(), local.strftime('%H:%M:%S'), sci, name or sci, score, path


def read_clip(root, path, remaining):
    """Confine untrusted database names to regular files below the recording root."""
    if (path.is_absolute() or '..' in path.parts or len(path.parts) > 8 or
            any(p.startswith('.') or '\\' in p for p in path.parts) or
            path.suffix.lower()[1:] not in AUDIO):
        return None
    flags = os.O_RDONLY | os.O_NOFOLLOW
    parent = os.open(root, flags | os.O_DIRECTORY)
    try:
        for part in path.parts[:-1]:
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=parent)
            os.close(parent)
            parent = child
        with os.fdopen(os.open(path.name, flags | os.O_NONBLOCK, dir_fd=parent), 'rb') as file:
            info = os.fstat(file.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= min(MAX_CLIP, remaining):
                return None
            raw = file.read(info.st_size)
            return raw if len(raw) == info.st_size else None
    finally:
        os.close(parent)


def matches(target, sci, common):
    """Match full labels, including scientific names when the common name is absent."""
    return not target or target.casefold() in (sci.strip().casefold(), common.strip().casefold())


def spread_dates(items, date_of):
    """Offer one high-confidence recording per day before second choices."""
    seen = Counter()

    def position(item):
        day = date_of(item)
        seen[day] += 1
        return seen[day]

    # Python's stable sort preserves confidence order within each pass.
    return sorted(items, key=position)


def collect(options):
    source, database, root = station(options)
    year = options['year']
    limit = options['clips_per_species']
    target = options.get('clip_species')
    send('source', source)
    candidates = []
    count = skipped = 0
    with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=3)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        rows = pi_rows(db, year, limit) if source == 'pi' else go_rows(db, year, options)
        for day, clock, sci, common, score, path in rows:
            if not sci or ' ' not in sci.strip() or not common:
                skipped += 1
                continue
            count += 1
            if count > MAX_ROWS:
                raise Stop('large')
            send('row', day, clock, sci.strip(), common.strip(), float(score))
            if limit and path and matches(target, sci, common):
                candidates.append((count, target or sci.strip(), path, day, int(clock.split(':')[0])))
    if not count:
        raise Stop('empty')

    # Close SQLite before opening any audio. Use the next take if one has expired.
    seen = set()
    kept = Counter()
    budget = MAX_AUDIO
    if target:
        candidates = spread_dates(candidates, lambda item: item[3])
    # Prefer approximate local hours without discarding daytime samples or sending a calendar.
    if options.get('prefer') == 'night':
        candidates.sort(key=lambda item: 6 <= item[4] < 20)
    elif options.get('prefer') == 'dawn':
        candidates.sort(key=lambda item: not 3 <= item[4] < 10)
    for index, sci, path, _, _hour in candidates:
        if kept[sci] >= limit or path in seen or budget <= 0:
            continue
        seen.add(path)
        try:
            raw = read_clip(root, path, budget)
        except (OSError, ValueError):
            continue
        if raw:
            send('clip', index, path.suffix.lower()[1:], base64.b64encode(raw).decode('ascii'))
            budget -= len(raw)
            kept[sci] += 1
    send('done', count, skipped)


def run(options):
    try:
        collect(options)
    except Stop as exc:
        send('error', str(exc))
    except ZoneInfoNotFoundError:
        send('error', 'zone')
    except (OSError, sqlite3.Error):
        send('error', 'database')
    except (AttributeError, TypeError, ValueError, OverflowError):
        send('error', 'rows')

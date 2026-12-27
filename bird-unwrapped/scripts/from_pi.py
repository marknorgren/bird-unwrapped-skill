"""Make a private offline recap from one trusted Raspberry Pi over SSH."""
import argparse
import base64
import csv
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from threading import Thread, Timer

sys.dont_write_bytecode = True
import fieldbook
from fieldbook import require
import pi_reader
import recordings

HEADINGS = ('Date', 'Time', 'Sci_Name', 'Com_Name', 'Confidence', 'File_Name')
BAD_REPLY = 'Incomplete or unexpected station response. No recap was saved.'
ACCESS = ('Check the existing SSH login, known host key and Python 3.11+ on the Pi. '
          'Use a local CSV if the station is unreachable.')
ERRORS = {
    'missing': 'No readable station database at the expected path. Check --source and --database.',
    'database': 'Check read access and SQLite layout. See references/raspberry-pi.md or use a CSV.',
    'empty': 'No eligible bird detections for that year and source. Check coverage or choose --source.',
    'multiple': 'Multiple BirdNET-Go audio sources. Select one with --source-id.',
    'zone': 'Check the IANA timezone and the timezone data on the Pi.',
    'large': 'More than one million detections. Use a smaller local CSV export.',
    'rows': 'Check dates, times, species labels and confidence in the source.',
}


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host', help='Trusted OpenSSH alias or user@host')
    parser.add_argument('year', type=int, help='Calendar year on the Pi')
    parser.add_argument('output', type=Path, help='New private local folder')
    parser.add_argument('--source', choices=('auto', 'pi', 'go'), default='auto',
                        help='Use BirdNET-Pi when present, otherwise BirdNET-Go')
    parser.add_argument('--theme', choices=fieldbook.THEMES, default='field',
                        help='Dawn or night prioritizes relevant clips. All detections still count.')
    parser.add_argument('--sunrises', type=Path, help='Private local Date,Sunrise CSV for --theme dawn')
    parser.add_argument('--clips-per-species', type=int, default=0, metavar='N',
                        help='0–5 per label, or 1–500 with --clip-species (default 0)')
    parser.add_argument('--clip-species', help='Copy audio for one exact common or scientific name only')
    parser.add_argument('--timezone', help='BirdNET-Go only. IANA zone, defaults to Pi local time')
    parser.add_argument('--source-id', type=int, help='One numeric BirdNET-Go audio source ID')
    parser.add_argument('--database', help='Absolute SQLite path on the Pi, requires --source pi or go')
    parser.add_argument('--clips-dir', help='Absolute path to By_Date or clips on the Pi')
    parser.add_argument('--identity', type=Path, help='Optional local public key file for your SSH agent')
    args = parser.parse_args()
    if not re.fullmatch(r'(?:[a-zA-Z0-9_][\w.-]*@)?[a-zA-Z0-9][\w.-]*', args.host, re.ASCII):
        parser.error('Use an SSH alias or user@host. Keep passwords, ports and URLs out of this command.')
    if not 1900 <= args.year <= 2200:
        parser.error('Use a calendar year between 1900 and 2200.')
    if args.sunrises:
        try:
            fieldbook.sunrise_table(args.sunrises, args.year, args.theme)
        except (OSError, csv.Error):
            parser.error('Check the private local sunrise calendar.')
    if (args.source_id is not None or args.timezone) and args.source != 'go':
        parser.error('Use --source go with --source-id or --timezone.')
    if args.database and args.source == 'auto':
        parser.error('Choose --source pi or --source go with --database.')
    if args.clip_species is not None:
        if not args.clip_species.isprintable() or not 1 <= len(args.clip_species.strip()) <= 100:
            parser.error('Use one common or scientific name for --clip-species.')
        args.clip_species = args.clip_species.strip()
        if not 1 <= args.clips_per_species <= pi_reader.MAX_FOCUSED:
            parser.error('With --clip-species, specify --clips-per-species from 1 to 500.')
    elif not 0 <= args.clips_per_species <= 5:
        parser.error('Use --clips-per-species from 0 to 5, or select one species with --clip-species.')
    if args.clips_dir and not args.clips_per_species:
        parser.error('Use --clips-dir only with --clips-per-species above zero.')
    for path in (args.database, args.clips_dir):
        if path is not None and (not path.startswith('/') or '..' in Path(path).parts or not path.isprintable()):
            parser.error('Supply an absolute path on the Pi.')
    if args.identity and (args.identity.suffix != '.pub' or not args.identity.is_file()):
        parser.error('Select an existing local SSH agent public key (.pub).')
    if args.output.exists() or args.output.is_symlink():
        parser.error('Output already exists. Choose a new private folder. Nothing was overwritten.')
    if args.clips_per_species and not shutil.which('ffmpeg'):
        parser.error('Audio review needs local FFmpeg. Omit --clips-per-species for a silent recap.')
    return args


def keep_clip(stage, index, ext, raw):
    if ext not in ('wav', 'mp3'):
        codec = {'opus': 'ogg', 'm4a': 'mov'}.get(ext, ext)
        name = f'take-{index}.wav'
        try:
            samples = fieldbook.convert(raw, codec, [
                '-map', '0:a:0', '-vn', '-t', '30', '-ac', '1', '-ar', str(recordings.RATE),
                '-f', 's16le', 'pipe:1'])
        except ValueError:
            return ''
        recordings.write_wav(stage / 'takes' / name, samples)
    else:
        name = f'take-{index}.{ext}'
        with (stage / 'takes' / name).open('xb') as f:
            f.write(raw)
    return name


def receive(stream, args, stage):
    """Accept only typed fields and locally numbered media. Require a complete transfer."""
    count = total_bytes = 0
    engine = finished = None
    files = {}
    eligible = set()
    if args.clips_per_species:
        (stage / 'takes').mkdir()
    with tempfile.TemporaryFile(mode='w+', newline='', encoding='utf-8', dir=stage) as rows:
        writer = csv.writer(rows)
        for line in iter(lambda: stream.readline(12 * 1024 * 1024), b''):
            require(finished is None and line.endswith(b'\n'), BAD_REPLY)
            item = json.loads(line)
            require(isinstance(item, list) and item, BAD_REPLY)
            kind = item[0]
            if kind == 'error' and len(item) == 2:
                raise ValueError(ERRORS.get(item[1], BAD_REPLY))
            if engine is None:
                require(kind == 'source' and len(item) == 2 and item[1] in ('pi', 'go')
                        and args.source in ('auto', item[1]), BAD_REPLY)
                engine = item[1]
            elif kind == 'row':
                require(len(item) == 6 and count < pi_reader.MAX_ROWS and not files, BAD_REPLY)
                _, day, clock, sci, name, score = item
                require(all(type(s) is str and len(s) <= 100 for s in (day, clock, sci, name))
                        and day.startswith(f'{args.year}-'), BAD_REPLY)
                fieldbook.number(score, 0, 1)
                writer.writerow(item[1:])
                count += 1
                if args.clip_species and pi_reader.matches(args.clip_species, sci, name):
                    eligible.add(count)
            elif kind == 'clip':
                require(args.clips_per_species and len(item) == 4, BAD_REPLY)
                _, index, ext, data = item
                fieldbook.integer(index, 1, count)
                if args.clip_species:
                    require(index in eligible and len(files) < args.clips_per_species, BAD_REPLY)
                require(index not in files and ext in pi_reader.AUDIO and isinstance(data, str), BAD_REPLY)
                raw = base64.b64decode(data, validate=True)
                total_bytes += len(raw)
                require(0 < len(raw) <= pi_reader.MAX_CLIP and total_bytes <= pi_reader.MAX_AUDIO, BAD_REPLY)
                files[index] = keep_clip(stage, index, ext, raw)
                if args.clip_species and len(files) % 50 == 0:
                    print(f"Received {len(files):,} recordings for local review…", flush=True)
            else:
                require(kind == 'done' and len(item) == 3 and item[1] == count and count, BAD_REPLY)
                fieldbook.integer(item[2])
                finished = item[2]
        require(engine is not None, ACCESS)
        require(finished is not None, BAD_REPLY)
        rows.seek(0)
        with (stage / 'detections.csv').open('x', newline='', encoding='utf-8') as output:
            final = csv.writer(output)
            final.writerow(HEADINGS)
            for index, row in enumerate(csv.reader(rows), 1):
                final.writerow([*row, files.get(index, '')])
    return engine, count, finished


def ssh_reason(code, diagnostic):
    """Give actionable categories without reflecting logins, paths or remote text."""
    message = diagnostic.lower()
    if code == 127 or b'python3: not found' in message or b'no module named' in message:
        return 'Check Python 3.11+ with SQLite on the Pi, or use a local CSV.'
    if code == -9:
        return 'SSH transfer timed out. Request fewer clips or use a local CSV.'
    if b'host key verification failed' in message or b'host identification has changed' in message:
        return 'SSH could not verify the host key. Stop and verify the Pi with its owner.'
    if b'permission denied' in message or b'authentication failed' in message:
        return 'SSH login failed. Check the existing account and agent identity.'
    if b'could not resolve' in message:
        return 'SSH could not resolve the host. Check the alias and network.'
    if any(s in message for s in (b'connection closed', b'connection reset', b'closed by remote host')):
        return 'The SSH connection closed before the import finished. Check access or use a local export.'
    if any(s in message for s in (b'connection refused', b'timed out', b'no route', b'unreachable')):
        return 'SSH could not reach the Pi. Check its network and SSH service or use a local export.'
    return ACCESS


def drain_errors(stream, diagnostic):
    # Keep only a small prefix in memory and drain the pipe even on noisy connections.
    while chunk := stream.read(4096):
        diagnostic.extend(chunk[:8192 - len(diagnostic)])


def collect(args, stage):
    command = ['ssh', '-T', '-a', '-x', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
               '-o', 'UpdateHostKeys=no', '-o', 'ConnectTimeout=15', '-o', 'ClearAllForwardings=yes',
               '-o', 'ControlPath=none', '-o', 'PermitLocalCommand=no']
    if args.identity:
        command += ['-o', 'IdentitiesOnly=yes', '-i', str(args.identity)]
    command += ['--', args.host, 'python3 -I -B -']
    # The remote command is constant. Options go into the trusted script on stdin.
    options = {k: vars(args)[k] for k in ('year', 'source', 'clips_per_species', 'timezone',
                                         'source_id', 'database', 'clips_dir', 'clip_species')}
    # Only a preference crosses SSH. Exact sunrise times stay on this computer.
    options['prefer'] = args.theme
    reader = Path(pi_reader.__file__).read_bytes() + f'\nrun({ascii(options)})\n'.encode()
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc:
        diagnostic = bytearray()
        reader_thread = Thread(target=drain_errors, args=(proc.stderr, diagnostic), daemon=True)
        reader_thread.start()
        timeout = Timer(300, proc.kill)
        timeout.start()
        try:
            with proc.stdin:
                proc.stdin.write(reader)
            result = receive(proc.stdout, args, stage)
            require(proc.wait() == 0, ACCESS)
            return result
        except (BrokenPipeError, ValueError) as exc:
            if str(exc) == ACCESS or isinstance(exc, BrokenPipeError) or proc.poll() in (255, 127, -9):
                try:
                    code = proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    code = proc.poll()
                reader_thread.join(timeout=1)
                raise ValueError(ssh_reason(code, diagnostic)) from None
            raise
        finally:
            timeout.cancel()
            if proc.poll() is None:
                proc.kill()
            reader_thread.join(timeout=1)


def quantity(value, unit):
    return f"{value:,} {unit}{'' if value == 1 else 's'}"


def show_queue(output, sheet, species):
    candidates = sheet['primary']
    if not candidates:
        print('No playable candidates. The silent site still includes every counted species.')
        return
    labels = len({c['bird'] for c in candidates})
    print(f"{quantity(len(candidates), 'candidate')} for {labels} of {species} labels. "
          "No clips approved. Listen with this command.")
    script = Path(sys.argv[0]).with_name('recordings.py')
    print(shlex.join([sys.executable, '-B', str(script), 'choose', str(output / 'candidates.json'),
                      str(output / 'takes'), str(output / 'review.json')]))


def main():
    os.umask(0o077)
    args = parse_args()
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / 'recap'
        stage.mkdir()
        engine, count, skipped = collect(args, stage)
        csv_path = stage / 'detections.csv'
        book = fieldbook.validate(fieldbook.read_csv(csv_path, args.year, args.theme, args.sunrises))
        fieldbook.build(book, stage, stage / 'site')
        if args.clips_per_species:
            sheet = recordings.review(csv_path, stage / 'takes', args.year, stage / 'candidates.json',
                                      theme=args.theme, report=False, focus=args.clip_species,
                                      sunrises=args.sunrises)
        require(not output.exists() and not output.is_symlink(), 'Choose a new output folder.')
        stage.rename(output)
    label = 'BirdNET-Pi' if engine == 'pi' else 'BirdNET-Go'
    print(' · '.join([label, quantity(count, 'detection'), quantity(len(book['birds']), 'species label'),
                      quantity(book['days'], 'day')]))
    if skipped:
        print(f"Skipped {quantity(skipped, 'row')} without complete species labels.")
    if 'dawn' in book:
        print(quantity(book['dawn']['mornings'], 'morning') + ' with a detection around sunrise.')
    print(f'Open {output / "site/index.html"} for the silent recap.')
    if args.clips_per_species:
        if args.clip_species and not any(pi_reader.matches(args.clip_species, b['sci'], b['name'])
                                         for b in book['birds']):
            print('No matching species in this year. Check the full common or scientific name.')
        show_queue(output, sheet, len(book['birds']))
    print('Keep the working folder private.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, TypeError, RecursionError) as exc:
        message = str(exc) if type(exc) is ValueError else BAD_REPLY
        if isinstance(exc, FileNotFoundError):
            message = 'Check that OpenSSH is installed and the destination is writable.'
        sys.exit(f'Pi import stopped. {message}')

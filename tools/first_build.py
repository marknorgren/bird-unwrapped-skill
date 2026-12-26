"""Build a silent recap from four example detections. Requires only Python."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'build/first-site',
                        help='New folder for the example (defaults to build/first-site)')
    args = parser.parse_args()
    renderer = ROOT / 'bird-unwrapped/scripts/fieldbook.py'
    sample = ROOT / 'examples/synthetic.csv'
    if not renderer.is_file() or not sample.is_file():
        parser.exit(1, 'Extract the full project ZIP with bird-unwrapped, examples and tools together.\n')
    if args.output.exists() or args.output.is_symlink():
        parser.exit(1, f'{args.output} already exists. Nothing was overwritten. '
                       'Choose a new folder with --output.\n')
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        parser.exit(1, 'Cannot create the parent folder. Use --output with a writable directory path.\n')

    with tempfile.TemporaryDirectory() as tmp:
        book = Path(tmp) / 'book.json'
        command = [sys.executable, str(renderer)]
        try:
            subprocess.run([*command, 'draft', str(sample), '2026', str(book)], check=True)
            subprocess.run([*command, 'build', str(book), str(args.output)], check=True)
        except subprocess.CalledProcessError as exc:
            # The renderer already printed the specific problem.
            parser.exit(exc.returncode)
    print(f'Open {args.output / "index.html"}')


if __name__ == '__main__':
    main()

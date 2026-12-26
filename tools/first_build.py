"""Build the invented, silent starter example without network access."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'build/first-site')
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.exit(1, 'Choose a new output directory. Nothing was overwritten.\n')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    renderer = ROOT / 'bird-unwrapped/scripts/fieldbook.py'
    with tempfile.TemporaryDirectory() as tmp:
        book = Path(tmp) / 'book.json'
        subprocess.run([sys.executable, str(renderer), 'draft', str(ROOT / 'examples/synthetic.csv'), '2026', str(book)], check=True)
        subprocess.run([sys.executable, str(renderer), 'build', str(book), str(args.output)], check=True)
    print(f'Open {args.output / "index.html"}')


if __name__ == '__main__':
    main()

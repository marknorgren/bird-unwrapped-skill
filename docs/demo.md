# About the demo

The entry page leads to two independently generated fieldbooks. Each uses the
unchanged portable renderer in `bird-unwrapped/scripts/fieldbook.py`. The entry
page plays one excerpt from each set, with a local portrait. Once downloaded,
the demo works offline without external libraries or a running server.

## Reading the numbers

Each detection is one model result. The morning sample has 19 detections on
16 days across three labels. The other sample has 11 loon detections on 10
days. Each edition plays three excerpts. A single bird can trigger several
detections. Read each sample separately.

A species label is a classifier name. A detection day is a day with at least one
record in the supplied export. Days without records do not establish absence.
Scores describe classifier confidence for the featured excerpts. Listen and
compare with other evidence before treating a label as a verified sighting.
Reviewed audio is a small listening selection. It does not represent every
record, species label or part of the year.

## Reproduction

Run `python3 tools/build_demo.py --output build/demo` from the repository root.
Use Python 3.11 or newer and local FFmpeg with MP3 support. No package install
or network access is required. The script audits each included fieldbook,
validates its embedded data and reproduces the exact generated HTML and scrubbed media bytes. Audio is not
re-encoded. It writes a static entry page. To build from native book.json
inputs in dawn and night folders, pass `--input` with that folder. That path
uses the portable renderer to process the supplied media. Output
folders must be new. Source media is never overwritten. The included demo
template expects a portrait and excerpt for the American Goldfinch in the
morning and the Common Loon at night. Use the skill directly for your own
recordings and species.

Adding `--with-skill` builds a ZIP of the ten reviewed files and their MIT
license. It excludes the samples and photographs. The packager checks each
source file against `tests/skill-sha256.json`. Review changes before updating
this manifest.

The test suite checks the trusted skill files against their recorded hashes,
exercises a silent first build, rejects an occupied output and checks local
links and demo fieldbook audits. It does not certify consent, recording quality,
bird identification or browser playback. Review those before a release.

## Privacy and rights

Only the broad regional label Upper Midwest is used. The demonstration inputs
contain aggregate counts, month and time bands, bird names and reviewed sound
descriptions. No raw detector export or recording review sheet is included.
Licensed reference portraits retain their credits and source links in the fieldbooks.

Audio is excluded from the MIT license. Read [media rights](../MEDIA-RIGHTS.md).
For your own output, follow the [privacy guide](../bird-unwrapped/references/privacy.md).

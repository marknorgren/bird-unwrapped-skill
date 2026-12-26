# About the demo

To listen right away, open [the hosted demo](https://here.mrkd.co/s/bird-unwrapped-upper-midwest/)
or extract the full project and open `demo/index.html`. Keep `dawn/` and
`night/` beside it. Offline playback needs only a browser.

## Reading the numbers

| Recap | Sample detections | Days with records | Species labels | Reviewed excerpts |
| --- | ---: | ---: | ---: | ---: |
| The morning chorus | 19 | 16 | 3 | 3 |
| Night on the lake | 11 | 10 | 1 | 3 |

Each detection is one model result. A single bird can trigger several.
The samples come from separate recorders. Read their totals independently.
Days without records do not establish absence. The confidence scores
describe the featured excerpts. They cannot confirm a sighting.

## Reproduction

Use the **full project** for these commands. The skill-only download leaves
out the demo, example CSV and project tools. No network or package install
is needed once Python 3.11+ and FFmpeg with MP3 support are available.

From the folder containing `tools/`, check for FFmpeg and build a fresh copy.

```sh
ffmpeg -version
python3 tools/build_demo.py --output build/demo
```

Open `build/demo/index.html`. The builder checks each recap and reproduces the
HTML from the embedded data. It copies the reviewed media without re-encoding
it. Choose a new output folder for every run.

To include a downloadable skill ZIP, run

```sh
python3 tools/build_demo.py --output build/demo-with-skill --with-skill
```

The ZIP contains the reviewed skill files and their MIT license. The
packager checks each source file against `tests/skill-sha256.json`. Review
changes before updating this manifest.

For a custom demo, pass `--input` a folder containing `dawn/book.json` and
`night/book.json` with each book’s local media. The demo page expects a
credited portrait and a direct excerpt of the American Goldfinch in the
morning and the Common Loon at night. For other species and your own
recordings, follow the [input guide](../bird-unwrapped/references/inputs.md).

The [Pi tests](../tests/test_from_pi.py) run the SSH reader against invented
station data without a network or microphone. The
[offline tests](../tests/test_offline.py) verify the source manifest,
silent example, error handling, local links, archive and demo rebuild.
Review playback, private details, bird identifications and permissions
before releasing a site.

## Privacy and rights

The demo uses only the regional label Upper Midwest. It contains aggregate
counts, months, time bands, bird names and sound descriptions. Raw detector
exports and recording review sheets stay private. Reference portraits retain
their credits and source links in the recaps.

Audio is excluded from the MIT license. See [media rights](../MEDIA-RIGHTS.md)
and the [privacy checklist](../bird-unwrapped/references/privacy.md).

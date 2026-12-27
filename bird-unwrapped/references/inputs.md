# From detections to a listening guide

For a recorder you can reach over SSH, start with the [Raspberry Pi guide](raspberry-pi.md). Its silent recap is already built. If you requested recordings, continue at the listening step with the generated candidates.json.

Run the commands from the extracted skill folder. Substitute your own private working directory, year and filenames. Keep each station in a different directory. Every output path must be new. The renderer works with local files and plain Python. Media processing uses FFmpeg with MP3 support. The optional model pass also uses NumPy and LiteRT already available on your machine.

## One row per detection

Use UTF-8 CSV. Rename columns to these headings before import. Dates and times must already be local to the recorder. Convert confidence percentages to decimals. Remove duplicate imports from other engines first. This format counts every row and does no deduplication.

```csv
Date,Time,Sci_Name,Com_Name,Confidence,File_Name
2026-05-01,06:15:00,Turdus migratorius,American Robin,0.94,take01.wav
2026-05-01,06:40:00,Spinus tristis,American Goldfinch,0.91,take02.mp3
```

These are illustrative rows. Only the first five columns are needed for a silent recap. Other columns are ignored. For audio, use one flat folder of WAV or MP3 files with simple basenames, no links or subdirectories. Empty File_Name values are allowed. Each file must belong to the stated recorder and year. Export short takes first. The queue examines at most 30 seconds per file. Split long files privately with accurate row times before review.

```sh
python3 scripts/fieldbook.py draft detections.csv 2026 book.json
python3 scripts/fieldbook.py build book.json silent-site
```

Open silent-site/index.html. It is an interactive summary without audio. Choose the audio workflow instead when recordings are available.

## Review calls

```sh
python3 scripts/recordings.py review detections.csv takes 2026 candidates.json --theme dawn
python3 scripts/recordings.py choose candidates.json takes review.json
```

Replace dawn with night for a lake or evening edition, or field for other material. A theme changes the presentation. Check the local timestamp during listening to select dawn or nighttime recordings.

The private sheet normally lists up to five decodable direct takes per label, ranked by detector score. To focus on one bird, append `--clip-species "Common Loon"` to the review command. Use a full common or scientific name. This queues up to 500 primary recordings for that label, showing different dates before repeated dates. The optional background search still checks the available recordings. Skip overlapping repetitions of the same call.

Keep the whole detection CSV for the annual totals. A CSV made from surviving audio alone describes that subset. Label it accordingly.

Check missing and skipped rows. Listen to complete takes. In the terminal press P then Enter to play the current cut with local ffplay, T to change its boundaries and K to keep it. Enter alone skips it. Use a comfortable volume. If ffplay is unavailable, use your own player. Listen again after each trim, describe the sound and confirm only the cuts you checked. The new review.json contains your selections. The original sheet remains untouched.

Alternatively, make a copy of candidates.json called review.json. For each keeper, set reviewed to true, choose start and end in seconds and add a short sound description in text. Describe the audible pitch, rhythm, overlaps and silences. Do not include identifiers. A cut must last at least a quarter second. Retain all source fields. Put the best take first for each species.

```sh
python3 scripts/recordings.py assemble detections.csv takes review.json primary
```

### Check gaps

If you already have the V2.4 model, use a trusted local directory containing BirdNET_GLOBAL_6K_V2.4_Model_FP16.tflite and its matching BirdNET_GLOBAL_6K_V2.4_Model_FP16_Labels.txt. No model or training data is included. Use a runtime you have permission to use.

```sh
python3 scripts/recordings.py review detections.csv takes 2026 leads.json --theme dawn --approved primary/book.json --model models
```

The ranker slides a three-second window every second through the available takes and checks the tail. It keeps up to five candidates for each missing label. Scores under logit order the candidates, with no automatic acceptance threshold. Unsupported labels still need a listening pass. Check for confusion with the original call before including a possible overlap.

Keep the direct choices and listen to the ranked background candidates with the same controls.

```sh
python3 scripts/recordings.py choose leads.json takes combined.json --previous review.json
```

Use combined.json in place of review.json in the final assembly below. The player labels every accepted background candidate Unconfirmed. A direct example takes priority.

For hand editing instead, copy only reviewed candidate objects from the background list in leads.json into the background list in review.json. Set reviewed, text and trim points there. Retain the original source label. For manual searches copy a matching primary row into the background list, put its original name in source and change bird to the proposed label. Check other nearby files if the shortlist is sparse. Use one lead at most per missing label. Remove any lead when you have a direct clip. If there are no approved direct takes, omit --approved and keep the site silent when nothing qualifies.

### Arrange the loop

In review.json, sequence optionally lists zero-based indexes of reviewed primary cuts, in desired playback order. Excluded items do not take an index. Without sequence all reviewed primary clips play in sheet order. The first five selected calls are featured. For a large collection, keep a shorter selection in sequence (for example, `[0, 3, 6]`) and leave all other clips in the directory. The mixer fades and levels each excerpt, leaving an even rest between calls including across the seam. Space depends on the number of cuts and duration. Use 10–600 seconds and leave at least one second of free space.

```sh
python3 scripts/recordings.py assemble detections.csv takes review.json selected --seconds 300 --ambience bed.wav
```

Use only a fully reviewed, same-station WAV bed covering the entire duration. Choose quiet sections free of foreground birds. The mixer samples half-second windows across the background, checks a recurring ring around 367 Hz and looks for several persistent harmonics about 60 Hz apart. It uses the local FFmpeg firequalizer filter only when it finds the corresponding pattern. No extra Python package is needed. The background remains aligned with the calls.

With `--theme dawn` in the review, assembly also listens for persistent tones around 431 and 1182 Hz, low rumble and a diffuse wash below about 1.7 kHz. Each adjustment needs evidence in most of the sampled windows. The mixer needs at least six complete half-second windows and leaves a clean bed alone. There is no extra cleanup switch.

Listen to the result on headphones, including the join between the end and the beginning. Check the original call against the mix. If the background still sounds mechanical or natural sounds are lost, choose quieter material. The mixer leaves the original WAV and reviewed calls intact.

Omit --ambience for silent gaps. Omit both options for individual examples without a mix. Listen again after assembly. If the material does not support a natural loop, use fewer calls or a shorter track. Author a short optional description in selected/book.json and an optional note for any featured clip. Keep the prose true to the recording.

## Portraits and final build

Optional reference photos must be reviewed JPEGs in the same directory as book.json. Put objects in photos using bird for the exact common name, image for a simple JPEG basename, id for the numeric iNaturalist photo identifier, credit for the creator’s attribution, and license for cc0 or cc-by. The player links to the photo and CC0 1.0 or CC BY 4.0. Use only matching sources and licenses. Omit the image if the credit or rights cannot be verified. Review the actual image for people, signs and identifying details. Check each crop. Metadata removal is automatic.

```sh
python3 scripts/fieldbook.py build selected/book.json listening-site
```

Open listening-site/index.html with its media folder beside it. Keep both together. Use the [privacy review](privacy.md) before handing the folder or ZIP to anyone.

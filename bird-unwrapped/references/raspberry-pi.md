# Make a recap from a Raspberry Pi

Start on the computer where you want the recap. You need permission to read one
recorder, an existing [SSH connection](https://www.raspberrypi.com/documentation/computers/remote-access.html)
that works without a password prompt, and Python 3.11+ on both machines.
The Pi needs Python's SQLite module. The computer needs OpenSSH and, for
audio only, FFmpeg. Extract the skill and open a terminal in the folder
containing `SKILL.md` and `scripts/`.

## Ask your agent

Replace `gardenpi` with your own SSH alias or `user@host` and change the year.

> Use $bird-unwrapped to make a private 2026 recap from my Pi at gardenpi.
> Read detections only over SSH. Give me the offline site and tell me how many
> days have records.

For a listening session, add a request like this.

> Use BirdNET-Pi. Copy up to two candidate recordings per species from the
> same year. Prepare a morning chorus review queue. Let me hear the clips
> before adding them to the mix.

An agent should use the host the owner supplied, keep each recorder separate
and confirm the source and year. If the owner provides a dashboard link,
ask for a trusted SSH target or a local export. Never infer a login from
a link, try other hosts, request secrets in chat or change access settings.

## Or run one command

```sh
python3 scripts/from_pi.py gardenpi 2026 ~/BirdRecaps/garden-2026
```

Open `~/BirdRecaps/garden-2026/site/index.html`. The searchable site is
silent. The terminal gives the source, detections, species labels and days
with records. Each row represents a detection. The same bird can trigger
many rows. Gaps in coverage can mean downtime.

Every run needs a new output folder. Keep it outside Git and any public
web directory. The original database stays on the Pi. The importer sends
[the reader](../scripts/pi_reader.py) over SSH to run in memory with the Pi's
existing Python. It opens SQLite read-only and makes no installation, service
or configuration changes. It reads saved detections, so it never needs
the microphone or a live audio stream.

### Choose one source

| Option | SQLite store in the SSH account's home | Recording root |
| --- | --- | --- |
| `--source pi` | `BirdNET-Pi/scripts/birds.db` | `BirdSongs/Extracted/By_Date` |
| `--source go` | `birdnet-go-app/data/birdnet.db` | `birdnet-go-app/data/clips` |

The default chooses the [BirdNET-Pi](https://github.com/Nachtzuster/BirdNET-Pi)
store used by [AvianVisitors](https://github.com/Twarner491/AvianVisitors)
when present. Otherwise it tries [BirdNET-Go](https://github.com/tphakala/birdnet-go).
An empty year or unreadable database stops the import. It never combines
engines. Two classifiers listening to one microphone can detect the same call.

- **Pi** uses the local `Date` and `Time` in the `detections` table. It looks
  for clips by date, species folder and `File_Name`.
- **Go** uses the normalized SQLite layout with `detections`, `labels`,
  `taxonomic_classes`, `audio_sources` and `detection_reviews`. It selects
  birds, omits imported Pi rows and rejected detections, and uses the
  scientific name when a common name is missing. Use `--source-id 7` with
  your own numeric source ID if the store has multiple microphones.
- **Time** matters near New Year's Day. Go converts Unix seconds using the
  Pi's local timezone. If its system clock uses UTC, supply the recorder's
  IANA timezone. For example, a December evening in Chicago can already be
  January in UTC.

```sh
python3 scripts/from_pi.py gardenpi 2026 ~/BirdRecaps/go-2026 --source go --timezone America/Chicago
```

For a custom layout, specify `--source pi` or `--source go` and pass
`--database` an absolute path on the Pi. When copying audio, use
`--clips-dir` for a custom recording root. For Docker, use paths visible
to the SSH account on the host. The importer does not enter the container.
If you have a different schema, such as an older Go `notes` database, or
only dashboard access, use the [local CSV workflow](inputs.md).

## Add calls after listening

Ask for recordings only when you have permission to copy them. This example
uses another output folder and asks for at most two takes per species.

```sh
python3 scripts/from_pi.py gardenpi 2026 ~/BirdRecaps/dawn-2026 --source pi --clips-per-species 2 --theme dawn
```

For a single species, choose a larger sample and a different output folder.

```sh
python3 scripts/from_pi.py gardenpi 2026 ~/BirdRecaps/loons-2026 --clip-species "Common Loon" --clips-per-species 24 --theme night
```

Use the exact common or scientific name, such as `Gavia immer`. Case does
not matter. The Pi reads recordings only for that label. All species still
count in the recap. A misspelling leaves the queue empty. The focused
queue favors different dates and higher confidence within each pass.
The night theme prioritizes 8 pm to before 6 am, and dawn prioritizes
3 am to before 10 am, on the station clock. Other hours can fill unused
spots. Check the time shown when listening and skip overlapping audio.
The copy limit and expired files can leave gaps.

For **Who sang first?**, prepare a [private sunrise calendar](inputs.md#who-sang-first)
on your computer. Add `--sunrises ~/BirdRecaps/sunrises.csv` to the
`--theme dawn` import and again at assembly. Supply it for a second
review pass too. The station receives only the theme preference. All
sunrise comparisons happen locally after import.

The silent site is available immediately after import. The `takes/` folder
and `candidates.json` are private. Candidates are ranked by detector
confidence and the chosen time preference. Listen to judge clarity. The reader tries
other files when earlier files have expired. A blank `File_Name` in
`detections.csv` means no take was copied for that row. The detection still
counts.

Without a target, the importer accepts up to five takes per species. With
`--clip-species`, choose 1 to 500 for that one label. Both modes allow
up to 8 MiB per take and 96 MiB of source audio per run. It can read WAV, MP3, FLAC, Ogg, Opus,
AAC and M4A files. Formats other than WAV and MP3 are converted locally.
The review queue examines up to 30 seconds of each candidate. Missing,
linked, oversized or undecodable files can leave gaps. No clip is approved
automatically.

Use the review command printed after import, or run the example below from
the same skill folder. Press **P** to play in
FFplay, **T** to trim, **K** to keep a checked phrase, or **Enter** to skip.
Use a local player if FFplay is unavailable.

```sh
python3 scripts/recordings.py choose ~/BirdRecaps/dawn-2026/candidates.json ~/BirdRecaps/dawn-2026/takes ~/BirdRecaps/dawn-2026/review.json
```

Only continue if you kept at least one example. Check other takes for
missing birds as described in the [listening guide](inputs.md#check-gaps).
Mark background leads **Unconfirmed** and keep them out of the mix. For
a few short reviewed phrases, try a minute with quiet spaces. Increase
`--seconds` for a larger selection, or omit it to offer individual calls.

```sh
python3 scripts/recordings.py assemble ~/BirdRecaps/dawn-2026/detections.csv ~/BirdRecaps/dawn-2026/takes ~/BirdRecaps/dawn-2026/review.json ~/BirdRecaps/dawn-2026/selected --seconds 60
python3 scripts/fieldbook.py build ~/BirdRecaps/dawn-2026/selected/book.json ~/BirdRecaps/dawn-2026/listening-site
```

Open `listening-site/index.html` in the new folder. Listen through the loop
and check captions and playback. The [input guide](inputs.md) also covers
portraits, a quiet background and the `night` theme.

## If the import stops

- **SSH** — Check that this computer already trusts the Pi's host key and
  can sign in without a password prompt. Configure a nonstandard port in
  your SSH alias. To select an existing agent key, use `--identity` with
  the corresponding local public `.pub` file. Keep private keys private.
- **Connection closed** — A known host can still close the connection
  before the reader starts. Check the existing connection with the owner.
  A dashboard can work even if SSH is unavailable. For an offline fallback,
  use the [local input guide](inputs.md) with a trusted export. Keep the
  original counts separate if your CSV only covers retained clips. Never
  reconstruct detection rows by repeating aggregate totals.
- **No detections** — Check the year, timezone, source and actual archive
  coverage. A failed import cannot establish that a station was quiet.
- **Database or permissions** — Check the path and read access for the
  chosen account. Use a local export if the layout differs. The transfer
  stops after five minutes or one million rows. For a large audio request,
  try fewer takes or a silent recap.
- **Existing destination** — Pick another folder. The command preserves
  previous results and discards incomplete transfers.

## Keep the inputs private

The local CSV contains species, exact dates and times, confidence and
generated clip names. A recording can contain speech and identifying
sounds. Keep the entire work folder private. Only the rendered site
folder is a candidate for sharing. Follow the [privacy checklist](privacy.md)
and get permission for the actual clips and intended audience first.

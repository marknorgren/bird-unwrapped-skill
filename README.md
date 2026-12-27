# Bird Wrapped

Think [Spotify Wrapped](https://en.wikipedia.org/wiki/Spotify_Wrapped) for the birds your recorder heard.
Bird Wrapped turns a year of [BirdNET](https://birdnet.cornell.edu/) detections into an offline listening guide.
Follow the portraits as a mix plays, jump to a favorite call or see which
species turned up most often. You choose which recordings to copy and share.

| What you want to do | Where to start | What you need |
| --- | --- | --- |
| Listen now | [Play the Upper Midwest demo](https://here.mrkd.co/s/bird-unwrapped-upper-midwest/) | A browser |
| Listen offline or try the example | [Download the full project ZIP](https://github.com/marknorgren/bird-wrapped-skill/archive/refs/heads/main.zip) | Browser for playback, Python 3.11+ for the example |
| Read a Raspberry Pi | [Connect over SSH](#make-a-recap-from-your-pi) | Either ZIP, SSH access and Python 3.11+ on both computers |
| Use the skill with your own data | [Download the skill only](https://here.mrkd.co/s/bird-unwrapped-upper-midwest/bird-wrapped.zip) | Python 3.11+, plus FFmpeg for media |

The full project includes the skill, demo, example CSV and build tools.
The **skill-only ZIP** contains just the skill and its license.

## Listen first

For offline playback, extract the full project and open `demo/index.html` in
a browser. Keep the folders together. No server, account or installation is
needed to listen.

Choose **Play sample** for a single call or **Open recap** for a sequence.
Start the mix and open **Call guide** to jump to a recording. Try the Song
Sparrow’s quickening trill in *The morning chorus*. Then use your browser’s
Back button to return and compare the Common Loon’s whistle and tremolo in
*Night on the lake*.

The [demo notes](docs/demo.md) explain the six reviewed recordings and two
small samples of 2026 detections. One bird can trigger many detections.

## What runs on our Raspberry Pi

A USB microphone feeds a [Raspberry Pi 4](https://www.raspberrypi.com/products/raspberry-pi-4-model-b/).
[BirdNET](https://birdnet.cornell.edu/) is the sound identification project
behind the detections.

- [BirdNET-Pi](https://github.com/Nachtzuster/BirdNET-Pi) records the audio
  and saves detections and short clips. We use the
  [AvianVisitors](https://github.com/Twarner491/AvianVisitors) fork for
  its local dashboard and recording browser.
- [BirdNET-Go](https://github.com/tphakala/birdnet-go) runs alongside it
  in Docker. It listens to a copy of the same microphone stream and keeps
  its own detection history.

You only need one of those recorders. Bird Wrapped runs on your computer
and reads one history at a time. If both systems heard the same robin,
adding their counts together could count one call twice.

## Make a recap from your Pi

Use a Pi you can already reach over SSH without a password prompt. In the
full project or the skill-only ZIP, open the `bird-wrapped/` folder
containing `SKILL.md`.
Replace `gardenpi` with your SSH alias or `user@host` and change the year.

**With an agent**, point it at [the skill](bird-wrapped/SKILL.md) and try this prompt.

> Use $bird-wrapped to make my 2026 recap from gardenpi over SSH.
> Read detections only. Build a private offline site and show me which
> species turned up most often.

**In a terminal**, run this from that same folder.

```sh
python3 scripts/from_pi.py gardenpi 2026 ~/BirdRecaps/garden-2026
```

Open `~/BirdRecaps/garden-2026/site/index.html`. This first pass is silent.
The command reads saved detections without opening the microphone or
changing any services. It uses Python 3.11+ with SQLite on the Pi.

The importer prefers BirdNET-Pi when both stores exist. Use `--source go`
to choose BirdNET-Go. For audio, use a fresh folder and add
`--clips-per-species 2` to prepare a private listening queue.

Want to hear just one bird? This keeps the whole year's counts and copies
up to 24 Common Loon recordings. The queue offers different dates first.
Listen for full phrases and check local times before keeping night calls.

```sh
python3 scripts/from_pi.py gardenpi 2026 ~/BirdRecaps/loons-2026 --clip-species "Common Loon" --clips-per-species 24 --theme night
```

The [Raspberry Pi guide](bird-wrapped/references/raspberry-pi.md) covers
SSH access, custom paths, timezones, clip review and building a mix.
If all you have is a CSV, follow [the local workflow](#use-your-own-recordings).

## Listen from first light to nightfall

**Who sang first?** The [sunrise chart](bird-wrapped/references/inputs.md#who-sang-first)
lets you switch between the first bird detected, the most mornings and the
most grouped calls. Play a reviewed example beside each result, where
available. Supply a private sunrise calendar or estimate one offline from
a nearby town. The chart needs no location in the exported page.

**Five minutes by the water.** Choose a night queue of Common Loons and
supply a reviewed quiet WAV from the same microphone. The [mixer](bird-wrapped/references/inputs.md#arrange-the-loop)
spaces the calls across the track and checks the background for steady
noise before adding the birds. A dawn mix gathers pace in the middle.
The online sampler stays short and uses only its six reviewed examples.

When the year ends, [compare a fresh export](bird-wrapped/references/year-end.md)
before replacing the edition. Keep the earlier copy until the new counts,
audio and privacy checks pass.

## Build your first recap

Open a terminal in the extracted **project folder** containing `README.md`,
`tools/` and `examples/`. The following example uses Python’s standard library
and four [invented detections](examples/synthetic.csv).

```sh
python3 --version
python3 tools/first_build.py
```

Use Python 3.11 or newer. If your Python command is `python` or `py -3`,
substitute it for `python3` after checking the version.

Open `build/first-site/index.html`. Expect **4 detections, 3 species labels
and 3 days**. This example is silent. Try searching for American Robin.
To run it again without overwriting the first site, choose a new destination.

```sh
python3 tools/first_build.py --output build/another-site
```

## Use your own recordings

Start with a private folder for one recorder and year. Match the CSV column
names in the example. Use local dates and times and confidence values from
0 to 1. Add a `File_Name` column for WAV or MP3 files stored in one folder.

### With an agent

Point your agent to the extracted [skill instructions](bird-wrapped/SKILL.md).
To use it by name, copy the whole `bird-wrapped/` folder into the skills
directory your agent uses. Check that `SKILL.md`, `scripts/` and `references/`
sit together directly inside `bird-wrapped/`.

If you already use an earlier version, save any local edits before switching
to the new folder. Use `$bird-wrapped` in saved prompts and update any scripts
that point to the previous folder. Your recordings and exports can stay where
they are.

Try this with your own filenames and year.

> Use $bird-wrapped to make a 2026 recap from detections.csv and the
> recordings in takes/. Prepare a listening queue for me to review before
> assembling the mix. Keep the files private.

### In a terminal

Run the [input guide](bird-wrapped/references/inputs.md) commands from
**`bird-wrapped/`**, beside `SKILL.md`. Use paths to your private files.
For a silent recap, the first two commands are enough. For audio, continue
with the listening queue.

1. Listen to candidate clips and trim complete phrases. FFplay can play them
   in the terminal. You can also use your own player.
2. Check missing birds in the background of other recordings. Keep possible
   matches marked **Unconfirmed**. Leave a visible gap when no clip qualifies.
3. Choose a morning chorus, lakeside calls or highlights. The mixer can check
   a separate ambience track for recurring noise before adding the calls.
4. Build a new folder and open its `index.html`. Check the loop, captions,
   recording months, time bands and credited portraits.

Audio and photos require local FFmpeg with MP3 support. The optional
background ranking uses NumPy, LiteRT and a local BirdNET model. The skill
never downloads a model automatically.

## Rebuild the demo and test

This step is optional. Return to the full project folder. Check that FFmpeg
is available in this terminal, then run the rebuild and offline tests.

```sh
ffmpeg -version
python3 tools/build_demo.py --output build/demo
python3 -m unittest discover -s tests -v
```

Open `build/demo/index.html`. To include the [skill-only download](docs/demo.md#reproduction),
use `--with-skill` and a new output folder.

## Share with care

One recorder’s least frequent labels may be common in the region. A BirdNET
score estimates confidence. Listen before drawing conclusions.

Follow the [privacy checklist](bird-wrapped/references/privacy.md) before
sharing. Keep raw files, exact places and times, and review sheets private.
Listen for speech and identifying sounds. A scan cannot establish consent.
Building a recap never uploads it.

## License

The [MIT license](LICENSE) covers code and documentation.
**Field recordings and mixes are excluded.** Reference photographs retain
their own licenses and credits. See [media rights](MEDIA-RIGHTS.md).

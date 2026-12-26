# Bird Unwrapped

Turn a year of BirdNET detections into a listening guide you can open offline.
Follow the portraits as a mix plays, jump to a favorite call or see which
species turned up most often. Your recordings stay on your computer.

| What you want to do | Where to start | What you need |
| --- | --- | --- |
| Listen now | [Play the Upper Midwest demo](https://here.mrkd.co/s/bird-unwrapped-upper-midwest/) | A browser |
| Listen offline or try the example | [Download the full project ZIP](https://github.com/marknorgren/bird-unwrapped-skill/archive/refs/heads/main.zip) | Browser for playback, Python 3.11+ for the example |
| Use the skill with your own data | [Download the skill only](https://here.mrkd.co/s/bird-unwrapped-upper-midwest/bird-unwrapped.zip) | Python 3.11+, plus FFmpeg for media |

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

Point your agent to the extracted [skill instructions](bird-unwrapped/SKILL.md).
To use it by name, copy the whole `bird-unwrapped/` folder into the skills
directory your agent uses. Check that `SKILL.md`, `scripts/` and `references/`
sit together directly inside `bird-unwrapped/`.

Try this with your own filenames and year.

> Use $bird-unwrapped to make a 2026 recap from detections.csv and the
> recordings in takes/. Prepare a listening queue for me to review before
> assembling the mix. Keep the files private.

### In a terminal

Run the [input guide](bird-unwrapped/references/inputs.md) commands from
**`bird-unwrapped/`**, beside `SKILL.md`. Use paths to your private files.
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

Follow the [privacy checklist](bird-unwrapped/references/privacy.md) before
sharing. Keep raw files, exact places and times, and review sheets private.
Listen for speech and identifying sounds. A scan cannot establish consent.
Building a recap never uploads it.

## License

The [MIT license](LICENSE) covers code and documentation.
**Field recordings and mixes are excluded.** Reference photographs retain
their own licenses and credits. See [media rights](MEDIA-RIGHTS.md).

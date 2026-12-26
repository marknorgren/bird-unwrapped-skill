# Bird Unwrapped

Turn a year of local BirdNET detections into an interactive listening guide.
Follow the active bird’s portrait as a mix plays, jump to a favorite call,
or explore the busiest months and the less frequent species labels.

**[Listen to the Upper Midwest demo](https://here.mrkd.co/s/bird-unwrapped-upper-midwest/)** ·
[Download the skill only (ZIP)](https://here.mrkd.co/s/bird-unwrapped-upper-midwest/bird-unwrapped.zip) ·
[Read the input guide](bird-unwrapped/references/inputs.md)

## Listen first

Start with the Song Sparrow’s quickening trill in the morning chorus.
In the second recap, compare a Common Loon’s low whistle with its rippling
tremolo. Both players have a call guide, keyboard controls, written sound
descriptions and a loop switch.

The demo pairs six reviewed recordings with two small samples of 2026
detections. The morning sample covers 19 detections on 16 days. The loon
sample covers 11 detections on 10 days. One bird can trigger many detections.
Each sample has its own totals. The [demo notes](docs/demo.md) explain what
the counts and scores mean.

To listen offline, [download the project](https://github.com/marknorgren/bird-unwrapped-skill/archive/refs/heads/main.zip),
extract it and open `demo/index.html` in a browser. Keep the folders together.
Playback starts when you press play. No account or server is required.

## Try it with four sample detections

With Python 3.11 or newer, run this from the extracted project folder.

```sh
python3 tools/first_build.py
```

Open `build/first-site/index.html` to explore the silent recap. The
[example CSV](examples/synthetic.csv) contains four invented detections.
The helper writes only to a new destination. For another run, use
`python3 tools/first_build.py --output build/another-site`.

## Make your own

**With an agent**, extract the skill ZIP and copy the entire
[`bird-unwrapped/`](bird-unwrapped/SKILL.md) folder into your agent’s
local skills directory. A first request might be

> Use $bird-unwrapped to make an offline recap for 2026 from my local
> detections CSV and recordings. Prepare the listening queue for me to
> review, and keep the output private.

**In a terminal**, follow the [input guide](bird-unwrapped/references/inputs.md)
from inside the skill folder. The scripts run independently of any agent.

1. Export one recorder and year in local time. Match the CSV column names
   in the example and add `File_Name` for local WAV or MP3 recordings.
2. Listen to candidate clips, trim complete phrases and check for voices.
   Keep possible background matches marked **Unconfirmed**. Leave a visible
   gap for a bird with no usable local recording.
3. Choose a morning chorus, lakeside calls or a highlights mix. Add credited
   portraits if available. When given a separate ambience track, the mixer
   checks for recurring noise there before adding the calls.
4. Build a new folder, open its `index.html` and listen through the loop.
   Check the changing bird names, portraits, recording months and time bands.

A silent recap needs only Python’s standard library. For recordings and
photographs, use a local FFmpeg build with MP3 support. FFplay can play
candidates in the terminal. The optional background search uses NumPy, LiteRT
and a local BirdNET model. No model is bundled or downloaded automatically.

## Share with care

A BirdNET score estimates confidence. Listen to the recording before drawing
conclusions about a sighting. A label that appears infrequently in one export
can be common in the region.

Keep original CSVs, exact places and times, raw recordings and review sheets
private. Follow the [privacy checklist](bird-unwrapped/references/privacy.md)
on the finished files. Listen for speech and identifying sounds. A scan cannot
establish consent. Building a recap never uploads it.

## Rebuild and test

From the project root, with Python and FFmpeg available, run

```sh
python3 tools/build_demo.py --output build/demo
python3 -m unittest discover -s tests -v
```

This rebuilds the demo from its embedded aggregate data and reviewed media
without re-encoding the audio. Add `--with-skill` to the build command for a
separate code-only ZIP. Tests run locally without a network connection.

## License

The [MIT license](LICENSE) covers the code and documentation.
**Field recordings and mixes are excluded.** Reference photographs retain
their own licenses and credits. See [media rights](MEDIA-RIGHTS.md).

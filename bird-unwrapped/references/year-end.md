# Refresh a year of birds

Run once for each authorized recorder after December 31 has ended in its
local time zone. An earlier run can be a preview. A full calendar window
can still contain days or entire seasons with no detections.

1. Keep the earlier private export, site and approval record. Check its
   recorder, source engine, year, time zone and any source ID. Choose a
   new output folder. Never combine two engines hearing the same mic.
2. From the skill folder, import the same source again with permission.
   The example fetches detections only. For a listening queue, include
   the approved audio limits, theme and optional sunrise calendar on this
   import. See the [Pi guide](raspberry-pi.md). A fresh local CSV also works.

```sh
python3 scripts/from_pi.py gardenpi 2026 ~/BirdRecaps/final-2026 --source pi
python3 scripts/season.py compare 2026 ~/BirdRecaps/preview-2026/detections.csv ~/BirdRecaps/final-2026/detections.csv
```

3. Check the month counts and number of days with detections. The comparison
   counts repeated rows separately and ignores changing clip paths. It
   checks local timestamp, both names and confidence. Missing or changed
   records stop the check even if totals grew. Investigate clock changes,
   database retention and edits before continuing. Do not append the
   earlier export to the new one. A clean comparison cannot prove uptime
   or identify the recorder.
4. Follow the [listening guide](inputs.md) for new choices and background
   searches. Do not transfer old review flags by row number. Listen to
   trimmed phrases, compare cleaned ambience, test the loop and check
   each cue, portrait, grouped time and missing example.
5. Run a [fresh privacy review](privacy.md) on this exact build. Keep
   calendars, comparisons and recordings outside the share folder. Report
   coverage gaps and changes. Separately confirm the audience, destination
   and approved media before replacing a shared page. These commands
   write local files only.

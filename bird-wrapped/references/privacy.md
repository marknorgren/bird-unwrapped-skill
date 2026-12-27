# Before sharing

The site is a new export. The review sheet, raw inputs and working folder are private. Do not share the source directory, a repository history or a whole archive. Work on local copies with names that reveal no location. Keep review decisions outside the site.

1. Check permission for the intended copy. A local review copy must remain private. Separately confirm the recorder owner permits public use of the selected audio before sharing it. Listen to every complete exported track and excerpt, including quiet stretches, both stereo channels and the loop seam. Reject conversation, names, music playback, sensitive landmarks or uncertain sounds. Check each image visually, its species, source, license and attribution. Remove any problematic material at the input and rebuild.
2. Inspect the page, page source, captions, photo credits and all file names. The renderer exports only allowed fields. It drops raw timestamps, recorder identifiers, paths and coordinates. It uses month and one of four local time bands, keeps only playback offsets within each mix, removes JPEG metadata, re-encodes audio without source tags and names media by content. Counts, species combinations, language, legitimate creator names, background sounds and linkable images can still identify people or places. Withhold sensitive records or the entire export if that matters.
3. Run the scan below. It checks the page against its trusted template, validates field types and counts, checks referenced media, rejects extra files and writes a private hash checklist. An optional --exclude file adds one locally sensitive term per line. Do not store the term list in the site. Run a local secret scanner too when available. Never send media or private text to an online scanner.

```sh
python3 scripts/fieldbook.py scan listening-site --review checks.json --guided
```

4. The guided scan asks about each file. Answer y only after reviewing that exact item. Press Enter to leave it unresolved. To work without a terminal, omit --guided and set each checked approval to true in the private checklist. Never approve the entire list blindly. A reviewer must check free text, meaning, consent and rights. A checklist records local review decisions. It grants no permission to distribute. Run the command below to recheck the exact bytes, reject stale or incomplete decisions and create a local archive. Rebuild and repeat review after any change.

```sh
python3 scripts/fieldbook.py pack listening-site checks.json listening-site.zip
```

5. Extract the archive to a new folder. Test the extracted page offline. Check that audio and photographs work and that no automatic third-party requests occur. Source and license links leave the page only when activated. Do not advertise a page as anonymous. A robots directive is not access control. Publishing, messaging and uploading require separate authorization.

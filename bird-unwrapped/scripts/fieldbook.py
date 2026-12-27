"""Build and inspect a local, share-minimized bird listening site. No network."""
import argparse
import array
import base64
import calendar
import csv
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unicodedata
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
BLOCK = re.compile(
    r"[/\\<>@{}]|(?:https?|file|data|ssh|mailto):|\bwww\.|\b(?:\d{1,3}\.){3}\d{1,3}\b"
    r"|\b\d{4}[-/]\d\d[-/]\d\d|\b\d{1,2}:\d\d|\d\.\d{4,}|\d{6,}"
    r"|\b[\w-]+\.(?:local|lan|internal|net|com|org|io|test|dev|cloud|home|arpa)\b"
    r"|\b(?:password|api[-_ ]?key|secret|token|bearer|private key|location|latitude|longitude)\b"
    r"|[a-z0-9_+=-]{32,}", re.I)
ASSET = re.compile(r"media/[a-f0-9]{64}\.(?:mp3|jpg)")
THEMES = ("dawn","night","field")
MARKER = '<script id="book" type="application/json">'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def safe(value):
    require(type(value) is str and 1 <= len(value) <= 240 and value.strip() == value,
            "Text must be nonempty, trimmed and at most 240 characters")
    folded = unicodedata.normalize("NFKC", value)
    require(all(c.isprintable() for c in folded) and not BLOCK.search(folded),
            "Sensitive or unexpected text. Review locally before continuing.")
    return value


def fields(row, required, optional=""):
    require(type(row) is dict and set(required.split()) <= row.keys() <= set((required+" "+optional).split()),
            "Unexpected or missing fields. Check the input schema.")


def integer(x, lo=0, hi=10**9):
    require(type(x) is int and lo <= x <= hi, "Count or index out of range")


def number(x, lo, hi):
    require(type(x) in (int, float) and math.isfinite(x) and lo <= x <= hi, "Invalid numeric value")


def sunrise_table(path, year, theme):
    """Keep the station's local day and clock off the network and out of the book."""
    if path is None:
        return None
    require(theme == "dawn", "Use --theme dawn with --sunrises")
    values = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream)
        require(next(rows, None) == ["Date", "Sunrise"], "Expected Date,Sunrise in the local calendar")
        for line, row in enumerate(rows, 2):
            try:
                day, clock = row
                require(re.fullmatch(r"\d{4}-\d\d-\d\d", day)
                        and re.fullmatch(r"\d\d:\d\d(?::\d\d)?", clock), "Invalid calendar row")
                at = datetime.fromisoformat(day+"T"+clock)
                # The ranking groups records by local calendar day. Never truncate its window.
                seconds = at.hour*3600 + at.minute*60 + at.second
                require(at.year == year and at.date() not in values
                        and 45*60 <= seconds < 86400-90*60, "Check local sunrise")
            except ValueError:
                raise ValueError(f"Check sunrise calendar row {line}. Use one local sunrise per day "
                                 "in the selected year, with the whole window on that day.") from None
            values[at.date()] = at
    require(values, "The sunrise calendar is empty")
    return values


def dawn_offset(at, table):
    if table is None:
        return None
    require(at.date() in table, "Add a local sunrise for every day with detections")
    delta = int((at-table[at.date()]).total_seconds())
    return delta if -45*60 <= delta <= 90*60 else None


def sunrise_counts(mornings):
    """Count tied leaders once each. Anchor each event at its first detection."""
    leaders = {}
    for detections in mornings.values():
        earliest = min(offset for offset, name in detections)
        anchors = {}
        for offset, name in sorted(detections):
            row = leaders.setdefault(name, dict(bird=name, first=0, days=0, events=0))
            if name not in anchors:
                row["days"] += 1
                row["first"] += int(offset == earliest)
            if name not in anchors or offset-anchors[name] >= 60:
                row["events"] += 1
                anchors[name] = offset
    return dict(mornings=len(mornings), rows=list(leaders.values()))


def check_dawn(book):
    require(book["theme"] == "dawn", "Sunrise counts need a dawn edition")
    chart = book["dawn"]
    fields(chart, "mornings rows")
    integer(chart["mornings"], 0, book["days"])
    require(type(chart["rows"]) is list, "Expected sunrise rows")
    birds = {b["name"]: b for b in book["birds"]}
    seen = set()
    for row in chart["rows"]:
        fields(row, "bird first days events", "clip")
        name = row["bird"]
        require(isinstance(name, str) and name in birds and name not in seen, "Check sunrise species")
        seen.add(name)
        integer(row["days"], 1, min(chart["mornings"], birds[name]["days"]))
        integer(row["first"], 0, row["days"])
        integer(row["events"], row["days"], birds[name]["count"])
        if "clip" in row:
            integer(row["clip"], 0, len(book["clips"])-1)
            clip = book["clips"][row["clip"]]
            require("source" not in clip and clip["bird"] == name, "Use a direct example for this bird")
    require(sum(r["first"] for r in chart["rows"]) >= chart["mornings"], "Missing sunrise leaders")


def read_csv(source, year, theme, sunrises=None):
    """One station, local wall clock. One row means one detection."""
    schedule = sunrise_table(sunrises, year, theme)
    mornings = {}
    days, birds = set(), {}
    months, periods = [0]*12, [0]*4
    with source.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"Date","Time","Sci_Name","Com_Name","Confidence"}
        require(reader.fieldnames and required <= set(reader.fieldnames)
                and len(reader.fieldnames) == len(set(reader.fieldnames)), "Check CSV column headings")
        for i, r in enumerate(reader, 2):
            try:
                at = datetime.strptime(r["Date"]+" "+r["Time"], "%Y-%m-%d %H:%M:%S")
                if at.year != year:
                    continue
                name, sci = safe(r["Com_Name"].strip()), safe(r["Sci_Name"].strip())
                score = float(r["Confidence"])
                number(score, 0, 1)
            except (AttributeError, TypeError, ValueError):
                raise ValueError(f"Check CSV row {i}. Use local dates, times, names and confidence from 0 to 1.") from None
            bird = birds.setdefault(sci, dict(name=name, sci=sci, count=0, days=set(), score=0))
            require(bird["name"] == name, "Resolve inconsistent common names before building")
            bird["count"] += 1
            bird["days"].add(at.date())
            bird["score"] = max(bird["score"], math.floor(score*100+1e-9))
            offset = dawn_offset(at, schedule)
            if offset is not None:
                mornings.setdefault(at.date(), []).append((offset, name))
            days.add(at.date())
            months[at.month-1] += 1
            periods[at.hour//6] += 1
    require(days, "No records for this year")
    book = dict(year=year, theme=theme, days=len(days), unit="detections", months=months,
                periods=periods, birds=[dict(b, days=len(b["days"])) for b in birds.values()],
                clips=[], mixes=[], photos=[])
    if schedule is not None:
        book["dawn"] = sunrise_counts(mornings)
    return book


def validate(book, rendered=False):
    fields(book, "year theme days unit months periods birds clips mixes photos","description dawn")
    if "description" in book:
        safe(book["description"])
    integer(book["year"], 1900, 2200)
    integer(book["days"], 1, 365+int(calendar.isleap(book["year"])))
    require(book["theme"] in THEMES and book["unit"] in ("detections","grouped events"), "Unknown edition")
    for key in ("birds","clips","mixes","photos","months","periods"):
        require(type(book[key]) is list, "Expected a list")
    require(len(book["months"]) == 12 and len(book["periods"]) == 4, "Expected twelve months and four time bands")
    for n in book["months"]+book["periods"]:
        integer(n)
    names, taxa = set(), set()
    for b in book["birds"]:
        fields(b,"name sci count days score","seasonal")
        for key in ("name","sci"):
            require(re.fullmatch(r"[^\W\d_](?:[^\W\d_]|[ '.’()-])*",safe(b[key]))
                    and len(b[key]) <= 100, "Use bird names only")
        require(b["sci"] not in taxa and b["name"] not in names, "Duplicate species")
        names.add(b["name"])
        taxa.add(b["sci"])
        integer(b["count"], 1)
        integer(b["days"], 1, min(book["days"], b["count"]))
        integer(b["score"], 0, 100)
        require(type(b.get("seasonal",False)) is bool, "Invalid seasonal flag")
    total = sum(b["count"] for b in book["birds"])
    require(names and sum(book["months"]) >= total >= sum(book["periods"]), "Inconsistent totals")
    require(book["unit"] != "detections" or sum(book["months"]) == total, "Monthly count mismatch")

    def media(value, ext):
        require(type(value) is str, "Expected a media filename")
        if rendered:
            require(ASSET.fullmatch(value) and value.endswith(ext), "Unexpected asset reference")
        else:
            require(re.fullmatch(r"[a-zA-Z0-9_-]+\.(mp3|wav|jpg)",value)
                    and (value.endswith(".jpg") == (ext == ".jpg")), "Use simple local media filenames")

    def moment(row):
        require(row["bird"] in names, "Recording lacks a matching species")
        integer(row["month"], 1, 12)
        integer(row["period"], 0, 3)
        safe(row["text"])

    portraits = set()
    for photo in book["photos"]:
        fields(photo, "bird image id credit license")
        require(photo["bird"] in names-portraits, "Duplicate or unknown portrait")
        portraits.add(photo["bird"])
        safe(photo["credit"])
        integer(photo["id"],1,10**12)
        require(photo["license"] in ("cc-by","cc0"), "Unsupported photo license")
        media(photo["image"], ".jpg")
    direct, leads = set(), set()
    for clip in book["clips"]:
        fields(clip, "bird month period text audio", "source note")
        if "note" in clip:
            safe(clip["note"])
        moment(clip)
        media(clip["audio"], ".mp3")
        if "source" in clip:
            require(clip["source"] in names-{clip["bird"]} and clip["bird"] not in leads, "Invalid background source")
            leads.add(clip["bird"])
        else:
            direct.add(clip["bird"])
    require(not direct & leads, "Remove background leads superseded by direct clips")
    if "dawn" in book:
        check_dawn(book)
    kinds = set()
    for mix in book["mixes"]:
        fields(mix, "kind audio seconds cues features"+(" wave" if rendered else ""))
        if rendered:
            require(type(mix["wave"]) is list and len(mix["wave"]) == 128, "Check wave data")
            for n in mix["wave"]:
                integer(n,1,39)
        require(mix["kind"] in (*THEMES,"highlights") and mix["kind"] not in kinds, "Unknown or repeated mix")
        kinds.add(mix["kind"])
        media(mix["audio"], ".mp3")
        number(mix["seconds"],1,3600)
        require(type(mix["features"]) is list and len(mix["features"]) <= 5, "Choose up to five featured clips")
        for index in mix["features"]:
            integer(index,0,len(book["clips"])-1)
            require("source" not in book["clips"][index], "Unconfirmed feature")
        require(type(mix["cues"]) is list and mix["cues"], "List the calls in playback order")
        last = 0
        for cue in mix["cues"]:
            fields(cue,"bird month period start end text","clip")
            moment(cue)
            number(cue["start"],last,mix["seconds"])
            number(cue["end"],cue["start"]+.001,mix["seconds"])
            require(cue["bird"] in direct, "Every cue needs a reviewed direct example")
            if "clip" in cue:
                integer(cue["clip"], 0, len(book["clips"])-1)
                example = book["clips"][cue["clip"]]
                require("source" not in example and all(example[k] == cue[k]
                        for k in ("bird","month","period","text")), "Cue and reviewed example differ")
            last = cue["start"]
    return book

def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def jpeg(raw):
    """Remove comments and application segments, including EXIF, XMP and ICC."""
    require(raw.startswith(b"\xff\xd8"), "Invalid JPEG")
    parts = [raw[:2]]
    pos = 2
    scans = 0
    while pos < len(raw):
        require(raw[pos] == 255 and pos+1 < len(raw), "Invalid image marker")
        kind = raw[pos+1]
        if kind == 217:
            require(scans and pos+2 == len(raw), "Unexpected JPEG trailer")
            return b"".join(parts)+raw[pos:]
        length = int.from_bytes(raw[pos+2:pos+4],"big")
        end = pos+2+length
        require(length >= 2 and end <= len(raw), "Invalid image segment")
        if kind not in range(224,240) and kind != 254:
            parts.append(raw[pos:end])
        pos = end
        if kind == 218:
            scans += 1
            stop = re.compile(b"\xff[^\x00\xd0-\xd7]").search(raw,pos)
            require(stop, "Incomplete image scan")
            parts.append(raw[pos:stop.start()])
            pos = stop.start()
    raise ValueError("Missing end of JPEG")


def convert(raw, codec, options):
    args = ["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","pipe",
            "-f",codec,"-i","pipe:0","-map_metadata","-1",*options]
    try:
        return subprocess.run(args,input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              check=True,timeout=120).stdout
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
        raise ValueError("Media failed to decode or convert. Review the selected local files.") from None


def clean_audio(raw, ext, master):
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder)/"clean.mp3"
        convert(raw, ext, ["-map","0:a:0","-vn","-ac","2" if master else "1",
                           "-ar","24000","-c:a","libmp3lame","-b:a","160k" if master else "128k",
                           "-id3v2_version","0","-write_id3v1","0",str(target)])
        return target.read_bytes()


def duration(raw, wave=None):
    # Accept only complete MPEG-2 Layer III frames from our 24 kHz CBR export.
    # Reject leading, interleaved and trailing tags, even when a decoder ignores them.
    pos = 0
    while pos < len(raw):
        require(raw[pos:pos+2] == b"\xff\xf3" and pos+4 <= len(raw),
                "Unexpected audio metadata or frame")
        header = raw[pos+2]
        require(header in (0xc4,0xe4), "Unexpected audio frame format")
        pos += 384 if header==0xc4 else 480
    require(pos == len(raw) and pos > 0, "Truncated audio frame")
    pcm = convert(raw,"mp3",["-map","0:a:0","-ac","1","-ar","12000","-f","s16le","pipe:1"])
    require(pcm and any(pcm), "Empty audio")
    if wave is not None:
        samples = array.array("h",pcm)
        if sys.byteorder != "little":
            samples.byteswap()
        size = len(samples)
        bins = []
        for i in range(128):
            segment = samples[i*size//128:(i+1)*size//128]
            bins.append(max(abs(min(segment)),abs(max(segment))))
        wave.extend([max(2,round(37*(x/max(bins))**.56)) for x in bins])
    return len(pcm)/24000


def html(book):
    template = (HERE/"player.html").read_text()
    script = (HERE/"player.js").read_text()
    style = (HERE/"player.css").read_text()
    integrity = base64.b64encode(hashlib.sha256(("\n"+script+"\n").encode()).digest()).decode()
    template = template.replace("{{CODE}}",script).replace("{{STYLE}}",style).replace("{{SCRIPT_HASH}}",integrity)
    title = {"night":"Night on the lake","dawn":"The morning chorus","field":"A year of birds"}[book["theme"]]
    payload = json.dumps(book, ensure_ascii=True, separators=(",",":"),allow_nan=False).replace("<",r"\u003c")
    return template.replace("{{TITLE}}",title).replace("{{THEME}}",book["theme"]).replace("{{YEAR}}",str(book["year"])).replace("{{BOOK}}",payload)


def assets(book):
    for p in book["photos"]:
        yield p, "image", False
    for c in book["clips"]:
        yield c, "audio", False
    for m in book["mixes"]:
        yield m, "audio", True


def build(book, root, out):
    require(not out.exists() and not out.is_symlink(), "Choose a new output directory")
    data = validate(json.loads(json.dumps(book)))
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp)/"site"
        stage.mkdir(mode=0o700)
        cache = {}
        for row, key, master in assets(data):
            source = root/row[key]
            require(source.is_file() and not source.is_symlink(), "Missing or linked local media")
            raw = source.read_bytes()
            identity = (digest(raw), key, master)
            if identity not in cache:
                clean = jpeg(raw) if key == "image" else clean_audio(raw,source.suffix[1:],master)
                filename = "media/"+digest(clean)+(".jpg" if key=="image" else ".mp3")
                (stage/"media").mkdir(exist_ok=True)
                (stage/filename).write_bytes(clean)
                cache[identity] = filename
            row[key] = cache[identity]
            if master:
                row['wave'] = []
                duration((stage/row[key]).read_bytes(),row['wave'])
        (stage/"index.html").write_text(html(validate(data,rendered=True)),encoding="utf-8")
        result = audit(stage)
        stage.rename(out)
        return result


def private_terms(data, excluded):
    """Compare text values, including JSON escapes, against locally chosen terms."""
    terms = [unicodedata.normalize("NFKC", s.strip()).casefold() for s in excluded if s.strip()]
    def check(item):
        if isinstance(item, dict):
            for value in item.values():
                check(value)
        elif isinstance(item, list):
            for value in item:
                check(value)
        elif isinstance(item, str):
            value = unicodedata.normalize("NFKC", item).casefold()
            require(not any(t in value for t in terms), "Locally excluded information in export")
    check(data)


def audit(folder, excluded=()):
    require(folder.is_dir() and not folder.is_symlink(), "Expected a local site directory")
    page = folder/"index.html"
    require(page.is_file() and not page.is_symlink(), "Missing or linked page")
    text = page.read_text(encoding="utf-8")
    require(text.count(MARKER) == 1, "Expected one data block")
    book = validate(json.loads(text.partition(MARKER)[2].partition("</script>")[0]),rendered=True)
    private_terms(book, excluded)
    require(page.read_bytes() == html(book).encode(), "Unexpected markup or script changes")
    expected = {"index.html"}
    times = {}
    for row,key,master in assets(book):
        name = row[key]
        path = folder/name
        if name not in expected:
            require(not path.parent.is_symlink() and path.is_file() and not path.is_symlink(), "Missing or linked media")
            raw = path.read_bytes()
            require(path.stem == digest(raw), "Media content changed")
            if key == "image":
                require(jpeg(raw) == raw,"Unexpected image metadata")
                convert(raw,"mjpeg",["-frames:v","1","-f","null","-"])
            else:
                wave = [] if master else None
                times[name] = duration(raw,wave)
                if master:
                    require(wave == row["wave"],"Wrong wave data")
            expected.add(name)
        if master:
            require(abs(times[name]-row["seconds"]) < .2, "Master duration mismatch")
        elif key=="audio":
            require(.2 <= times[name] <= 30.2, "Expected a short excerpt")
    if len(expected)>1:
        expected.add("media")
    require({f.relative_to(folder).as_posix() for f in folder.rglob("*")} == expected,
            "Unexpected file or directory in share folder")
    return {name: digest((folder/name).read_bytes()) for name in sorted(expected) if name!="media"}


def receipt(files, guided=None):
    decisions = {name:False for name in files}
    if guided:
        text = (guided/"index.html").read_text(encoding="utf-8")
        book = validate(json.loads(text.partition(MARKER)[2].partition("</script>")[0]),rendered=True)
        labels = {"index.html":["Page, source, captions, names and credits"]}
        for row,key,master in assets(book):
            if master:
                title = row["kind"]+" mix including quiet passages and loop seam"
            elif key=="image":
                title = f"{row['bird']} · {row['credit']} · {row['license']}"
            else:
                title = ("Unconfirmed · " if "source" in row else "")+row["bird"]+" · "+row["text"]
            labels.setdefault(row[key],[]).append(title)
        print("Review each item before answering. Approval applies to a local ZIP only.")
        for i,name in enumerate(files,1):
            print(f"\n{i} of {len(files)} · {name}",*labels[name],sep="\n")
            decisions[name] = input("Checked this content for private details and cleared it for this copy? [y/N] ").strip().lower()=="y"
        print(sum(not v for v in decisions.values()),"items still need review.")
    return {"files":files, "approval":decisions}


def reviewed(files,review):
    rows = json.loads(review.read_text())
    require(rows.get("files") == files and set(rows.get("approval",{})) == set(files)
            and all(v is True for v in rows["approval"].values()), "Complete the privacy review for this exact build")


def pack(site, review, out):
    files = audit(site)
    reviewed(files,review)
    require(out.suffix == ".zip" and not out.resolve().is_relative_to(site.resolve()), "Save ZIP outside site")
    with ZipFile(out,"x") as bundle:
        for name,checksum in files.items():
            raw = (site/name).read_bytes()
            require(digest(raw)==checksum,"Site changed during packaging")
            entry = ZipInfo(name)
            entry.external_attr = 0o100644 << 16
            bundle.writestr(entry,raw,compress_type=ZIP_DEFLATED)
    with ZipFile(out) as z:
        require(z.testzip() is None and {n:digest(z.read(n)) for n in z.namelist()}==files,
                "Package verification failed")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    draft = sub.add_parser("draft",help="Aggregate a single local detection CSV")
    draft.add_argument("csv",type=Path)
    draft.add_argument("year",type=int)
    draft.add_argument("output",type=Path)
    draft.add_argument("--theme",choices=THEMES,default="field")
    draft.add_argument("--sunrises",type=Path,help="Private Date,Sunrise CSV for a dawn chart")
    render = sub.add_parser("build",help="Render a new local site")
    render.add_argument("book",type=Path)
    render.add_argument("site",type=Path)
    check = sub.add_parser("scan",help="Check the rendered folder and optionally create a review list")
    check.add_argument("site",type=Path)
    check.add_argument("--review",type=Path)
    check.add_argument("--guided",action="store_true",help="Ask about each file in the private review")
    check.add_argument("--exclude",type=Path,help="Private file with one prohibited term per line")
    package = sub.add_parser("pack",help="Package the exact reviewed bytes only")
    package.add_argument("site",type=Path)
    package.add_argument("review",type=Path)
    package.add_argument("output",type=Path)
    args = parser.parse_args()
    try:
        if args.action=="draft":
            data = validate(read_csv(args.csv,args.year,args.theme,args.sunrises))
            with args.output.open("x",encoding="utf-8") as f:
                json.dump(data,f,indent=2)
            print(len(data["birds"]), "species labels. Add only reviewed local media.")
        elif args.action=="pack":
            pack(args.site,args.review,args.output)
            print("Verified local ZIP. Nothing uploaded.")
        else:
            if args.action=="build":
                files = build(json.loads(args.book.read_text()),args.book.parent,args.site)
            else:
                terms = args.exclude.read_text(encoding="utf-8").splitlines() if args.exclude else []
                files = audit(args.site,terms)
                require(not args.guided or args.review,"Use --guided with --review")
                if args.review:
                    require(not args.review.resolve().is_relative_to(args.site.resolve()),"Keep review outside site")
                    require(not args.review.exists(),"Choose a new checklist path")
                    decisions = receipt(files,args.site if args.guided else None)
                    with args.review.open("x") as f:
                        json.dump(decisions,f,indent=2)
            print(len(files),"files passed structural checks. Review all content, audio and rights separately.")
    except (EOFError,KeyboardInterrupt):
        parser.error("Checklist interrupted. Use a terminal for --guided.")
    except (FileNotFoundError,PermissionError,FileExistsError):
        parser.error("Check local input paths, permissions and existing outputs. Nothing is overwritten.")
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, OSError, csv.Error) as e:
        parser.error(str(e) if type(e) is ValueError else "Invalid data or local environment. Check the guide.")


if __name__ == "__main__":
    main()

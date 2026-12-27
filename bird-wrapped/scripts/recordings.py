"""Prepare a private listening queue. Import only explicitly reviewed excerpts."""
import argparse
import array
from collections import defaultdict
import csv
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import subprocess
import wave

import ambience
from fieldbook import (convert, digest, integer, number, read_csv, require, safe,
                       validate, THEMES, dawn_offset, sunrise_table)
from pi_reader import MAX_FOCUSED, matches, spread_dates

RATE = ambience.RATE


def local(directory, name):
    # File_Name is untrusted. Never follow a link or traverse a directory.
    require(type(name) is str and 1 <= len(name) <= 220 and not name.startswith(".")
            and re.fullmatch(r"[\w .()':-]+\.(?:mp3|wav)", name, re.I), "Use simple WAV or MP3 filenames")
    path = directory/name
    require(not path.is_symlink() and not directory.is_symlink(), "Linked input rejected")
    return path


def decode(path, rate=RATE):
    require(0 < path.stat().st_size <= 64*1024*1024, "Empty or oversized audio")
    raw = path.read_bytes()
    ext = path.suffix.lower()[1:]
    pcm = convert(raw, ext, ["-map","0:a:0","-vn","-t","30","-ac","1","-ar",str(rate),
                             "-f","s16le","pipe:1"])
    require(len(pcm) >= rate//2 and any(pcm), "Missing usable sound")
    return digest(raw),pcm


def entries(source, directory, year):
    missing = 0
    takes = []
    with source.open(newline="", encoding="utf-8-sig") as stream:
        rows = csv.DictReader(stream)
        require(rows.fieldnames and "File_Name" in rows.fieldnames,"Add a File_Name column to locate audio")
        for i,row in enumerate(rows,2):
            stamp = datetime.strptime(row["Date"]+" "+row["Time"], "%Y-%m-%d %H:%M:%S")
            if stamp.year != year:
                continue
            filename = row["File_Name"]
            if not filename or not local(directory,filename).is_file():
                missing += 1
                continue
            takes.append(dict(row=i, at=stamp.isoformat(' '), bird=row["Com_Name"].strip(),
                              file=filename, month=stamp.month, period=stamp.hour//6, score=float(row["Confidence"])))
    return takes,missing


def windows(pcm):
    width = 3*48000*2
    last = max(0,len(pcm)-width)
    for i in sorted(set(range(0,last+1,48000*2))|{last}):
        yield i/(48000*2),pcm[i:i+width].ljust(width,b"\0")


def ranker(folder, birds):
    """An optional local model yields raw ranks for listening, never acceptance."""
    try:
        import numpy as np
        from ai_edge_litert.interpreter import Interpreter
    except ImportError:
        raise ValueError("Optional background ranking needs NumPy and ai-edge-litert. Use manual listening if unavailable.") from None
    prefix = folder/"BirdNET_GLOBAL_6K_V2.4_Model_FP16"
    labels = Path(str(prefix)+"_Labels.txt").read_text().splitlines()
    net = Interpreter(model_path=str(prefix)+".tflite",num_threads=2)
    net.allocate_tensors()
    inp, = net.get_input_details()
    out, = net.get_output_details()
    require(tuple(inp["shape"])==(1,144000) and tuple(out["shape"])==(1,len(labels)),
            "Check model version and matching labels")
    indexes = {b["name"]:labels.index(b["sci"]) for b in birds if b["sci"] in labels}

    def rank(pcm):
        best = {}
        for start,raw in windows(pcm):
            x = np.frombuffer(raw,dtype="<i2").astype("float32")/32768
            net.set_tensor(inp["index"],x[None,:])
            net.invoke()
            scores = net.get_tensor(out["index"])[0]
            for name,index in indexes.items():
                v = float(scores[index])
                if name not in best or v > best[name][0]:
                    best[name] = (v,start)
        return best
    return rank, sorted({b["name"] for b in birds}-indexes.keys())


def write_json(path, value):
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,indent=2,allow_nan=False)


def review(source, directory, year, output, *, theme="field", model=None, approved=None,
           report=True, focus=None, sunrises=None):
    calendar = sunrise_table(sunrises, year, theme)
    book = validate(read_csv(source,year,theme,sunrises))
    if focus is not None:
        require(focus.isprintable() and 1 <= len(focus.strip()) <= 100, "Choose one full species name")
        focus = focus.strip()
    selected = {b['name'] for b in book['birds'] if matches(focus, b['sci'], b['name'])}
    limit = MAX_FOCUSED if focus else 5
    takes,missing = entries(source,directory,year)
    rows = defaultdict(list)
    other = defaultdict(list)
    skipped = []
    lookup,unsupported = None,[]
    if approved:
        approved_book = validate(json.loads(approved.read_text()))
        require(approved_book["year"]==year and approved_book["birds"]==book["birds"],
                "Primary examples must belong to this report")
        filled = {c["bird"] for c in approved_book["clips"] if "source" not in c}
    else:
        filled = set()
    gaps = [b for b in book["birds"] if b["name"] not in filled]
    if model and gaps:
        lookup,unsupported = ranker(model,gaps)
    visited = set()
    queue = sorted(takes, key=lambda r: -r["score"])
    if focus:
        primary = [r for r in queue if r["bird"] in selected]
        others = [r for r in queue if r["bird"] not in selected] if lookup else []
        queue = spread_dates(primary, lambda r: r["at"][:10]) + others
    if calendar is not None:
        queue.sort(key=lambda row: dawn_offset(datetime.fromisoformat(row["at"]), calendar) is None)
    elif theme == "night":
        queue.sort(key=lambda row: 6 <= datetime.fromisoformat(row["at"]).hour < 20)
    for position, candidate in enumerate(queue, 1):
        if focus and len(queue) > 25 and (position == 1 or position % 50 == 0):
            print(f"Checking recording {position:,} of {len(queue):,} locally…", flush=True)
        name = candidate["bird"]
        file = candidate["file"]
        if (name,file) in visited:
            continue
        visited.add((name,file))
        if not lookup and (name not in selected or len(rows[name])>=limit):
            continue
        rate = 48000 if lookup else RATE
        try:
            sha,pcm = decode(local(directory,file),rate)
        except ValueError:
            skipped.append(candidate["row"])
            continue
        duration = len(pcm)/(rate*2)
        item = dict(candidate,sha256=sha,start=0,end=round(duration,4),reviewed=False,text="")
        if name in selected and len(rows[name])<limit:
            rows[name].append(item)
        if lookup:
            for proposed,(score,start) in lookup(pcm).items():
                if proposed==name:
                    continue
                best = other[proposed]
                best.append(dict(item,source=name,bird=proposed,logit=round(score,4),
                                 start=round(start,4),end=round(min(duration,start+3),4)))
                best.sort(key=lambda r:-r["logit"])
                del best[5:]
    sheet = dict(input_sha256=digest(source.read_bytes()), year=year, theme=theme,
                 missing_files=missing, skipped_rows=skipped, unsupported=unsupported,
                 primary=[r for name in sorted(rows) for r in rows[name]],
                 background=[r for name in sorted(other) for r in other[name]])
    if calendar is not None:
        sheet["sunrises_sha256"] = digest(sunrises.read_bytes())
    write_json(output, sheet)
    if report:
        labels = sum(bool(group) for group in rows.values())
        if focus and not selected:
            print("No matching species. Check the full common or scientific name in the CSV.")
        count = len(sheet["primary"])
        print(count, "primary candidate." if count == 1 else "primary candidates.",
              labels, "label with audio." if labels == 1 else "labels with audio.",
              len(other), "labels ranked for background review.",
              missing, "rows without a local file.", len(skipped), "undecodable.",
              len(unsupported), "unsupported labels.")
        if not lookup and gaps:
            print("No automated background ranking. Review other takes by ear and disclose that limit.")
    return sheet


def write_wav(path,pcm):
    with path.open("xb") as f, wave.open(f,"wb") as w:
        w.setparams((1,2,RATE,0,"NONE",""))
        w.writeframes(pcm)


def trimmed(pcm,start,end):
    number(start,0,30)
    number(end,start+.25,min(30,len(pcm)/(RATE*2)+.001))
    samples = array.array("h",pcm[round(start*RATE)*2:round(end*RATE)*2])
    if os.sys.byteorder!="little":
        samples.byteswap()
    peak = max(abs(v) for v in samples)
    require(peak>0,"Silence in selected cut")
    level = min(4,24000/peak)
    for j, v in enumerate(samples):
        samples[j]=round(v*level*min(1,j/480,(len(samples)-1-j)/480))
    if os.sys.byteorder!="little":
        samples.byteswap()
    return samples.tobytes()


def play(pcm):
    """Feed only the reviewed PCM window to the optional local player."""
    try:
        subprocess.run(["ffplay","-nodisp","-autoexit","-loglevel","error","-protocol_whitelist","pipe",
                        "-f","s16le","-ar",str(RATE),"-ch_layout","mono","-i","pipe:0"],
                       input=pcm,check=True,timeout=38)
    except (OSError, subprocess.SubprocessError):
        print("Playback unavailable. Listen in your own local player before keeping a cut.")


def choose(sheet, directory, output, previous=None):
    require(not output.exists() and not output.is_symlink(),"Choose a new output file")
    rows = json.loads(sheet.read_text())
    if previous:
        kept = json.loads(previous.read_text())
        require(all(rows[k]==kept[k] for k in ("input_sha256","theme","year")),
                "Use a sheet from the same input, theme and year")
        require(rows.get("sunrises_sha256") == kept.get("sunrises_sha256"),
                "Use the same sunrise calendar in both reviews")
        rows["primary"] = kept["primary"]
        if "sequence" in kept:
            rows["sequence"] = kept["sequence"]
    filled = {r["bird"] for r in rows["primary"] if previous and r.get("reviewed") is True}
    print("Listen before keeping. Exclude speech, playback and identifying sounds.")
    print("Use a comfortable volume. P plays a leveled cut. Enter skips it.")
    for category in ("primary","background"):
        if previous and category=="primary":
            continue
        for item in rows[category]:
            item["reviewed"] = False
            name = safe(item["bird"])
            if category=="background" and name in filled:
                continue
            sha,pcm = decode(local(directory,item["file"]))
            require(sha==item["sha256"],"Recording changed since review")
            title = name if category=="primary" else f"Unconfirmed {name} in {safe(item['source'])}"
            if item.get("at"):
                title += " · " + datetime.strptime(item["at"], "%Y-%m-%d %H:%M:%S").isoformat(" ")
            print(f"\n{title} · {item['file']} · {len(pcm)/(RATE*2):.3f} seconds")
            start,end = item["start"],item["end"]
            number(start,0,30)
            number(end,start+.25,30)
            while True:
                action = input(f"{start:g}–{end:g}s  [p]lay  [t]rim  [k]eep  [Enter] skip  > ").strip().lower()
                if action in ("","s"):
                    break
                try:
                    if action=="t":
                        a = float(input("Start in seconds > "))
                        b = float(input("End in seconds > "))
                        trimmed(pcm,a,b)
                        start,end = a,b
                    elif action=="p":
                        play(trimmed(pcm,start,end))
                    elif action=="k":
                        trimmed(pcm,start,end)
                        text = safe(input("Describe what you hear, without private details > ").strip())
                        if input("Listened and checked this exact cut? [y/N] ").strip().lower()=="y":
                            item.update(start=start,end=end,text=text,reviewed=True)
                            filled.add(name)
                        break
                except ValueError:
                    print("Check cut limits, silence and description. Use at least 0.25 seconds.")
    for category in ("primary","background"):
        rows[category] = [r for r in rows[category] if r.get("reviewed") is True]
    write_json(output,rows)
    print(len(filled),"labels selected. Recheck the assembled recordings before export.")


def default_plan(rows, theme, calendar, seconds):
    """Select from reviewed direct cuts only. All other clips stay playable individually."""
    if theme == "field":
        return list(range(len(rows)))
    eligible = []
    for i, row in enumerate(rows):
        at = datetime.fromisoformat(row["at"])
        if theme == "night":
            if at.hour >= 20 or at.hour < 6:
                eligible.append((i, (at-timedelta(hours=6)).date()))
        else:
            offset = dawn_offset(at, calendar)
            if offset is not None or (calendar is None and 3 <= at.hour < 10):
                eligible.append((i, offset if offset is not None else at))
    require(eligible, f"No reviewed {theme} cuts. Check local times or choose a sequence by hand.")
    distinct = {}
    for i, position in eligible:
        distinct.setdefault(rows[i]["sha256"], (i, position))
    eligible = list(distinct.values())
    if theme == "night":
        eligible = spread_dates(eligible, lambda pair: pair[1])
    else:
        eligible = spread_dates(eligible, lambda pair: rows[pair[0]]["bird"])
    chosen = []
    used = 0
    for i, position in eligible:
        row = rows[i]
        # Keep breathing room even with unusually long excerpts.
        duration = row["frames"]
        rest = (15 if theme == "night" and seconds >= 60 else 1) * RATE
        if used+duration+rest > seconds*RATE:
            continue
        chosen.append((i, position))
        used += duration + rest
        if len(chosen) == (11 if theme == "night" else 45):
            break
    require(chosen, "Choose a longer loop or a shorter approved cut")
    if theme == "dawn":
        chosen.sort(key=lambda pair: pair[1])
    return [i for i, position in chosen]


def gap_offsets(room, count, theme):
    """Cumulative quiet frames before each call. Split the first rest across the seam."""
    if theme == "field":
        return [round(room*(i+.5)/count) for i in range(count)]
    if theme == "night":
        weights = [1, .54, 1.31, .82, 1.43, .67, 1.2, .55, 1.42, .88, 1.18]
        weights = [weights[i % len(weights)] for i in range(count)]
        minimum = min(15*RATE, room//count)
    else:
        # A few early voices, a denser middle, then a gentle return to quiet.
        weights = [1 + 2*(2*i/count-1)**2 for i in range(count)]
        minimum = 0
    scale = (room-minimum*count)/sum(weights)
    gaps = [minimum+w*scale for w in weights]
    offsets = [gaps[0]/2]
    for gap in gaps[1:]:
        offsets.append(offsets[-1]+gap)
    return [round(n) for n in offsets]


def arrange(book,folder,seconds,plan,bed):
    integer(seconds,10,600)
    require(type(plan) is list and 0<len(plan)<=100,"Choose 1–100 reviewed primary clips")
    for i in plan:
        integer(i,0,len(book["clips"])-1)
        require("source" not in book["clips"][i],"Unconfirmed clip in mix")
    sounds = []
    for i in plan:
        with wave.open(str(folder/book["clips"][i]["audio"])) as f:
            sounds.append(f.readframes(f.getnframes()))
    room = seconds*RATE-sum(len(p)//2 for p in sounds)
    require(room>=RATE, "Choose a longer mix or fewer calls")
    # Treat the ambience first. No filter ever sees the reviewed foreground.
    if bed is None:
        base = array.array("h",[0])*(seconds*RATE)
    else:
        require(bed.is_file() and not bed.is_symlink() and bed.suffix.lower()==".wav","Use a reviewed WAV bed")
        pcm=convert(bed.read_bytes(),"wav",["-map","0:a:0","-t",str(seconds),"-ac","1","-ar",str(RATE),
                                             "-f","s16le","pipe:1"])
        require(len(pcm)==seconds*RATE*2, "The reviewed ambience must cover the whole mix")
        base=array.array("h",ambience.clean(pcm,dawn=book["theme"]=="dawn"))
        if os.sys.byteorder!="little":
            base.byteswap()
        level = min(1,4600/max(1,max(abs(s) for s in base)))
        for i,v in enumerate(base):
            base[i]=round(v*level*min(1,i/4800,(len(base)-1-i)/4800))
    offsets = gap_offsets(room, len(sounds), book["theme"])
    elapsed = 0
    cues = []
    for j, (k,raw) in enumerate(zip(plan,sounds)):
        offset = elapsed+offsets[j]
        segment = array.array("h",raw)
        if os.sys.byteorder!="little":
            segment.byteswap()
        for idx,sample in enumerate(segment):
            base[offset+idx]+=sample
        elapsed+=len(segment)
        clip = book["clips"][k]
        cues.append(dict(start=offset/RATE,end=(offset+len(segment))/RATE,
                         clip=k, **{key:clip[key] for key in ("bird","month","period","text")}))
    if os.sys.byteorder!="little":
        base.byteswap()
    write_wav(folder/"track.wav",base.tobytes())
    book["mixes"].append(dict(kind=book["theme"],audio="track.wav",seconds=seconds,
                              cues=cues,features=plan[:5]))


def assemble(source,directory,sheet,folder,seconds=None,bed=None,sunrises=None):
    rows = json.loads(sheet.read_text())
    require(rows["input_sha256"] == digest(source.read_bytes()),"CSV changed since review")
    require(rows.get("sunrises_sha256") == (digest(sunrises.read_bytes()) if sunrises else None),
            "Supply the same sunrise calendar used for review")
    calendar = sunrise_table(sunrises, rows["year"], rows["theme"])
    book = read_csv(source,rows["year"],rows["theme"],sunrises)
    if bed is not None and seconds is None:
        require(book["theme"] in ("night", "dawn"), "Use --seconds with field ambience")
        seconds = 300
    if seconds is not None:
        integer(seconds,10,600)
    leaders = {r["bird"]:r for r in book.get("dawn", {}).get("rows", [])}
    primary = []
    takes,_ = entries(source,directory,rows["year"])
    by_row = {r["row"]:r for r in takes}
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    for category in ("primary","background"):
        for item in rows[category]:
            if item.get("reviewed") is not True:
                continue
            original = by_row[item["row"]]
            name = original["bird"]
            require(item["file"]==original["file"] and item.get("source",item["bird"])==name
                    and ("source" in item)==(category=="background"), "Check source and label")
            sha,pcm = decode(local(directory,original["file"]))
            require(sha==item["sha256"],"Recording changed since review")
            output = f"call-{len(book['clips'])}.wav"
            cut = trimmed(pcm,item["start"],item["end"])
            write_wav(folder/output,cut)
            row = dict(bird=item["bird"],audio=output,month=original["month"],
                       period=original["period"],text=safe(item["text"]))
            if category=="background":
                row["source"]=name
            else:
                primary.append(dict(original, sha256=digest(pcm), frames=len(cut)//2))
                if dawn_offset(datetime.fromisoformat(original["at"]), calendar) is not None:
                    leaders[name].setdefault("clip", len(book["clips"]))
            book["clips"].append(row)
    require(book["clips"],"No reviewed clips. Use draft for a silent edition.")
    if seconds is not None:
        plan = (rows["sequence"] if "sequence" in rows
                else default_plan(primary, book["theme"], calendar, seconds))
        arrange(book,folder,seconds,plan,bed)
    write_json(folder/"book.json",validate(book))
    print(len(book["clips"]),"reviewed excerpts. Listen to the result before building.")


def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="command",required=True)
    select=sub.add_parser("choose",help="Listen, trim and select candidates interactively")
    select.add_argument("sheet",type=Path)
    select.add_argument("recordings",type=Path)
    select.add_argument("output",type=Path)
    select.add_argument("--previous",type=Path,help="Keep earlier primary choices and review background leads only")
    for verb in ["review","assemble"]:
        p=sub.add_parser(verb)
        p.add_argument("csv",type=Path)
        p.add_argument("recordings",type=Path)
        p.add_argument("--sunrises",type=Path,help="Same private Date,Sunrise CSV for review and assembly")
        if verb=="review":
            p.add_argument("year",type=int)
            p.add_argument("sheet",type=Path)
            p.add_argument("--theme",choices=THEMES,default="field")
            p.add_argument("--clip-species", help="Queue up to 500 primary clips for one exact common or scientific name")
            p.add_argument("--model",type=Path)
            p.add_argument("--approved",type=Path)
        else:
            p.add_argument("sheet",type=Path)
            p.add_argument("folder",type=Path)
            p.add_argument("--seconds",type=int)
            p.add_argument("--ambience",type=Path,help="Reviewed quiet WAV. Dawn and night default to 300 seconds.")
    args=ap.parse_args()
    try:
        if args.command=="choose":
            choose(args.sheet,args.recordings,args.output,args.previous)
        elif args.command=="review":
            review(args.csv,args.recordings,args.year,args.sheet,theme=args.theme,
                   model=args.model,approved=args.approved,focus=args.clip_species,sunrises=args.sunrises)
        else:
            assemble(args.csv,args.recordings,args.sheet,args.folder,args.seconds,args.ambience,args.sunrises)
    except (EOFError,KeyboardInterrupt):
        ap.error("Review interrupted. Use a terminal for choose.")
    except (ValueError,KeyError,OSError,TypeError,IndexError,csv.Error,wave.Error,OverflowError) as e:
        ap.error(str(e) if type(e) is ValueError else "Check local files, review sheet and dependencies.")


if __name__=="__main__":
    main()

"""Estimate local sunrises or compare two authorized exports. No network."""
import argparse
import calendar
from collections import Counter
import csv
from datetime import date, datetime, timedelta, timezone
from math import acos, cos, degrees, pi, radians, sin
import os
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fieldbook import read_csv, require, validate


def sunrise(day, latitude, longitude, zone):
    """NOAA fractional-year approximation at 06:00, converted using the local clock.

    https://gml.noaa.gov/grad/solcalc/solareqns.PDF
    Return a naive local wall time, just like the detection CSV.
    """
    require(-90 < latitude < 90 and -180 <= longitude <= 180, "Check the approximate coordinates")
    days = 365 + calendar.isleap(day.year)
    g = 2*pi*(day.timetuple().tm_yday-1.25)/days
    eq = 229.18*(.000075+.001868*cos(g)-.032077*sin(g)-.014615*cos(2*g)-.040849*sin(2*g))
    dec = (.006918-.399912*cos(g)+.070257*sin(g)-.006758*cos(2*g)
           +.000907*sin(2*g)-.002697*cos(3*g)+.00148*sin(3*g))
    lat = radians(latitude)
    angle = (cos(radians(90.833))-sin(lat)*sin(dec))/(cos(lat)*cos(dec))
    require(abs(angle) <= 1, "No daily sunrise for this year. Use the edition without a sunrise chart.")
    minutes = 720-4*(longitude+degrees(acos(angle)))-eq
    utc = datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(seconds=round(60*minutes))
    # Some civil zones use the date on the other side of the international date line.
    utc += day-utc.astimezone(zone).date()
    local = utc.astimezone(zone).replace(tzinfo=None)
    require(local.date() == day and (local-timedelta(minutes=45)).date() == day
            and (local+timedelta(minutes=90)).date() == day,
            "A sunrise window crosses midnight. Use the edition without a sunrise chart.")
    return local


def calendar_csv(year, path, latitude, longitude, zone):
    rows = []
    for i in range(365 + calendar.isleap(year)):
        day = date(year, 1, 1) + timedelta(days=i)
        rows.append((day, sunrise(day, latitude, longitude, zone).time()))
    with path.open("x", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("Date", "Sunrise"))
        writer.writerows(rows)


def inventory(source, year):
    # Apply the same input checks as a build. Paths can change between imports.
    book = validate(read_csv(source, year, "field"))
    keys = Counter()
    with source.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            at = datetime.strptime(row["Date"]+" "+row["Time"], "%Y-%m-%d %H:%M:%S")
            if at.year == year:
                keys[(at, row["Sci_Name"].strip(), row["Com_Name"].strip(), float(row["Confidence"]))] += 1
    return book, keys


def compare(year, earlier, fresh):
    _, old = inventory(earlier, year)
    book, new = inventory(fresh, year)
    lost = (old-new).total()
    print(f"{old.total():,} earlier, {new.total():,} current, {(new-old).total():,} added.")
    print(f"{book['days']} days with detections. Coverage cannot establish recorder uptime.")
    for i, count in enumerate(book["months"], 1):
        print(f"{calendar.month_name[i]:>9}  {count:,}" if count
              else f"{calendar.month_name[i]:>9}  No detections in this export")
    require(not lost, f"{lost:,} earlier row(s) missing or changed. Check source, timezone and retention before sharing.")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    solar = commands.add_parser("sunrises", help="Create a private local sunrise calendar")
    solar.add_argument("year", type=int)
    solar.add_argument("output", type=Path)
    diff = commands.add_parser("compare", help="Check a fresh export against an earlier one")
    diff.add_argument("year", type=int)
    diff.add_argument("earlier", type=Path)
    diff.add_argument("fresh", type=Path)
    args = parser.parse_args()
    if not 1900 <= args.year <= 2200:
        parser.error("Choose a year between 1900 and 2200.")
    try:
        if args.command == "compare":
            compare(args.year, args.earlier, args.fresh)
            return
        if args.output.exists() or args.output.is_symlink():
            parser.error("Choose a new private calendar file.")
        print("Use a nearby town. Keep this terminal and the resulting calendar private.")
        try:
            latitude = float(input("Approximate latitude in degrees (north positive) > "))
            longitude = float(input("Approximate longitude in degrees (west negative) > "))
            zone = ZoneInfo(input("Station time zone, such as America/Chicago > ").strip())
        except (ValueError, ZoneInfoNotFoundError, EOFError):
            parser.error("Check the coordinates and installed IANA time zone data. You can also supply a local CSV.")
        calendar_csv(args.year, args.output, latitude, longitude, zone)
        print("Private estimates saved. Check the season and local clock against a known sunrise.")
    except (csv.Error, UnicodeError, OSError):
        parser.error("Check local input files and choose an unused output in an existing directory.")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

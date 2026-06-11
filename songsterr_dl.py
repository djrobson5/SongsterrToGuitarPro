#!/usr/bin/env python3
"""songsterr_dl - download a Songsterr tab as a Guitar Pro (.gp5) file.

Usage:
    python songsterr_dl.py <url-or-id> [<url-or-id> ...] [options]

Examples:
    python songsterr_dl.py https://www.songsterr.com/a/wsa/brian-fallon-a-wonderful-life-tab-s2580013
    python songsterr_dl.py 2580013 -o tabs/
    python songsterr_dl.py 2580013 --json        # also save the raw Songsterr JSON

Options:
    -o, --output PATH   Output file or directory (default: current directory).
                        If multiple songs are given, PATH is treated as a directory.
    --json              Also write the raw per-track Songsterr JSON next to the tab.
    -q, --quiet         Less chatter.
    -h, --help          Show this help.
"""
import argparse
import json
import os
import re
import sys

import guitarpro as gp

import songsterr as S
import convert

ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_name(text: str) -> str:
    name = ILLEGAL.sub("_", text).strip().rstrip(".")
    return name or "untitled"


def out_path(output, artist, title, multi):
    fname = safe_name(f"{artist} - {title}".strip(" -")) + ".gp5"
    if output is None:
        return fname
    # A directory either because it exists as one, ends in a separator, or we
    # have multiple songs to place.
    if multi or output.endswith(("/", "\\")) or os.path.isdir(output):
        os.makedirs(output, exist_ok=True)
        return os.path.join(output, fname)
    parent = os.path.dirname(output)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return output  # explicit filename


def download_one(target, output=None, multi=False, dump_json=False, log=print):
    """Fetch, convert, and save one song. ``log`` is a callback for progress
    lines (defaults to print) so callers like the GUI can capture output."""
    log(f"-> fetching {target}")
    meta, parts = S.fetch_song(target)
    artist, title = meta.get("artist", ""), meta.get("title", "")
    n_ok = sum(1 for p in parts if p)
    log(f"   {artist} - {title}  (rev {meta['revisionId']}, {n_ok}/{len(parts)} tracks)")

    song = convert.build_song(meta, parts)
    path = out_path(output, artist, title, multi)
    gp.write(song, path)
    log(f"   saved {path}  ({os.path.getsize(path):,} bytes)")

    if dump_json:
        jpath = os.path.splitext(path)[0] + ".songsterr.json"
        with open(jpath, "w", encoding="utf-8") as fh:
            json.dump({"meta": meta, "parts": parts}, fh, ensure_ascii=False, indent=1)
        log(f"   saved {jpath}")
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("targets", nargs="*")
    ap.add_argument("-o", "--output")
    ap.add_argument("--json", action="store_true", dest="dump_json")
    ap.add_argument("-q", "--quiet", action="store_true")
    ap.add_argument("-h", "--help", action="store_true")
    args = ap.parse_args(argv)

    if args.help or not args.targets:
        print(__doc__)
        return 0 if args.help else 2

    log = (lambda *a: None) if args.quiet else print
    multi = len(args.targets) > 1
    failures = 0
    for target in args.targets:
        try:
            download_one(target, args.output, multi, args.dump_json, log=log)
        except Exception as e:
            failures += 1
            print(f"   ! failed for {target}: {type(e).__name__}: {e}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

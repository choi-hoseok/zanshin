#!/usr/bin/env python3
"""Count what a source found. Reads JSON lines on standard input and writes nothing.

  SOURCE | count.py                 one row per key, most frequent first
  SOURCE | count.py --show KEY      up to 20 random observations of a key, the same ones each time
  SOURCE | count.py --drop ID       count again without an observation that was not real

--show and --drop can repeat.

A source is any command that prints these lines. A field that it leaves out is shown as unknown.

  {"type": "coverage", "source", "where", "from", "to", "looked_at", "unit", "skipped": {reason: number}}
  {"type": "observation", "source", "id", "key", "at", "session", "text", "link", "silent"}

`coverage` says what the source read, so that "0 found" and "never looked" stay different.
`id` names the event, `key` names the problem, and `silent` means nothing reported the failure.
"""
import argparse
import collections
import json
import random
import sys

REQUIRED = {"coverage": ("source",), "observation": ("source", "id", "key")}
ROWS = 30
SAMPLES = 20


def read(lines):
    coverage, observations = [], {}
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            missing = [name for name in REQUIRED[item["type"]] if not item.get(name)]
        except (ValueError, KeyError, TypeError):
            sys.exit(f"line {number}: expected a coverage or observation object")
        if missing:
            sys.exit(f"line {number}: {item['type']} needs {', '.join(missing)}")
        if item["type"] == "coverage":
            coverage.append(item)
        else:
            observations.setdefault((item["source"], item["id"], item["key"]), item)
    return coverage, list(observations.values())


def known(item, name):
    value = item.get(name)
    return "unknown" if value is None or value == "" else value


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--show", metavar="KEY", action="append", default=[])
    parser.add_argument("--drop", metavar="ID", action="append", default=[])
    args = parser.parse_args()

    coverage, observations = read(sys.stdin)
    if not coverage:
        sys.exit("Not looked at: no source said what it read, so a count would mean nothing.")
    unknown_ids = set(args.drop) - {o["id"] for o in observations}
    if unknown_ids:
        sys.exit(f"--drop: no observation has the id {', '.join(sorted(unknown_ids))}")
    kept = [o for o in observations if o["id"] not in args.drop]

    for key in args.show:
        found = [o for o in kept if o["key"] == key]
        sample = random.Random(0).sample(found, min(SAMPLES, len(found)))
        print(f"{len(sample)} of {len(found)}: {key}\n")
        for o in sample:
            print(f"{o['id']}  {known(o, 'at')}  {known(o, 'link')}\n  {known(o, 'text')}\n")
    if args.show:
        return

    for c in coverage:
        print(f"{c['source']}: looked at {known(c, 'looked_at')} {c.get('unit') or 'items'} in {known(c, 'where')}, {known(c, 'from')} to {known(c, 'to')}")
        for reason, number in (c.get("skipped") or {}).items():
            print(f"  skipped {number}: {reason}")
    if args.drop:
        print(f"  dropped {len(observations) - len(kept)}: not real")

    total = {c["source"]: known(c, "looked_at") for c in coverage}
    groups = collections.defaultdict(list)
    for o in kept:
        groups[o["source"], o["key"]].append(o)
    ranked = sorted(groups.items(), key=lambda g: (-len(g[1]), g[0]))
    print(f"\n{len(kept)} found, {len(ranked)} different\n")
    if ranked:
        print(f"{'count':>6} {'of':>8} {'sessions':>8} {'silent':>6}  key")
    for (source, key), found in ranked[:ROWS]:
        sessions = {o["session"] for o in found if o.get("session")}
        silent = sum(o.get("silent") is True for o in found)
        print(f"{len(found):>6} {total.get(source, 'unknown'):>8} {len(sessions) or 'unknown':>8} {silent:>6}  {key}")
    if len(ranked) > ROWS:
        print(f"{len(ranked) - ROWS} more keys, each found {len(ranked[ROWS][1])} times or fewer")


if __name__ == "__main__":
    main()

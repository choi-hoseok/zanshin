#!/usr/bin/env python3
"""Count what agents redo across Claude Code sessions. Reads transcripts and writes nothing.

  look.py projects                          list projects that have recent sessions
  look.py scan  --project NAME              rank repeated one-off scripts and repeated errors
  look.py match REGEX --project NAME        count one pattern per day and print samples

--project matches part of a project folder name and can repeat. --all-projects reads every project.
"""
import argparse
import collections
import json
import os
import re
import sys
import time
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path
from typing import NamedTuple


class Call(NamedTuple):
    id: str
    session: str
    day: str
    command: str
    files: frozenset
    flagged: bool
    error: str

    @property
    def failed(self):
        return self.flagged or bool(self.error)


SCRIPT = re.compile(r"\b(?:python3?|node|bun|deno|ruby|perl)\b[^\n|;&]*?(?:<<|\s-c\s|\s-e\s)")
FILE = re.compile(r"[\w-]+\.(?:jsonl?|md|html|srt|ya?ml|toml|csv|tsv|xml|sql|log|txt|py|sh|[jt]sx?|java|kts?|go|rs|rb)\b")
EXCEPTION = re.compile(r"^(?:[\w.]+\.)?([A-Z]\w*(?:Error|Exception)\b(?:: .*)?)$", re.M)
SHELL_ERROR = re.compile(r"(?:command not found|no matches found|parse error|bad substitution|(?:unrecognized|illegal|invalid) option)\b.*")
RESULT_ID = re.compile(rb'"tool_use_id":\s*"([^"]+)"')
SECRET = re.compile(
    r"\b(?:gh[pousr]_\w{16,}|github_pat_\w{16,}|sk-[\w-]{16,}|xox[abp]-[\w-]{10,}|AKIA[A-Z0-9]{12,}|eyJ[\w-]{10,}\.[\w.-]+)"
    r"|(?i:(?<=bearer )[\w.~+/-]{8,}=*)"
    r"|(?i:(?<=://)[^/\s:@]+:[^/\s@]+(?=@))"
)
SECRET_ASSIGNMENT = re.compile(r"(?i)([\w-]*(?:token|secret|passw(?:or)?d|api[_-]?key|credential)[\w-]*[\"']?\s*[=:]\s*[\"']?)([^\s\"'$][^\s\"']{5,})")


def redact(text):
    return SECRET_ASSIGNMENT.sub(r"\1***", SECRET.sub("***", text))


def generalize(text):
    text = re.sub(r"(?:~|\$\w+|\$\{\w+\})?(?:/[\w.@+-]+)+/", "", text)
    text = re.sub(r"\b[0-9a-f]{7,40}\b|\d+", "N", text)
    text = re.sub(r"\*\.\w+", "*", text)
    return " ".join(text.split())


def error_line(output):
    if "Traceback (most recent call last)" in output or "\n    at " in output:
        found = EXCEPTION.findall(output)
        if found:
            return generalize(found[-1])[:100]
    found = SHELL_ERROR.search(output) if len(output) < 4000 else None
    return generalize(found.group())[:100] if found else ""


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict))


def script_files(command):
    if not SCRIPT.search(command):
        return frozenset()
    return frozenset(re.sub(r"\d+", "N", name) for name in FILE.findall(command))


def read_calls(job):
    path, session, since, regex = job
    pending, calls = {}, []
    with open(path, "rb") as lines:
        for line in lines:
            starts = b'"tool_use"' in line and b'"Bash"' in line
            if not starts and not any(i.decode() in pending for i in RESULT_ID.findall(line)):
                continue
            try:
                entry = json.loads(line)
                content = entry["message"]["content"]
            except (ValueError, KeyError, TypeError):
                continue
            for block in content if isinstance(content, list) else []:
                kind = block.get("type") if isinstance(block, dict) else None
                if kind == "tool_use" and block.get("name") == "Bash":
                    try:
                        at = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")).astimezone()
                    except (KeyError, ValueError):
                        continue
                    command = (block.get("input") or {}).get("command", "")
                    if at.timestamp() < since or regex and not regex.search(command):
                        continue
                    files = script_files(command)
                    kept = command if regex else generalize(command) if files else ""
                    pending[block["id"]] = Call(block["id"], session, at.date().isoformat(), kept, files, False, "")
                elif kind == "tool_result" and block.get("tool_use_id") in pending:
                    call = pending.pop(block["tool_use_id"])
                    calls.append(call._replace(flagged=bool(block.get("is_error")), error=error_line(text_of(block.get("content")))))
    return calls + list(pending.values())


def recent_transcripts(root, since):
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        for path in folder.rglob("*.jsonl"):
            if path.stat().st_mtime >= since:
                yield folder.name, path, path.relative_to(folder).parts[0].removesuffix(".jsonl")


def load(args):
    since = time.time() - args.days * 86400
    jobs = [
        (path, f"{project}/{session}", since, args.regex)
        for project, path, session in recent_transcripts(args.root, since)
        if args.all_projects or any(name in project for name in args.project)
    ]
    jobs.sort(key=lambda job: -job[0].stat().st_size)
    calls = {}
    with Pool(max(1, (os.cpu_count() or 2) // 2)) as pool:
        for batch in pool.imap_unordered(read_calls, jobs, chunksize=1):
            for call in batch:
                calls[call.id] = call
    if not calls:
        sys.exit(f"look.py: read {len(jobs)} transcripts and found no {'matching command' if args.regex else 'Bash calls'}. Check --project and --days, or the transcript format changed.")
    print(f"{len(calls)} commands, {sessions(calls.values())} sessions, last {args.days} days")
    return list(calls.values())


def sessions(calls):
    return len({call.session for call in calls})


def top_groups(calls, keys_of, args):
    groups = collections.defaultdict(list)
    for call in calls:
        for key in keys_of(call):
            groups[key].append(call)
    kept = [(key, group) for key, group in groups.items() if sessions(group) >= args.min_sessions]
    return sorted(kept, key=lambda item: (-sessions(item[1]), -len(item[1]), item[0]))[: args.top]


def scan(args):
    calls = load(args)
    print("\nOne-off scripts, by the file they touch\nsessions   calls variants  failed")
    for name, group in top_groups(calls, lambda c: c.files, args):
        print(f"{sessions(group):>8} {len(group):>7} {len({c.command for c in group}):>8} {sum(c.failed for c in group):>7}  {name}")
    print("\nThe same error in different sessions\nsessions   calls  silent")
    for error, group in top_groups(calls, lambda c: {c.error} - {""}, args):
        print(f"{sessions(group):>8} {len(group):>7} {sum(not c.flagged for c in group):>7}  {redact(error)}")


def match(args):
    calls = load(args)
    print(f"{len({generalize(c.command) for c in calls})} variants, {sum(c.failed for c in calls)} failed")
    for error, count in collections.Counter(c.error for c in calls if c.error).most_common(5):
        print(f"  {count:>5}  {redact(error)}")
    days = collections.defaultdict(list)
    for call in calls:
        days[call.day].append(call)
    print("\nday         calls sessions")
    for day in sorted(days):
        print(f"{day}  {len(days[day]):>5} {sessions(days[day]):>8}")
    latest = {c.session: c for c in sorted(calls, key=lambda c: c.day)}
    for call in list(latest.values())[-args.samples :] if args.samples else []:
        print(f"\n--- {call.day} {call.session[-12:]}{' failed' if call.failed else ''}\n{redact(call.command)[:600]}")


def projects(args):
    since = time.time() - args.days * 86400
    found = collections.defaultdict(set)
    for project, _, session in recent_transcripts(args.root, since):
        found[project].add(session)
    for project, ids in sorted(found.items(), key=lambda item: (-len(item[1]), item[0]))[: args.top]:
        print(f"{len(ids):>5}  {project}")


def main():
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["projects", "scan", "match"])
    parser.add_argument("regex", nargs="?", type=re.compile)
    parser.add_argument("--project", action="append", default=[])
    parser.add_argument("--all-projects", action="store_true")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--min-sessions", type=int, default=3)
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--root", type=Path, default=config / "projects")
    args = parser.parse_args()
    if args.action == "projects":
        return projects(args)
    if not (args.project or args.all_projects):
        parser.error("name a --project, or pass --all-projects")
    if (args.action == "match") != bool(args.regex):
        parser.error("match takes a regex, and only match does")
    {"scan": scan, "match": match}[args.action](args)


if __name__ == "__main__":
    main()

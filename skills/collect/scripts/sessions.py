#!/usr/bin/env python3
"""Find failed tool calls in Claude Code session records. A source for count.py. Writes nothing.

  sessions.py [FOLDER] [--since YYYY-MM-DD] [--until YYYY-MM-DD]

FOLDER is where the work happened, by default the current folder. Folders below it count too.
Only sessions that started there are read. The default period is the last 30 days.
"""
import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

# The shell's own prefix separates a real error from a file that quotes one.
SHELL = re.compile(r"^(?:\(eval\)|[\w./~-]*sh)(?P<line>(?::[\w-]+)*(?::\d+|: line \d+|: \d+))?: (?P<message>\S.*)$", re.M)
SHELL_WORDS = re.compile(r"not found|no matches found|syntax error")
EXCEPTION = re.compile(r"^(?:[\w.]+\.)?([A-Z]\w*(?:Error|Exception)\b.*)$", re.M)
COMPLAINT = re.compile(r"^.*(?:error|fatal|failed|failure|not found|no such|denied|cannot|can't|invalid|unknown|must ).*$", re.M | re.I)
EXIT_CODE = re.compile(r"\AExit code (\d+)\s*")
RESULT_ID = re.compile(rb'"tool_use_id":\s*"([^"]+)"')
SECRET = re.compile(
    r"\b(?:gh[pousr]_\w{16,}|github_pat_\w{16,}|sk-[\w-]{16,}|xox[abp]-[\w-]{10,}|AKIA[A-Z0-9]{12,}|eyJ[\w-]{10,}\.[\w.-]+)"
    r"|(?i:(?<=bearer )[\w.~+/-]{8,}=*)"
    r"|(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"
)


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict))


def generalize(line):
    line = re.sub(r"(?:~|\.{1,2})?(?:/[\w.@+-]+)+/?", "PATH", line)
    line = re.sub(r"\b[0-9a-f]{7,40}\b|\d+", "N", line)
    return " ".join(line.split())[:100]


def shell_key(message):
    if message.startswith("no matches found"):
        return "no matches found"
    name = re.match(r"(\S+): (?:command )?not found$", message)
    if name:
        return f"command not found: {name[1]}"
    if message.startswith("command not found"):
        return message.strip()[:100]
    return generalize(message)


def failures(tool, output, flagged):
    """Return {key: line} for one tool result."""
    if tool == "Bash":
        shell = [m for m in SHELL.finditer(output) if m["line"] or SHELL_WORDS.search(m["message"])]
        if shell:
            return {shell_key(m["message"]): m[0] for m in shell}
    if not flagged:
        return {}
    code = EXIT_CODE.match(output)
    body = output[code.end():] if code else output
    exceptions = EXCEPTION.findall(body) if "Traceback (most recent call last)" in body else []
    complaint = COMPLAINT.search(body)
    line = exceptions[-1] if exceptions else complaint[0].strip() if complaint else ""
    if line:
        return {f"{tool}: {generalize(line)}": line}
    return {f"{tool}: exit code {code[1]}" if code else f"{tool}: failed": body.strip().split("\n")[0]}


def roots():
    folders = [os.environ.get("CLAUDE_CONFIG_DIR"), Path.home() / ".claude"]
    return list(dict.fromkeys(Path(f).expanduser() / "projects" for f in folders if f))


def record_files(folder, since):
    name = re.sub(r"[^A-Za-z0-9]", "-", folder)
    start = datetime.combine(since, datetime.min.time()).timestamp()
    for root in roots():
        for project in sorted(root.glob(name + "*")):
            if project.name == name or project.name.startswith(name + "-"):
                yield from (p for p in sorted(project.rglob("*.jsonl")) if p.stat().st_mtime >= start)


def tool_results(path):
    """Yield (call, entry, block, line number) for each tool result, with the call that asked for it."""
    calls = {}
    with open(path, "rb") as lines:
        for number, line in enumerate(lines, 1):
            if b'"tool_use"' not in line and not any(i.decode() in calls for i in RESULT_ID.findall(line)):
                continue
            try:
                entry = json.loads(line)
                blocks = entry["message"]["content"]
            except (ValueError, KeyError, TypeError):
                continue
            for block in blocks if isinstance(blocks, list) else []:
                kind = block.get("type") if isinstance(block, dict) else None
                if kind == "tool_use":
                    calls[block["id"]] = (block.get("name", "unknown"), entry)
                elif kind == "tool_result" and block.get("tool_use_id") in calls:
                    yield calls.pop(block["tool_use_id"]), entry, block, number


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", default=".")
    parser.add_argument("--since", type=date.fromisoformat)
    parser.add_argument("--until", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    since = args.since or args.until - timedelta(days=29)
    folder = os.path.realpath(args.folder)

    seen, twice, denied, files, sessions = set(), 0, 0, 0, set()
    for path in record_files(folder, since):
        files += 1
        for (tool, call), entry, block, number in tool_results(path):
            where, at = call.get("cwd") or "", call.get("timestamp")
            if not at or not (where == folder or where.startswith(folder + "/")):
                continue
            at = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone()
            if not since <= at.date() <= args.until:
                continue
            if block["tool_use_id"] in seen:
                twice += 1
                continue
            seen.add(block["tool_use_id"])
            sessions.add(call.get("sessionId"))
            if entry.get("toolDenialKind"):
                denied += 1
                continue
            flagged = bool(block.get("is_error"))
            for key, line in failures(tool, text_of(block.get("content")), flagged).items():
                print(json.dumps({
                    "type": "observation", "source": "sessions", "id": block["tool_use_id"], "key": SECRET.sub("***", key),
                    "at": at.isoformat(timespec="seconds"), "session": call.get("sessionId"),
                    "text": SECRET.sub("***", line)[:200], "link": f"{path}:{number}", "silent": not flagged,
                }, ensure_ascii=False))
    if not files:
        sys.exit(f"No session records for {folder} since {since}.")
    print(json.dumps({
        "type": "coverage", "source": "sessions", "where": folder, "from": since.isoformat(), "to": args.until.isoformat(),
        "looked_at": len(seen), "unit": f"tool calls from {len(sessions)} sessions",
        "skipped": {k: v for k, v in {"seen twice": twice, "denied, so not a failure": denied}.items() if v},
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

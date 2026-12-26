#!/usr/bin/env python3
"""Add up what Claude Code sessions cost at list price, and split it. Writes nothing.

  cost.py [FOLDER] [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--by ELEMENT]...

FOLDER is where the sessions started, by default the current folder. Folders below it count too.
The default period is the last 30 days. Without --by, it splits by kind and who.

  kind     store (context saved to the cache), store again (saved once more after the cache was
           lost), read (saved context read back), write (text and tool calls), think, input
  who      the main conversation, or each job given to a subagent
  prompt   each message a person sent, with the subagents it started
  skill    the skill in use, from the call to the person's next message (an estimate)
  tool     the tools that the answer called
  model, effort, context (its size), session, project, day

Minutes are the time spent waiting for answers. Parallel subagents add up.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
from sessions import SECRET, record_files, roots, text_of

PRICES = json.loads(Path(__file__).with_name("prices.json").read_text())
RESULT = b'"toolUseResult":'
TIME = re.compile(rb'"timestamp":\s*"([^"]+)"')
COMMAND = re.compile(r"<command-name>/?([^<]+)</command-name>")
ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
KINDS = ("store", "store again", "read", "write", "think", "input")
ELEMENTS = ("kind", "who", "prompt", "skill", "tool", "model", "effort", "context", "session", "project", "day")
NOTICE = "(notices, such as a subagent that finished)"
TOP = 20


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone()


def later(last, line):
    """The time of this line, or `last`. After a compaction, lines with an older time can follow."""
    found = TIME.search(line)
    try:
        return max(filter(None, (last, when(found[1].decode()))))
    except (TypeError, ValueError):
        return last


def tokens(usage):
    """Split one usage record into kinds. The two cache lifetimes have different prices."""
    get = lambda name: usage.get(name) or 0
    hour = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    think = min((usage.get("output_tokens_details") or {}).get("thinking_tokens") or 0, get("output_tokens"))
    return {"store": max(get("cache_creation_input_tokens") - hour, 0), "store 1h": hour, "read": get("cache_read_input_tokens"),
            "write": get("output_tokens") - think, "think": think, "input": get("input_tokens")}


def context(usage):
    return sum(v for k, v in tokens(usage).items() if k not in ("write", "think"))


def price(model, usage, day):
    """Dollars by kind, or None for a model without a known price."""
    name = re.sub(r"-\d{8}$", "", model)
    rows = [r for r in PRICES["models"] if r["model"] == name and r.get("from", "") <= day]
    if not rows:
        return None
    row = rows[-1]
    times = (row.get("over_100k", 1) if context(usage) > 100_000 else 1) * (1.1 if usage.get("inference_geo") == "us" else 1)
    if usage.get("speed") == "fast":
        times *= row.get("fast", 1)
    rate = {"store": row["input"] * 1.25, "store 1h": row["input"] * 2, "read": row["read"],
            "write": row["output"], "think": row["output"], "input": row["input"]}
    return {k: n * rate[k] * times / 1e6 for k, n in tokens(usage).items()}


def prompt_in(entry):
    """The text that started a new piece of work, or None."""
    if entry.get("isCompactSummary"):
        return None
    text = text_of(entry["message"].get("content")).strip()
    if entry.get("promptSource") or entry.get("origin") or text.startswith("<command-message>"):
        return text
    return text if text and not entry.get("isMeta") and not text.startswith("<") else None


def by_a_person(entry):
    kind = (entry.get("origin") or {}).get("kind", "human")
    return entry.get("promptSource") != "system" and kind == "human"


def title(text):
    command = COMMAND.search(text)
    if command:
        args = ARGS.search(text)
        text = f"/{command[1]} {args[1] if args else ''}"
    return SECRET.sub("***", " ".join(text.split()))[:60]


class Records:
    def __init__(self):
        self.answers, self.starts, self.jobs, self.own_total = {}, {}, {}, {}
        self.where, self.searches = {}, set()

    def read(self, path):
        root = next(r for r in roots() if path.is_relative_to(r))
        session, agent = path.relative_to(root).parts[1].removesuffix(".jsonl"), None
        if "subagents" in path.parts:
            agent = path.stem
            meta = path.with_name(agent + ".meta.json")
            meta = json.loads(meta.read_text()) if meta.exists() else {}
            self.jobs.setdefault(agent, (meta.get("toolUseId"), title(meta.get("description") or meta.get("agentType") or agent)))
        work = {"id": agent, "title": "(before the first message)", "person": True, "skill": None}
        found, last, size = {}, None, {}
        with open(path, "rb") as lines:
            for line in lines:
                if RESULT in line or b'"compact_boundary"' in line:
                    last = later(last, line)
                    if b'"searchCount":' in line and last:
                        self.searches.add((session, last))
                    continue
                if not any(kind in line for kind in (b'"user"', b'"assistant"', b'"cost-state"')):
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                if entry.get("cwd"):
                    self.where.setdefault(session, entry["cwd"])
                if entry.get("type") == "cost-state":
                    self.own_total[session] = entry.get("totalCostUSD")
                elif entry.get("type") == "user" and isinstance(entry.get("message"), dict):
                    last = later(last, line)
                    text = None if agent or entry.get("isSidechain") else prompt_in(entry)
                    if text is not None:
                        command = COMMAND.search(text)
                        work = {"id": entry["uuid"], "title": f"{when(entry['timestamp']):%m-%d %H:%M}  {title(text)}", "person": by_a_person(entry),
                                "skill": command[1] if command else None}
                elif entry.get("type") == "assistant" and (entry.get("message") or {}).get("usage"):
                    message, at = entry["message"], when(entry["timestamp"])
                    usage = message["usage"]
                    side = bool(entry.get("isSidechain"))
                    answer = found.get(message["id"])
                    if not answer:
                        lost = context(usage) and (usage.get("cache_read_input_tokens") or 0) < size.get(side, 0) / 2
                        answer = found[message["id"]] = {
                            "model": message.get("model") or "unknown", "effort": entry.get("effort") or "unknown", "usage": usage, "at": at,
                            "began": last or at, "session": session, "agent": agent or ("subagent" if side else None), "work": work,
                            "tools": set(), "lost": lost}
                    if (usage.get("output_tokens") or 0) > (answer["usage"].get("output_tokens") or 0) or not context(answer["usage"]):
                        answer["usage"] = usage
                    size[side] = context(answer["usage"]) or size.get(side, 0)
                    answer["end"] = last = at
                    work["skill"] = work["skill"] or entry.get("attributionSkill")
                    for block in message.get("content") or []:
                        if isinstance(block, dict) and block.get("type") == "tool_use":
                            answer["tools"].add(block["name"])
                            self.starts[block["id"]] = work
                            if block["name"] == "Skill":
                                work["skill"] = (block.get("input") or {}).get("skill") or work["skill"]
                    answer["skill"] = work["skill"]
        for id, answer in found.items():
            # One answer can be in several files. Keep the fullest copy, and the main conversation's when they are equal.
            rank = (sum(tokens(answer["usage"]).values()), not answer["agent"])
            if id not in self.answers or rank > self.answers[id]["rank"]:
                self.answers[id] = {**answer, "rank": rank}

    def cause(self, work):
        """Follow a subagent up to the message that started it."""
        passed = set()
        while work["id"] in self.jobs and work["id"] not in passed:
            passed.add(work["id"])
            above = self.starts.get(self.jobs[work["id"]][0])
            if not above:
                return {**work, "title": "(a subagent whose start was not found)"}
            work = above
        return work


def cost_of(answer):
    """Dollars by kind, or None. An advisor model's tokens are only in `iterations`."""
    day = answer["at"].date().isoformat()
    calls = [(answer["model"], answer["usage"])]
    calls += [(i["model"], i) for i in answer["usage"].get("iterations") or [] if i.get("type") == "advisor_message" and i.get("model")]
    total = Counter()
    for model, usage in calls:
        dollars = price(model, usage, day)
        if dollars is None:
            return None
        for kind, value in dollars.items():
            kind = "store again" if answer["lost"] and kind.startswith("store") else kind.removesuffix(" 1h")
            total[kind] += value
    return total


def label(element, answer, records, folder):
    if element == "who":
        return "main conversation" if not answer["agent"] else f"subagent: {records.jobs.get(answer['agent'], (None, 'unknown job'))[1]}"
    if element in ("prompt", "skill"):
        cause = records.cause(answer["work"])
        if element == "skill":
            return answer["skill"] or cause["skill"] or "none"
        return (cause["id"], cause["title"]) if cause["person"] else ("", NOTICE)
    if element == "tool":
        return " + ".join(sorted(answer["tools"])) or "none, only text"
    if element == "context":
        size = context(answer["usage"]) // 100_000
        return f"{size}00K to {size + 1}00K tokens" if size else "under 100K tokens"
    if element == "project":
        return os.path.relpath(records.where[answer["session"]], folder)
    if element == "day":
        return answer["at"].date().isoformat()
    return answer[element]


def table(element, answers, records, folder):
    dollars, minutes, count = defaultdict(float), Counter(), Counter()
    for answer in answers:
        if element == "kind":
            for kind, value in answer["cost"].items():
                dollars[kind] += value
                count[kind] += value > 0
            continue
        key = label(element, answer, records, folder)
        dollars[key] += sum(answer["cost"].values())
        minutes[key] += max((answer["end"] - answer["began"]).total_seconds(), 0) / 60
        count[key] += 1
    total = sum(dollars.values()) or 1
    print(f"\nby {element}\n{'$':>9} {'share':>6} {'answers':>8} {'min':>6}")
    rows = sorted(dollars.items(), key=lambda row: (-row[1], str(row[0])))
    for key, value in rows[:TOP]:
        spent = "" if element == "kind" else f"{minutes[key]:.1f}"
        print(f"{value:9.2f} {value / total:6.0%} {count[key]:8} {spent:>6}  {key[1] if isinstance(key, tuple) else key}")
    if len(rows) > TOP:
        rest = rows[TOP:]
        print(f"{sum(v for _, v in rest):9.2f} {sum(v for _, v in rest) / total:6.0%} {sum(count[k] for k, _ in rest):8} {'':>6}  {len(rest)} more")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", default=".")
    parser.add_argument("--since", type=date.fromisoformat)
    parser.add_argument("--until", type=date.fromisoformat, default=date.today())
    parser.add_argument("--by", choices=ELEMENTS, action="append")
    args = parser.parse_args()
    since = args.since or args.until - timedelta(days=29)
    folder = os.path.realpath(os.path.expanduser(args.folder))

    records = Records()
    for path in sorted(record_files(folder, since), key=lambda p: ("subagents" in p.parts, str(p))):
        records.read(path)
    inside = {s for s, cwd in records.where.items() if cwd == folder or cwd.startswith(folder.rstrip("/") + "/")}
    everything = [a for a in records.answers.values() if a["session"] in inside and sum(tokens(a["usage"]).values())]
    for answer in everything:
        answer["cost"] = cost_of(answer)
    answers = [a for a in everything if since <= a["at"].date() <= args.until]
    if not answers:
        sys.exit(f"No answers in the session records for {folder} from {since} to {args.until}.")

    priced = [a for a in answers if a["cost"] is not None]
    print(f"{len(answers)} answers from {len({a['session'] for a in answers})} sessions in {folder}, {since} to {args.until}")
    print(f"${sum(sum(a['cost'].values()) for a in priced):.2f} at API list price (prices checked {PRICES['checked']}). This is not a bill.")
    unknown = Counter(a["model"] for a in answers if a["cost"] is None)
    if unknown:
        print("No price known, so not in the dollars: " + ", ".join(f"{m} ({n} answers)" for m, n in unknown.most_common()))
    searches = sum(s in inside and since <= t.date() <= args.until for s, t in records.searches)
    print(f"Also not in the dollars: {searches} web searches, retries, and small calls that the records leave out.")
    compared = {s for s, v in records.own_total.items() if s in inside and v is not None}
    if compared:
        ours = sum(sum(a["cost"].values()) for a in everything if a["session"] in compared and a["cost"])
        theirs = sum(records.own_total[s] for s in compared)
        print(f"Check: Claude Code wrote its own total in {len(compared)} of these sessions. It says ${theirs:.4f}, this script ${ours:.4f}.")
    for element in args.by or ("kind", "who"):
        table(element, priced, records, folder)


if __name__ == "__main__":
    main()

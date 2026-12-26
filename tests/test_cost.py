import json
import re
import tempfile
import unittest
from pathlib import Path

from test_collect import run

DAY = "2026-12-20"
PERIOD = ("--since", "2026-12-18", "--until", "2026-12-22")
WORK = "/work/app"


def at(minute, day=DAY):
    return f"{day}T12:{minute:02}:00.000Z"


def said(text, id="p1", minute=0, **more):
    return {"type": "user", "uuid": id, "timestamp": at(minute), "cwd": WORK, "message": {"content": text}, "promptSource": "typed", **more}


def answer(id="m1", minute=1, day=DAY, model="claude-opus-5-6", out=0, read=0, store=0, hour=0, input=0, think=0, calls=(), usage=None, **more):
    return {"type": "assistant", "uuid": f"{id}-{len(calls)}-{minute}", "timestamp": at(minute, day), "cwd": WORK, "effort": "high", "message": {
        "id": id, "model": model, "content": [{"type": "tool_use", "id": c[0], "name": c[1], "input": c[2] if len(c) > 2 else {}} for c in calls],
        "usage": {"input_tokens": input, "output_tokens": out, "cache_read_input_tokens": read, "cache_creation_input_tokens": store + hour,
                  "cache_creation": {"ephemeral_5m_input_tokens": store, "ephemeral_1h_input_tokens": hour},
                  "output_tokens_details": {"thinking_tokens": think}, **(usage or {})}}, **more}


class CostTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)

    def write(self, *rows, file="s1.jsonl", project="-work-app"):
        path = self.home / ".claude/projects" / project / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return path

    def job(self, id, call, title, *rows):
        self.write(*rows, file=f"s1/subagents/agent-{id}.jsonl")
        (self.home / f".claude/projects/-work-app/s1/subagents/agent-{id}.meta.json").write_text(json.dumps({"toolUseId": call, "description": title}))

    def cost(self, *by, period=PERIOD, folder=WORK):
        return run("cost.py", folder, *period, *(x for b in by for x in ("--by", b)), home=self.home)

    def total(self, **kw):
        out = self.cost(**kw).stdout
        return float(re.search(r"(?m)^\$([\d.]+) at API", out)[1])

    def row(self, out, name):
        """Dollars, answers and minutes of one row."""
        found = re.search(rf"(?m)^ *([\d.]+) +\d+% +(\d+) +([\d.]*) +.*{re.escape(name)}", out)
        self.assertIsNotNone(found, out)
        return float(found[1]), int(found[2]), float(found[3] or 0)

    def test_an_answer_written_on_several_lines_counts_once(self):
        self.write(said("go"), answer(out=1_000_000), answer(out=1_000_000, calls=[("t1", "Bash")]), answer(out=1_000_000, calls=[("t1", "Bash"), ("t2", "Read")]))
        self.assertEqual(self.total(), 20)
        self.assertIn("1 answers", self.cost().stdout)

    def test_an_answer_copied_to_another_session_counts_once(self):
        self.write(said("go"), answer(out=1_000_000))
        self.write(said("go"), answer(out=1_000_000), answer("m2", 2, out=1_000_000), file="s2.jsonl")
        self.assertEqual(self.total(), 40)

    def test_the_fullest_copy_of_an_answer_is_kept(self):
        self.write(said("go"), answer(out=1), answer(out=1_000_000, calls=[("t1", "Bash")]))
        self.assertEqual(self.total(), 20)

    def test_each_kind_of_token_has_its_own_price(self):
        self.write(said("go"), answer(input=1_000_000, out=1_000_000, think=250_000, read=10_000_000, store=1_000_000, hour=1_000_000))
        out = self.cost("kind").stdout
        for kind, dollars in {"input": 4, "write": 15, "think": 5, "read": 2, "store": 5 + 8}.items():
            self.assertEqual(self.row(out, kind)[0], dollars, kind)

    def test_old_work_keeps_the_price_of_its_day(self):
        for day, dollars in {"2026-10-05": 2, "2026-10-09": 1}.items():
            self.write(said("go"), answer(day=day, model="claude-sonnet-5-5", read=10_000_000))
            self.assertEqual(self.total(period=("--since", day, "--until", day)), dollars)

    def test_a_long_request_to_a_model_with_a_higher_tier_costs_more(self):
        self.write(said("go"), answer(model="claude-haiku-5-5-20261101", input=90_000, out=2_000_000), answer("m2", 2, model="claude-haiku-5-5", input=90_000, read=20_000, out=2_000_000))
        self.assertEqual(self.total(), round(0.009 + 1 + 5 * (0.009 + 0.0002 + 1), 2))

    def test_a_model_without_a_price_is_named_and_not_guessed(self):
        self.write(said("go"), answer(model="claude-opus-5-9", out=1_000_000), answer("m2", 2, out=1_000_000))
        out = self.cost().stdout
        self.assertIn("claude-opus-5-9 (1 answers)", out)
        self.assertEqual(self.total(), 20)

    def test_an_advisor_that_only_shows_in_the_iterations_is_counted(self):
        self.write(said("go"), answer(out=1_000_000, usage={"iterations": [{"type": "message", "output_tokens": 1_000_000}, {"type": "advisor_message", "model": "claude-opus-5", "output_tokens": 1_000_000}]}))
        self.assertEqual(self.total(), 45)

    def test_a_message_carries_the_subagents_it_started(self):
        self.write(said("find it"), answer(out=1_000_000, calls=[("t1", "Agent")]), said("thanks", "p2", 5), answer("m2", 6, out=1_000_000))
        self.job("a", "t1", "Look around", answer("m3", 2, out=1_000_000, calls=[("t2", "Agent")]))
        self.job("b", "t2", "Look deeper", answer("m4", 7, out=1_000_000))
        out = self.cost("prompt", "who").stdout
        self.assertEqual(self.row(out, "find it")[:2], (60, 3))
        self.assertEqual(self.row(out, "thanks")[:2], (20, 1))
        self.assertEqual(self.row(out, "subagent: Look deeper")[:2], (20, 1))
        self.assertEqual(self.row(out, "main conversation")[:2], (40, 2))

    def test_a_summary_is_not_a_new_message_and_notices_are_apart(self):
        self.write(said("go"), answer(out=1_000_000), said("This session is being continued", "p2", 2, promptSource=None, isCompactSummary=True), answer("m2", 3, out=1_000_000),
                   said("<task-notification>", "p3", 4, promptSource="system", origin={"kind": "task-notification"}), answer("m3", 5, out=1_000_000))
        out = self.cost("prompt").stdout
        self.assertEqual(self.row(out, "  go")[:2], (40, 2))
        self.assertEqual(self.row(out, "(notices")[:2], (20, 1))

    def test_context_saved_again_after_the_cache_was_lost_is_apart(self):
        self.write(said("go"), answer(store=1_000_000), answer("m2", 2, read=1_000_000, store=200_000), answer("m3", 50, store=1_200_000))
        out = self.cost("kind").stdout
        self.assertEqual(self.row(out, " store\n")[:2], (6, 2))
        self.assertEqual(self.row(out, "store again")[:2], (6, 1))

    def test_minutes_leave_out_the_wait_for_the_person(self):
        self.write(said("go"), answer(minute=2, out=1_000_000), said("next", "p2", 30), {"type": "system", "subtype": "compact_boundary", "timestamp": at(31)},
                   said("an older line", None, 3, promptSource=None, isMeta=True), answer("m2", 34, out=1_000_000))
        self.assertEqual(self.row(self.cost("who").stdout, "main conversation")[2], 5)

    def test_a_skill_holds_until_the_next_message(self):
        self.write(said("go"), answer(out=1_000_000, calls=[("t1", "Skill", {"skill": "tidy"})]), answer("m2", 2, out=1_000_000), said("next", "p2", 3), answer("m3", 4, out=1_000_000),
                   said("<command-message>x:sweep</command-message>\n<command-name>/x:sweep</command-name>\n<command-args>all</command-args>", "p3", 5, promptSource=None), answer("m4", 6, out=1_000_000))
        out = self.cost("skill", "prompt").stdout
        self.assertEqual(self.row(out, "tidy")[:2], (40, 2))
        self.assertEqual(self.row(out, "  x:sweep")[:2], (20, 1))
        self.assertEqual(self.row(out, "none")[:2], (20, 1))
        self.assertIn("/x:sweep all", out)

    def test_only_the_named_folder_and_period_count(self):
        self.write(said("go"), answer(out=1_000_000), answer("m2", day="2026-12-01", out=1_000_000))
        self.write({**said("go"), "cwd": "/work-app"}, {**answer("m3", out=1_000_000), "cwd": "/work-app"}, file="s3.jsonl")
        self.assertEqual(self.total(), 20)
        self.assertEqual(self.total(folder="/work"), 20)

    def test_a_session_still_counts_after_the_agent_moves_to_another_folder(self):
        self.write(said("go"), {**answer(out=1_000_000), "cwd": "/elsewhere"})
        self.assertEqual(self.total(), 20)

    def test_nothing_read_is_not_reported_as_zero(self):
        result = self.cost()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_claude_codes_own_total_is_shown_beside_ours(self):
        self.write(said("go"), answer(out=1_000_000), {"type": "cost-state", "totalCostUSD": 3}, {"type": "cost-state", "totalCostUSD": 21.5})
        self.assertIn("in 1 of these sessions. It says $21.5000, this script $20.0000", self.cost().stdout)

    def test_a_token_in_a_message_is_masked(self):
        secret = "ghp_" + "a1" * 12
        self.write(said(f"use {secret}"), answer(out=1_000_000))
        out = self.cost("prompt").stdout
        self.assertIn("use ***", out)
        self.assertNotIn(secret, out)

    def test_broken_lines_and_odd_times_do_not_stop_it(self):
        path = self.write(said("go"), answer(out=1_000_000, calls=[("t1", "Log", {"timestamp": "yesterday"})]))
        path.write_text(path.read_text() + '{"type":"assistant","mess')
        self.assertEqual(self.total(), 20)


if __name__ == "__main__":
    unittest.main()

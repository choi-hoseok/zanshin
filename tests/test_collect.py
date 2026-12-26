import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent / "skills/collect/scripts"
DAY = "2026-12-20T12:00:00.000Z"
PERIOD = ("--since", "2026-12-18", "--until", "2026-12-22")


def run(script, *args, stdin="", home=None):
    env = {**os.environ, "HOME": str(home or "/nonexistent")}
    env.pop("CLAUDE_CONFIG_DIR", None)
    return subprocess.run([sys.executable, SCRIPTS / script, *map(str, args)], input=stdin, capture_output=True, text=True, env=env)


def lines(*items):
    return "\n".join(json.dumps(i) for i in items)


COVERAGE = {"type": "coverage", "source": "s", "looked_at": 54, "unit": "commands"}


def seen(id, key="a", **more):
    return {"type": "observation", "source": "s", "id": id, "key": key, **more}


class CountTest(unittest.TestCase):
    def test_an_event_that_arrives_twice_counts_once(self):
        out = run("count.py", stdin=lines(COVERAGE, seen("1"), seen("1"), seen("2"))).stdout
        self.assertRegex(out, r"(?m)^ +2 +54 .* a$")

    def test_nothing_found_still_says_how_much_was_read(self):
        out = run("count.py", stdin=lines(COVERAGE)).stdout
        self.assertIn("looked at 54 commands", out)
        self.assertIn("0 found", out)

    def test_no_coverage_is_not_reported_as_zero(self):
        result = run("count.py", stdin=lines(seen("1")))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Not looked at", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_a_missing_value_is_shown_as_unknown(self):
        out = run("count.py", stdin=lines({"type": "coverage", "source": "s"}, seen("1"))).stdout
        self.assertIn("looked at unknown items in unknown", out)
        self.assertRegex(out, r"(?m)^ +1 +unknown +unknown +0  a$")

    def test_a_wrong_shape_names_the_line(self):
        for bad in ('{"type": "observation", "source": "s", "id": "1"}', '{"type": "other"}', "not json"):
            result = run("count.py", stdin=lines(COVERAGE) + "\n" + bad)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("line 2", result.stderr)

    def test_dropping_an_observation_lowers_the_count_and_says_so(self):
        out = run("count.py", "--drop", "1", stdin=lines(COVERAGE, seen("1"), seen("2"))).stdout
        self.assertIn("dropped 1", out)
        self.assertRegex(out, r"(?m)^ +1 +54 .* a$")
        self.assertNotEqual(run("count.py", "--drop", "9", stdin=lines(COVERAGE, seen("1"))).returncode, 0)

    def test_the_sample_is_the_same_every_time(self):
        data = lines(COVERAGE, *(seen(str(i), text=f"case {i}") for i in range(50)))
        first, again = (run("count.py", "--show", "a", stdin=data).stdout for _ in range(2))
        self.assertIn("20 of 50", first)
        self.assertEqual(first, again)

    def test_several_keys_can_be_shown_at_once(self):
        out = run("count.py", "--show", "a", "--show", "b", stdin=lines(COVERAGE, seen("1"), seen("2", "b"), seen("3", "c"))).stdout
        self.assertEqual(re.findall(r"(?m)^\d of \d: (.)$", out), ["a", "b"])


class SessionsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.folder = self.home / "code/app"
        self.count = 0

    def call(self, output, *, cwd=None, error=False, tool="Bash", at=DAY, id=None, root=".claude", started=None, **result):
        self.count += 1
        id = id or f"toolu_{self.count}"
        cwd = str(cwd or self.folder)
        name = re.sub(r"[^A-Za-z0-9]", "-", str(started or cwd))
        path = self.home / root / "projects" / name / "session-1.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        shared = {"cwd": cwd, "timestamp": at, "sessionId": "session-1"}
        use = {"type": "tool_use", "id": id, "name": tool, "input": {}}
        done = {"type": "tool_result", "tool_use_id": id, "content": output, "is_error": error}
        with open(path, "a") as f:
            f.write(lines({**shared, "message": {"content": [use]}}, {**shared, **result, "message": {"content": [done]}}) + "\n")

    def find(self, folder=None, *args):
        result = run("sessions.py", folder or self.folder, *(args or PERIOD), home=self.home)
        self.assertEqual(result.returncode, 0, result.stderr)
        items = [json.loads(line) for line in result.stdout.splitlines()]
        return items[-1], items[:-1]

    def test_a_file_that_quotes_an_error_is_not_an_error(self):
        self.call("- `command not found: timeout` happened 170 times\n12:(eval):1: command not found: x\n  zsh:1: no matches found: *")
        coverage, found = self.find()
        self.assertEqual((coverage["looked_at"], found), (1, []))

    def test_a_shell_error_counts_even_when_the_call_was_marked_as_a_success(self):
        self.call("(eval):1: command not found: yt-dlp")
        self.call("bash: line 3: yt-dlp: command not found", error=True)
        _, found = self.find()
        self.assertEqual([(o["key"], o["silent"]) for o in found], [("command not found: yt-dlp", True), ("command not found: yt-dlp", False)])

    def test_failures_that_differ_only_in_paths_and_numbers_share_a_key(self):
        for path, line in (("/a/b.py", 3), ("/c/d/e.py", 91)):
            self.call(f"Exit code 1\nerror: {path}:{line} is not valid", error=True)
        self.assertEqual(len({o["key"] for o in self.find()[1]}), 1)

    def test_an_exit_code_without_a_message_is_still_reported(self):
        self.call("Exit code 1", error=True)
        self.assertEqual(self.find()[1][0]["key"], "Bash: exit code 1")

    def test_a_session_copied_to_a_second_config_folder_counts_once(self):
        for root in (".claude", ".claude-work"):
            self.call("(eval):1: command not found: x", id="toolu_same", root=root)
        env = {**os.environ, "HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.home / ".claude-work")}
        out = subprocess.run([sys.executable, SCRIPTS / "sessions.py", self.folder, *PERIOD], capture_output=True, text=True, env=env).stdout
        *found, coverage = [json.loads(line) for line in out.splitlines()]
        self.assertEqual((len(found), coverage["looked_at"], coverage["skipped"]), (1, 1, {"seen twice": 1}))

    def test_only_work_in_the_folder_and_the_period_counts(self):
        self.call("ok")
        self.call("ok", cwd=self.folder / "deleted-worktree")
        self.call("ok", cwd=self.home / "code/app-two")
        self.call("ok", cwd=self.home / "elsewhere", started=self.folder)
        self.call("ok", at="2026-12-01T12:00:00.000Z")
        self.assertEqual(self.find()[0]["looked_at"], 2)

    def test_a_denied_call_is_not_a_failure(self):
        self.call("denied", error=True, toolDenialKind="user")
        coverage, found = self.find()
        self.assertEqual((found, coverage["skipped"]), ([], {"denied, so not a failure": 1}))

    def test_a_folder_without_records_is_an_error_and_not_zero(self):
        result = run("sessions.py", self.folder, *PERIOD, home=self.home)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No session records", result.stderr)

    def test_tokens_are_masked(self):
        self.call("Exit code 128\nfatal: cannot read https://me:hunter22@host/x ghp_abcdefghijklmnopqrstuvwx", error=True)
        self.assertNotRegex(json.dumps(self.find()[1]), "hunter22|ghp_")


if __name__ == "__main__":
    unittest.main()

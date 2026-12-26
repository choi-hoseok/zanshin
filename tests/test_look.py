import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOOK = Path(__file__).parents[1] / "skills/look/scripts/look.py"


class LookTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.ids = 0

    def call(self, file, command, output="", is_error=False, days_ago=0, id=None):
        self.ids += 1
        id = id or f"toolu_{self.ids}"
        at = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")
        blocks = [
            {"type": "tool_use", "id": id, "name": "Bash", "input": {"command": command}},
            {"type": "tool_result", "tool_use_id": id, "content": output, "is_error": is_error},
        ]
        path = self.root / file
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as out:
            for block in blocks:
                out.write(json.dumps({"timestamp": at, "message": {"content": [block]}}) + "\n")

    def look(self, *args):
        return subprocess.run([sys.executable, LOOK, *args, "--root", self.root], capture_output=True, text=True, env={**os.environ, "TZ": "UTC"})

    def row(self, output, name):
        return next((line.split()[:-1] for line in output.splitlines() if line.split()[-1:] == [name]), None)

    def test_scripts_group_by_file_across_sessions(self):
        for n in (1, 2, 3):
            self.call(f"-app/s{n}.jsonl", f"python3 -c \"print(open('/tmp/run-{n}/findings-r{n}.json').read()[:{n}], 'v{'x' * n}')\"")
        self.call("-app/s1.jsonl", "cat findings-r1.json")
        out = self.look("scan", "--project", "app").stdout
        self.assertEqual(self.row(out, "findings-rN.json"), ["3", "3", "3", "0"])

    def test_one_busy_session_is_not_a_finding(self):
        for _ in range(9):
            self.call("-app/s1.jsonl", "python3 -c \"open('a.json')\"")
            self.call("-app/s1/subagents/agent-1.jsonl", "python3 -c \"open('a.json')\"")
        self.assertIsNone(self.row(self.look("scan", "--project", "app").stdout, "a.json"))

    def test_resumed_transcripts_do_not_count_twice(self):
        for n in (1, 2, 3):
            self.call(f"-app/s{n}.jsonl", "git status", id="toolu_same")
        self.assertIn("1 commands, 1 sessions", self.look("scan", "--project", "app").stdout)

    def test_errors_group_across_sessions_and_show_silent_ones(self):
        for n, flagged in ((1, False), (2, False), (3, True)):
            self.call(f"-app/s{n}.jsonl", "grep -r x --include=*.ts", f"(eval):{n}: no matches found: --include=*.{'t' * n}s", flagged)
        out = self.look("scan", "--project", "app").stdout
        self.assertIn("3       3       2  no matches found: --include=*", out)

    def test_match_counts_per_day_and_hides_secrets(self):
        self.call("-app/s1.jsonl", "API_TOKEN=abcdef123456 deploy ghp_abcdefghijklmnopqrstuvwx https://me:hunter22@host/x")
        self.call("-app/s2.jsonl", "deploy", days_ago=2)
        out = self.look("match", "deploy", "--project", "app").stdout
        self.assertIn("2 commands, 2 sessions", out)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("20")]), 2)
        for secret in ("abcdef123456", "ghp_", "hunter22"):
            self.assertNotIn(secret, out)

    def test_other_projects_and_old_calls_stay_out(self):
        self.call("-app/s1.jsonl", "echo mine")
        self.call("-app/s1.jsonl", "echo mine", days_ago=40)
        self.call("-employer/s2.jsonl", "echo theirs")
        self.assertIn("1 commands", self.look("scan", "--project", "app").stdout)

    def test_reading_every_project_must_be_asked_for(self):
        self.call("-app/s1.jsonl", "echo hi")
        refused = self.look("scan")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("--all-projects", refused.stderr)

    def test_an_unreadable_format_fails_loudly(self):
        (self.root / "-app").mkdir()
        (self.root / "-app/s1.jsonl").write_text('{"kind": "new-format"}\n')
        self.assertNotEqual(self.look("scan", "--project", "app").returncode, 0)


if __name__ == "__main__":
    unittest.main()

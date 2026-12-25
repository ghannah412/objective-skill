"""Checks runner.py's guards and limits with a stand-in for claude.exe, so no usage is spent. Run: py tests/test_runner.py"""
import argparse
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "skills" / "objective"
sys.path.insert(0, str(ROOT))
import runner

# Behaves as the text of behave.txt in the project folder says, and records each start.
FAKE = r"""
import json, sys, time, pathlib
here = pathlib.Path.cwd()
with open(here / 'starts.txt', 'a') as f: f.write('x')
mode = (here / 'behave.txt').read_text()
progress = here / 'objectives' / 'demo' / 'progress.md'
def say(text, error=False, cost=0.5):
    print(json.dumps({'type': 'result', 'is_error': error, 'result': text, 'total_cost_usd': cost}))
if mode == 'progress': progress.write_text(progress.read_text() + 'step\n'); say('did a step')
if mode == 'finish': progress.write_text('State: finished: 3 of 3 PASS\n'); say('done')
if mode == 'ask': progress.write_text('State: needs-user: which colour?\n'); say('asked')
if mode == 'idle': say('nothing')
if mode == 'limit': say("You've hit your session limit", True, 0)
if mode == 'hang': time.sleep(120)
"""
PUNCH = "# Punch List: demo\nStatus: contract-approved\nContract-SHA256: {}\n\n## Contract\n- [ ] P1. a | verify: b | proof: c\n\n## Evaluation log\n"


class RunnerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name) / "project"
        self.dir = self.project / "objectives" / "demo"
        self.dir.mkdir(parents=True)
        self.punch, self.progress = self.dir / "punchlist.md", self.dir / "progress.md"
        self.punch.write_text(PUNCH.format(""), encoding="utf-8")
        self.punch.write_text(PUNCH.format(runner.contract_sha(self.punch)), encoding="utf-8")
        self.progress.write_text("State: working\n", encoding="utf-8")
        fake = Path(temp.name) / "fake.py"
        fake.write_text(FAKE, encoding="utf-8")
        self.alerts = []
        for name, value in dict(RUNS=Path(temp.name) / "runs", CLAUDE=[sys.executable, str(fake)], POLL_SECONDS=0.1,
                                alert=lambda *x: self.alerts.append(x)).items():
            self.addCleanup(setattr, runner, name, getattr(runner, name))
            setattr(runner, name, value)

    def enable(self, mode="progress", hours=1, usd=20):
        (self.project / "behave.txt").write_text(mode)
        runner.enable(argparse.Namespace(punchlist=str(self.punch), project=str(self.project), hours=hours, usd=usd))

    def starts(self):
        path = self.project / "starts.txt"
        return len(path.read_text()) if path.exists() else 0

    def assertStopped(self, words, starts):
        run = runner.load("demo")
        self.assertFalse(run["enabled"])
        self.assertIn(words, run["stopped"])
        self.assertEqual((len(self.alerts), self.starts()), (1, starts))

    def test_worker_runs_on_opus(self):
        command = runner.worker_command(dict(slug="demo", punchlist="p"), "later", 5)
        self.assertEqual(command[command.index("--model") + 1], "opus")

    def test_progress_keeps_going_and_counts_cost(self):
        self.enable()
        runner.tick()
        runner.tick()
        run = runner.load("demo")
        self.assertTrue(run["enabled"])
        self.assertEqual((run["spent_usd"], run["sessions"], run["idle"], self.alerts), (1.0, 2, 0, []))

    def test_unapproved_or_edited_contract_cannot_be_enabled(self):
        good = self.punch.read_text(encoding="utf-8")
        for bad in (good.replace("contract-approved", "awaiting-approval"), good.replace("P1. a", "P1. z")):
            self.punch.write_text(bad, encoding="utf-8")
            with self.assertRaises(SystemExit):
                self.enable()

    def test_contract_edited_and_restamped_later_stops_the_run(self):
        self.enable()
        self.punch.write_text(self.punch.read_text(encoding="utf-8").replace("P1. a", "P1. z"), encoding="utf-8")
        text = self.punch.read_text(encoding="utf-8")
        self.punch.write_text(text.replace(runner.load("demo")["sha"], runner.contract_sha(self.punch)), encoding="utf-8")
        runner.tick()
        self.assertStopped("not the one that was approved", 0)

    def test_finished_and_question_stop_with_one_alert(self):
        for mode, words in (("finish", "3 of 3"), ("ask", "which colour")):
            with self.subTest(mode):
                self.alerts.clear()
                (self.project / "starts.txt").unlink(missing_ok=True)
                self.progress.write_text("State: working\n")
                self.enable(mode)
                runner.tick()
                runner.tick()
                self.assertStopped(words, 1)

    def test_no_progress_three_times_stops(self):
        self.enable("idle")
        for _ in range(5):
            runner.tick()
        self.assertStopped("no progress in 3", 3)

    def test_usage_limit_is_waited_out(self):
        self.enable("limit")
        for _ in range(5):
            runner.tick()
        self.assertTrue(runner.load("demo")["enabled"])
        self.assertEqual((self.starts(), self.alerts), (5, []))

    def test_spending_limit(self):
        self.enable(usd=1.2)
        runner.tick()
        self.assertStopped("spending limit", 1)

    def test_time_limit_kills_the_worker_and_charges_its_allowance(self):
        self.enable("hang")
        runner.update("demo", deadline=str(runner.now() + timedelta(seconds=3)))
        runner.tick()
        self.assertStopped("time limit", 1)
        self.assertEqual(runner.load("demo")["spent_usd"], 5.0)
        self.assertIsNone(runner.load("demo")["worker"])

    def wait_for_worker(self):
        for _ in range(100):
            if runner.worker_alive(runner.load("demo")):
                return runner.load("demo")
            time.sleep(0.1)
        self.fail("worker did not start")

    def test_second_tick_starts_nothing_and_pause_stops_the_worker(self):
        self.enable("hang")
        first = threading.Thread(target=runner.tick)
        first.start()
        self.wait_for_worker()
        while not self.starts():
            time.sleep(0.05)
        runner.tick()
        self.assertEqual(self.starts(), 1)
        runner.pause("demo")
        first.join(20)
        self.assertFalse(first.is_alive())
        self.assertEqual((runner.load("demo")["enabled"], self.alerts), (False, []))

    def test_worker_left_by_a_dead_runner_blocks_a_second_copy(self):
        self.enable()
        orphan = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(orphan.kill)
        worker = {"pid": orphan.pid, "created": runner.process_created(orphan.pid), "until": str(runner.now() + timedelta(hours=1))}
        runner.update("demo", worker=worker)
        runner.tick()
        self.assertEqual(self.starts(), 0)
        runner.update("demo", worker={**worker, "until": str(runner.now())})
        runner.tick()
        self.assertIsNotNone(orphan.wait(10))
        self.assertEqual(self.starts(), 1)

    def test_continue_adds_to_the_limits(self):
        self.enable(usd=1.2)
        runner.tick()
        with self.assertRaises(SystemExit):
            runner.carry_on(argparse.Namespace(slug="demo", hours=0, usd=0))
        runner.carry_on(argparse.Namespace(slug="demo", hours=0, usd=5))
        self.assertAlmostEqual(runner.load("demo")["max_usd"], 6.2)

    def test_worker_may_not_change_its_run(self):
        done = subprocess.run([sys.executable, str(ROOT / "runner.py"), "continue", "demo"], capture_output=True, text=True,
                              env={**runner.os.environ, runner.WORKER_ENV: "demo"})
        self.assertIn("may not change its own run", done.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)

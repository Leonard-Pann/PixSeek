"""Concurrency limits, cancellation and profile separation."""
from contextlib import closing
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

from engine import BenchmarkCancelled, Tools, ToolError
from report import summaries
from scheduler import run_jobs
from suite import parser


class SchedulerTests(unittest.TestCase):
    def test_eight_workers_start_together_and_execute_each_case_once(self):
        barrier = threading.Barrier(8)
        lock = threading.Lock()
        active = 0
        peak = 0
        seen = []

        def task(job):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
                seen.append(job)
            if job < 8:
                barrier.wait(timeout=5)
            time.sleep(.005)
            with lock:
                active -= 1
            return job * 2

        stop = threading.Event()
        with closing(run_jobs(range(24), 8, task, stop)) as stream:
            results = dict(stream)
        self.assertEqual(peak, 8)
        self.assertEqual(sorted(seen), list(range(24)))
        self.assertEqual(results, {n: n * 2 for n in range(24)})

    def test_close_cancels_running_tasks_and_does_not_dispatch_the_queue(self):
        stop = threading.Event()
        barrier = threading.Barrier(8)
        seen = []
        lock = threading.Lock()

        def task(job):
            with lock:
                seen.append(job)
            barrier.wait(timeout=5)
            if job == 0:
                return 0
            stop.wait(timeout=5)
            raise BenchmarkCancelled()

        started = time.monotonic()
        with closing(run_jobs(range(100), 8, task, stop)) as stream:
            self.assertEqual(next(stream), (0, 0))
        self.assertTrue(stop.is_set())
        self.assertEqual(sorted(seen), list(range(8)))
        self.assertLess(time.monotonic() - started, 3)

    def test_sequential_preserves_order(self):
        stop = threading.Event()
        self.assertEqual(list(run_jobs(range(4), 1, lambda n: n * 2, stop)), [(n, n * 2) for n in range(4)])

    def test_workers_option_is_available_to_every_experiment(self):
        self.assertEqual(parser(None).parse_args(["--workers", "8"]).workers, 8)


class NativeCancellationTests(unittest.TestCase):
    def test_cancel_kills_only_the_child_started_by_this_tool(self):
        stop = threading.Event()
        tools = Tools(stop_event=stop)
        tools.paths["python-test"] = sys.executable
        processes = []
        original_popen = subprocess.Popen

        def track(*args, **kwargs):
            process = original_popen(*args, **kwargs)
            processes.append(process)
            return process

        with patch("engine.subprocess.Popen", side_effect=track):
            timer = threading.Timer(.3, stop.set)
            timer.start()
            started = time.monotonic()
            try:
                with self.assertRaises(BenchmarkCancelled):
                    tools.run("python-test", ["-c", "import time; time.sleep(30)"])
            finally:
                timer.cancel()
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(len(processes), 1)
        self.assertIsNotNone(processes[0].poll())

    def test_watchdog_still_applies_with_cooperative_cancellation(self):
        tools = Tools(stop_event=threading.Event())
        tools.paths["python-test"] = sys.executable
        tools.timeout = .2
        with self.assertRaisesRegex(ToolError, "process timeout"):
            tools.run("python-test", ["-c", "import time; time.sleep(30)"])
        self.assertTrue(tools.commands[-1]["timed_out"])


class ProfileTests(unittest.TestCase):
    def test_reports_never_average_sequential_and_parallel_timings_together(self):
        common = {"experiment": "initial_quality", "value": 1, "codec": "jxl", "mode": "quality", "size_group": "small",
                  "converged": True, "search_quality_reached": True, "final_quality_reached": True,
                  "final_quality_rejected": False, "attempt_count": 3, "budget_exceeded": False,
                  "status": "ok", "primary_candidate_ssimulacra2": 80, "image": "a", "input_bytes": 100,
                  "output_bytes": 50, "gain_bytes": 50, "gain_percent": 50, "selected_original": False,
                  "output_ssimulacra2": 80}
        records = [{**common, "workers": 1, "total_seconds": 1}, {**common, "workers": 8, "total_seconds": 8}]
        total_rows = [r for r in summaries(records) if r["size_group"] == "all"]
        self.assertEqual({r["workers"]: r["mean_seconds"] for r in total_rows}, {1: 1, 8: 8})


if __name__ == "__main__":
    unittest.main(verbosity=2)

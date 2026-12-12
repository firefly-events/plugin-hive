from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hive.lib.kickoff_progress import (
    current_run_id,
    is_phase_done,
    mark_phase_done,
    phase_result,
    read_progress,
)
from hive.lib.question_gateway import HeadlessConfig, _write_yaml, ask_or_emit, find_envelope_for_phase


class KickoffProgressTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / ".pHive" / "kickoff" / "progress.yaml"

    def test_run_id_comes_from_hive_run_id_and_blank_means_none(self) -> None:
        self.assertEqual(current_run_id({"HIVE_RUN_ID": "run-1"}), "run-1")
        self.assertIsNone(current_run_id({"HIVE_RUN_ID": "  "}))
        self.assertIsNone(current_run_id({}))

    def test_a_marked_phase_is_done_for_the_same_run_only(self) -> None:
        self.assertFalse(is_phase_done("1a", run_id="run-1", progress_path=self.path))
        self.assertTrue(mark_phase_done("1a", run_id="run-1", progress_path=self.path))
        self.assertTrue(is_phase_done("1a", run_id="run-1", progress_path=self.path))
        self.assertFalse(is_phase_done("1b", run_id="run-1", progress_path=self.path))
        self.assertFalse(is_phase_done("1a", run_id="run-2", progress_path=self.path), "a new run is a real re-kickoff")

    def test_a_new_run_replaces_the_previous_runs_record(self) -> None:
        mark_phase_done("1a", run_id="run-1", progress_path=self.path)
        mark_phase_done("1b", run_id="run-1", progress_path=self.path)
        mark_phase_done("project-classification", run_id="run-2", progress_path=self.path)
        self.assertEqual(
            read_progress("run-2", self.path),
            {"run_id": "run-2", "completed_phases": ["project-classification"], "results": {}},
        )
        self.assertIsNone(read_progress("run-1", self.path))

    def test_marking_twice_is_idempotent_and_keeps_order(self) -> None:
        for phase in ["1a", "project-classification", "1a", "1b"]:
            mark_phase_done(phase, run_id="run-1", progress_path=self.path)
        self.assertEqual(read_progress("run-1", self.path)["completed_phases"], ["1a", "project-classification", "1b"])

    def test_a_phase_result_is_stored_per_run(self) -> None:
        mark_phase_done("scenario-detect", "brownfield", run_id="run-1", progress_path=self.path)
        self.assertEqual(phase_result("scenario-detect", run_id="run-1", progress_path=self.path), "brownfield")
        self.assertIsNone(phase_result("scenario-detect", run_id="run-2", progress_path=self.path))

    def test_without_a_run_id_nothing_is_recorded_or_skipped(self) -> None:
        self.assertFalse(mark_phase_done("1a", run_id="", progress_path=self.path))
        self.assertFalse(self.path.exists())
        self.assertFalse(is_phase_done("1a", run_id="", progress_path=self.path))

    def test_scripted_redispatch_loop_reaches_2b_ii(self) -> None:
        """The PANT-2120 loop, replayed: an orchestrator answers each envelope
        and re-dispatches kickoff from step 1. With the progress guard, each
        restart skips finished phases and the run reaches 2b-ii; without it
        (no run id) the first phase is asked again."""
        questions_dir = Path(self.tmp.name) / "questions"
        cfg = HeadlessConfig(answer_deadline_seconds=1800, deadline_expired_action="re-emit")
        phases = ["1a", "project-classification", "1b", "2b-ii"]

        def kickoff_invocation(run_id: str) -> str | None:
            """One kickoff process: walks the phases from the top, parks on the first unanswered one."""
            for phase in phases:
                if is_phase_done(phase, run_id=run_id, progress_path=self.path):
                    continue
                result = ask_or_emit("kickoff", phase, [{"qid": "q", "text": phase, "kind": "free-text", "options": None, "required": True}], base_dir=questions_dir, config=cfg)
                if not result["resolved"]:
                    return phase
                # answers persisted to their real destination here, then:
                mark_phase_done(phase, run_id=run_id, progress_path=self.path)
            return None

        def answer(phase: str) -> None:
            env, path = find_envelope_for_phase("kickoff", phase, base_dir=questions_dir)
            env["questions"][0]["answer"] = "ok"
            env["status"] = "answered"
            _write_yaml(path, env)

        parked = []
        phase = kickoff_invocation("run-1")
        while phase is not None and len(parked) < 10:
            parked.append(phase)
            answer(phase)
            phase = kickoff_invocation("run-1")
        self.assertEqual(parked, phases, "one park per phase, in order, ending at 2b-ii")

        # A later re-kickoff (new run id) starts over, so preservation prompts still fire.
        self.assertEqual(kickoff_invocation("run-2"), "1a")


if __name__ == "__main__":
    unittest.main()

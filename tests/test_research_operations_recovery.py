from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import research_operations_recovery as r

NOW = datetime(2026, 12, 18, 1, tzinfo=timezone.utc)
ROOT = Path(".")
SHA = "a" * 40


def run(id=2, conclusion="timed_out", event="schedule", hours=1, status="completed", attempt=1):
    return {"id": id, "conclusion": conclusion, "event": event, "status": status,
            "created_at": (NOW-timedelta(hours=hours, minutes=10)).isoformat(),
            "updated_at": (NOW-timedelta(hours=hours)).isoformat(),
            "head_sha": SHA, "run_attempt": attempt,
            "head_branch": "main", "head_repository": {"full_name": r.REPO}}


def clean_comparison():
    return {"baseline_sha": SHA, "protected_paths_unchanged": True, "protected_difference_count": 0}


class RecoveryTests(unittest.TestCase):
    def assess(self, rows, valid=True, baseline=True):
        with patch.object(r, "pair_evidence", return_value=valid), patch.object(
                r, "compare_protected", return_value={**clean_comparison(), "protected_paths_unchanged": baseline}):
            return r.assess(ROOT, rows, {}, NOW)

    def test_one_routine_timeout_after_success_is_eligible(self):
        p = self.assess([run(), run(1, "success", hours=25)])
        self.assertEqual(p["decision"], "ELIGIBLE_SINGLE_DIAGNOSTIC_DISPATCH")
        self.assertEqual(p["candidate_run_id"], 2)

    def test_nontransient_and_repeated_failures_do_not_retry(self):
        for latest, previous in [(run(conclusion="failure"), run(1, "success")),
                                 (run(attempt=2), run(1, "success")),
                                 (run(event="push"), run(1, "success")),
                                 (run(), run(1, "timed_out")),
                                 (run(hours=25), run(1, "success", hours=50))]:
            self.assertEqual(self.assess([latest, previous])["decision"], "NO_DISPATCH")

    def test_cooldown_and_active_runs_suppress_dispatch(self):
        attempts = [run(), run(1, "success", event="workflow_dispatch", hours=3)]
        self.assertIn("DISPATCH_COOLDOWN_24H", self.assess(attempts)["reasons"])
        attempts = [run(), run(1, "success", hours=25), run(3, None, status="in_progress", hours=30)]
        self.assertIn("ACTIVE_RUN_PRESENT", self.assess(attempts)["reasons"])

    def test_unknown_evidence_and_protected_drift_stop_dispatch(self):
        rows = [run(), run(1, "success", hours=25)]
        self.assertEqual(self.assess(rows, valid=False)["decision"], "NO_DISPATCH")
        self.assertIn("PROTECTED_BASELINE_CHANGED", self.assess(rows, baseline=False)["reasons"])

    def test_success_requires_evidence_and_baseline(self):
        rows = [run(3, "success", event="workflow_dispatch"), run(2, hours=3)]
        self.assertEqual(self.assess(rows)["verification"], "OPERATION_AND_CURRENT_DIAGNOSTIC_VERIFIED")
        self.assertEqual(self.assess(rows, valid=False)["verification"], "SUCCESS_WITH_UNVERIFIED_DIAGNOSTIC")
        self.assertEqual(self.assess(rows, baseline=False)["verification"], "BASELINE_CHANGED_ATTRIBUTION_UNCONFIRMED")
        self.assertEqual(self.assess([run(3, "failure", event="workflow_dispatch"), run(2, hours=3)])["verification"],
                         "RECOVERY_RUN_NOT_SUCCESSFUL")
        self.assertEqual(self.assess([run(3, None, event="workflow_dispatch", status="in_progress"), run(2, hours=3)])["verification"],
                         "AWAITING_RECOVERY_RUN")
        self.assertEqual(self.assess(rows)["decision"], "NO_DISPATCH")

    def test_history_rejects_fork_pr_and_invalid_metadata(self):
        main = run()
        fork = {**run(4), "head_repository": {"full_name": "fork/repo"}}
        pr = run(3, event="pull_request")
        with patch.object(r, "api", return_value={"workflow_runs": [fork, pr, main]}):
            self.assertEqual(r.history(r.REPO, NOW), [main])
        with patch.object(r, "api", return_value={"workflow_runs": [{**main, "head_sha": "forged"}]}):
            with self.assertRaises(ValueError):
                r.history(r.REPO, NOW)
        with patch.object(r, "api", return_value={"workflow_runs": [run(i, hours=1) for i in range(1,101)]}):
            with self.assertRaises(ValueError):
                r.history(r.REPO, NOW)

    def test_classification_does_not_turn_safety_stop_into_failure(self):
        worker = {"operation":{"status":"SUCCESS"}, "safety":"BLOCKED_MISSING_PREFROZEN_701",
                  "artifact":{"status":"STALE_SAFETY_HELD"}}
        self.assertEqual(r.classify(worker), ["IRRECOVERABLE_ORIGINAL_PRE_FREEZE",
                                              "ARTIFACT_NOT_CURRENT_OR_SAFETY_HELD"])

    def test_git_comparison_catches_protected_changes_but_not_qa_report(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def git(*args):
                return subprocess.check_output(["git", "-C", d, *args], stderr=subprocess.DEVNULL)
            git("init"); git("config", "user.email", "test@example.com"); git("config", "user.name", "test")
            out = root/"loto7_agent_output"; out.mkdir()
            (root/"loto7.csv").write_text("original")
            (out/"research_data_quality_auto_report.json").write_text("{}")
            git("add", "."); git("commit", "-m", "base")
            base = git("rev-parse","HEAD").decode().strip()
            (out/"research_data_quality_auto_report.json").write_text('{"checked":true}')
            git("add", "."); git("commit", "-m", "qa")
            self.assertTrue(r.compare_protected(root, base)["protected_paths_unchanged"])
            (out/"predictions.csv").write_text("protected")
            git("add", "."); git("commit", "-m", "production")
            self.assertFalse(r.compare_protected(root, base)["protected_paths_unchanged"])
            (root/"loto7.csv").write_text("dirty")
            with self.assertRaises(ValueError):
                r.compare_protected(root, base)

    def test_strict_pair_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); out = root/"loto7_agent_output"; out.mkdir()
            (root/"loto7.csv").write_text("trusted")
            (root/"pair_context_v2.py").write_text("implementation")
            source = out/"source_validation.json"
            source.write_text(json.dumps({"latest":{"round":707,"date":"2026-12-11"}}))
            digest = r.sha_file(root/"loto7.csv")
            pair = {"history_draws":707,"data_sha256":digest,"latest_draw_date":"2026-12-11",
                    "implementation_sha256":r.sha_file(root/"pair_context_v2.py"),
                    "historical_selection_only":True,"int64_corrupted_cooccurrence_cells":0,
                    **dict.fromkeys(("prospective_edge_confirmed","production_changed","future_oos_changed","promotion_authorized"),False),
                    "numerical_verification":{"status":"pass","matrix_cells_checked":1369,
                    "independent_method":"pairwise_boolean_intersection_counts","automatic_model_promotion_authorized":False,
                    **dict.fromkeys(("diagonal_marginals_verified","symmetry_verified","int64_cast_before_matrix_product",
                                     "fail_closed_on_any_mismatch","historical_only"),True)}}
            path = root/r.PAIR_PATH; path.write_text(json.dumps(pair))
            h = {"source_trusted":True,"latest_source_round":707,"draw_sha256":digest,
                 "source_sha256":r.sha_file(source),**dict.fromkeys(r.AUTHORITY,False),
                 "workers":{"pair_context":{"safety":"RESEARCH_ONLY","artifact":{"status":"CURRENT"},
                                            "science":{"status":"HISTORICAL_ONLY"}}}}
            self.assertTrue(r.pair_evidence(root,h))
            pair["future_oos_changed"]=True; path.write_text(json.dumps(pair))
            self.assertFalse(r.pair_evidence(root,h))

    def test_dispatch_rechecks_and_uses_only_fixed_target(self):
        env = {"GITHUB_REPOSITORY": r.REPO,"GITHUB_REF":"refs/heads/main",
               "GITHUB_EVENT_NAME":"schedule","GITHUB_WORKFLOW_REF":r.QUALITY_WORKFLOW_REF}
        plan = {"decision":"ELIGIBLE_SINGLE_DIAGNOSTIC_DISPATCH","candidate_run_id":2}
        with patch.dict("os.environ",{},clear=True), patch.object(r.subprocess,"run") as invoke:
            with self.assertRaises(ValueError):
                r.execute(ROOT,r.REPO,dict(plan))
            invoke.assert_not_called()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); out=root/"loto7_agent_output"; out.mkdir()
            (out/"research_data_quality_auto_report.json").write_text(json.dumps({
                "requested_recovery_workflow":None,"new_optimizer_trials":0,
                **dict.fromkeys(("auto_corrected_lottery_numbers","production_or_champion_modified",
                                 "registered_future_oos_modified"),False)}))
            with patch.dict("os.environ",env,clear=True), patch.object(r,"collect",return_value={}), patch.object(
                    r,"fetch_runs",return_value={}), patch.object(r,"audit",return_value=dict(plan)), patch.object(
                    r,"git",return_value=SHA.encode()), patch.object(r,"api",return_value={"object":{"sha":SHA}}), patch.object(
                    r.subprocess,"run") as invoke:
                report=dict(plan)
                r.execute(root,r.REPO,report)
                invoke.assert_called_once_with(["gh","workflow","run",r.TARGET,"--repo",r.REPO,"--ref","main","-f","recovery_run_id=2"],
                                               check=True,timeout=45,capture_output=True)
                self.assertEqual(report["dispatch"],"REQUEST_ACCEPTED_NOT_YET_VERIFIED")
                invoke.reset_mock()
                with patch.object(r,"api",return_value={"object":{"sha":"b"*40}}):
                    r.execute(root,r.REPO,report)
                    invoke.assert_not_called()
                    self.assertEqual(report["dispatch"],"SUPPRESSED_MAIN_ADVANCED")

    def test_workflow_privilege_boundaries(self):
        repo = Path(__file__).resolve().parents[1]
        monitor=(repo/".github/workflows/research_health_monitor.yml").read_text()
        quality=(repo/".github/workflows/research_data_quality_auto.yml").read_text()
        self.assertNotIn("actions: write",monitor)
        self.assertNotIn("--dispatch",monitor)
        self.assertIn("recovery_audit.json",monitor)
        self.assertIn("github.event_name != 'pull_request' && github.ref == 'refs/heads/main'",quality)
        self.assertIn("research_operations_recovery.py --repo-root . --dispatch",quality)
        self.assertIn("dispatch_audit.json",quality)


if __name__ == "__main__":
    unittest.main()

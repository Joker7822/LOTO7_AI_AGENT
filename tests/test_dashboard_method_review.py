import csv
import json
from pathlib import Path
import unittest
import dashboard_method_review as review

OUT = Path(__file__).resolve().parents[1]/"loto7_agent_output"


class MethodTests(unittest.TestCase):
    def setUp(self):
        self.state=json.loads((OUT/"future_holdout_state.json").read_bytes())
        self.champion=json.loads((OUT/"model_champion.json").read_bytes())["model_version"]
        def read(name):
            with (OUT/name).open(encoding="utf-8-sig") as f:
                return list(csv.DictReader(f))
        self.rows=read("future_holdout_results.csv")
        self.refs=read("future_holdout_matched_ensemble_results.csv")

    def calculate(self):
        return review.compare(self.state,self.champion,self.rows,self.refs,self.state["graded_rounds"][-1])

    def test_actual(self):
        result=self.calculate()
        self.assertEqual(len(result["history"]),self.state["trusted_draws"])
        self.assertNotIn(700,[x["round"] for x in result["history"]])
        self.assertFalse(result["automatic_stop"] or result["automatic_promotion"])

    def test_drift(self):
        for key,value in [("frozen_at_jst","2099-01-01T00:00:00+09:00"),("round","0"),
                          ("delta_vs_random","nan"),("champion_version","changed"),("holdout_score","5.12")]:
            with self.subTest(key=key):
                old=self.rows[0][key]
                self.rows[0][key]=value
                with self.assertRaises(ValueError):
                    self.calculate()
                self.rows[0][key]=old

    def test_reference_swap(self):
        self.refs.reverse()
        with self.assertRaises(ValueError):
            self.calculate()

    def test_fixed_horizon(self):
        self.assertEqual(review.decision(25,False,True,[1]),"diagnostic_only")
        self.assertEqual(review.decision(25,True,True,[1]),"collecting")
        self.assertEqual(review.decision(26,False,True,[1]),"stop_review")
        self.assertEqual(review.decision(26,True,True,[-1]),"stop_review")
        self.assertEqual(review.decision(26,True,False,[1]),"stop_review")
        self.assertEqual(review.decision(26,True,True,[1]),"human_review")


class WorkloadTests(unittest.TestCase):
    def test_pair_counts(self):
        a = [set(range(7)) for _ in range(24)]
        b = [set(range(1,8)) for _ in range(24)]
        self.assertEqual(review.overlap([a,a,b]), dict(common_total=456,identical_pairs=24,pairs=72))
        with self.assertRaises(ValueError):
            review.overlap([a,a,b[:-1]])

    def test_no_cross_history_gain(self):
        entry = dict(candidate_attempts=50, candidates_evaluated=40, duplicate_skips=10,
                     last_generation=100, evaluation_data_sha256="a", best_historical_fitness=.02,
                     snapshot={"recent_candidate_memory":{"scope":"same"}})
        prev = dict(entry, last_generation=50, best_historical_fitness=.01)
        self.assertAlmostEqual(review.cost(entry,prev)["gain_per_1000"],.25)
        self.assertIsNone(review.cost(entry,dict(prev,evaluation_data_sha256="b"))["gain_per_1000"])
        with self.assertRaises(ValueError):
            review.cost(dict(entry,duplicate_skips=9),prev)

    def test_actual_replay_when_current(self):
        path = OUT/"recursive_self_evolution_state.json"
        if not path.exists():
            self.skipTest("fixture predates recursive research")
        state = json.loads(path.read_bytes())
        import hashlib
        digest = hashlib.sha256((OUT.parent/"loto7.csv").read_bytes()).hexdigest()
        if (state.get("evaluation_data_sha256") != digest or not state.get("independent_source_verified")
                or not state.get("recent_candidate_memory")):
            self.skipTest("no current verified checkpoint")
        import recursive_self_evolution_runtime as runtime
        x, _ = runtime.history(OUT.parent)
        if (state["recent_candidate_memory"]["scope"] != runtime.evaluation_scope(x,digest)
                or len(state["hall_of_fame"]) < 3):
            # A code rollout may precede the next signed-off research checkpoint.
            with self.assertRaises(ValueError):
                review.recursive_review(OUT,state["recorded_rounds"])
            return
        data = review.recursive_review(OUT,state["recorded_rounds"])
        self.assertTrue(data["historical_only"])
        self.assertEqual(data["pairs"],72)
        self.assertLessEqual(data["common_total"],504)
        self.assertNotIn("expression",json.dumps(data))
        with self.assertRaises(ValueError):
            review.recursive_review(OUT,state["recorded_rounds"]+1)

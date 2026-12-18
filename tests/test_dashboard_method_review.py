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

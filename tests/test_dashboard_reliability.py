import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import dashboard_reliability as d

NOW = datetime(2026,12,18,tzinfo=timezone.utc)


def row(i, result, **changes):
    end = NOW - timedelta(hours=10-i)
    return dict({"id":i, "created_at":(end-timedelta(minutes=5)).isoformat(),
                 "updated_at":end.isoformat(),"head_branch":"main","event":"schedule",
                 "head_repository":{"full_name":d.REPO},"run_attempt":1,
                 "status":"completed","conclusion":result}, **changes)


class History(unittest.TestCase):
    def test_runs_and_incidents(self):
        rows=[row(i+1,c) for i,c in enumerate(["failure","failure","success","cancelled","timed_out","skipped"])]
        h=d.summarize("always_on",reversed(rows),NOW)
        self.assertEqual([h[k] for k in ("failed","evaluated","excluded","incidents","mttr","mtbf")],
                         [3,4,2,2,7200,7200])
        self.assertTrue(h["unresolved"])
        self.assertEqual(h["history"][1]["restored"],3)

    def test_overlap_does_not_resolve(self):
        h=d.summarize("advanced_lab",[row(1,"failure"),row(2,"success",created_at=(NOW-timedelta(hours=10)).isoformat())],NOW)
        self.assertTrue(h["unresolved"])
        self.assertIsNone(h["mttr"])

    def test_attribution(self):
        auto=row(2,"success",event="workflow_dispatch",actor={"login":"github-actions[bot]"},display_title="Pair recovery from 1")
        for diff, count in [({},1),({"actor":{"login":"human"}},0),({"run_attempt":2},0),({"display_title":"Pair recovery from 99"},0)]:
            h=d.summarize("pair_context",[row(1,"timed_out"),{**auto,**diff}],NOW)
            self.assertEqual(h["automatic"],count)
            self.assertEqual(h["succeeded"],count)

    def test_filter_and_empty(self):
        h=d.summarize("advanced_lab",[row(1,"failure",event="pull_request"),row(2,"failure",head_branch="dev"),
                                      row(3,"failure",head_repository={"full_name":"fork/x"})],NOW)
        self.assertEqual(h["evaluated"],0)
        self.assertIsNone(h["mtbf"])

    def test_incomplete(self):
        with patch.object(d.subprocess,"check_output",return_value='{"total_count":2,"workflow_runs":[]}'):
            self.assertEqual(d.collect_history(NOW),dict.fromkeys(d.WORKERS))

    def test_previous_week(self):
        h=d.summarize("advanced_lab",[row(-200,"failure",id=1),row(2,"success"),row(3,"failure")],NOW)
        self.assertEqual((h["previous"],h["recent"]),(1,1))

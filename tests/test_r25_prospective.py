from datetime import datetime
import json
from pathlib import Path

import pytest

from research import r25_prospective as r


def test_registered_code_identity():
    reg = r.registration(Path("."))
    assert (reg["first_target"],reg["last_target"]) == (708,733)
    assert reg["candidate_champion_weight"] == 25


def test_freeze_commitment_and_grade(tmp_path, monkeypatch):
    history = [{"回別":f"第{i}回"} for i in range(1,708)]
    reg = {"fixed": True}
    tickets = {a:[list(range(i,i+7)) for i in range(1,36,7)] for a in r.ARMS}
    monkeypatch.setattr(r,"portfolios",lambda h:tickets)
    src={"sources":{"official_schedule":{"round":708,"date":"2026-12-18"}}}
    at=lambda hour:datetime(2026,12,18,hour,tzinfo=r.JST)
    assert r.freeze(history,src,"a"*64,tmp_path,reg,at(12))=="outside_verified_predraw_window"
    assert r.freeze(history,src,"a"*64,tmp_path,reg,at(17))=="outside_verified_predraw_window"
    assert r.freeze(history,src,"a"*64,tmp_path,reg,at(13))=="frozen_commitment"
    path=tmp_path/"freeze_708.json"
    before=path.read_bytes()
    assert "tickets" not in json.loads(before)
    assert r.freeze(history,src,"a"*64,tmp_path,reg,at(14))=="already_frozen"
    assert path.read_bytes()==before
    frozen,graded=r.validate_archive(tmp_path,reg)
    actual={"回別":"第708回","抽せん日":"2026-12-18","本数字":"01 02 03 04 05 06 07",
            "ボーナス数字":"36 37","1等当選金額":"100,000円"}
    assert r.grade(history+[actual],tmp_path,reg,frozen,graded)=="graded_current_target"
    f,g=r.validate_archive(tmp_path,reg)
    assert g[708]["payouts"]=={"R100":100000,"R25":100000}
    assert r.summary(f,g)["complete_cohort"] is False
    assert r.summary(f,g)["authorizes_promotion"] is False
    assert r.grade(history+[actual],tmp_path,reg,f,g)=="no_current_ungraded_freeze"
    obj=json.loads(before)
    obj["target"]=709
    path.write_text(json.dumps(obj))
    with pytest.raises(ValueError,match="hash mismatch"):
        r.validate_archive(tmp_path,reg)


def test_no_historical_backfill_or_wrong_schedule(tmp_path):
    history=[{}]*707
    reg={}
    now=datetime(2026,12,18,13,tzinfo=r.JST)
    assert r.freeze(history[:-1],{},"x",tmp_path,reg,now)=="outside_fixed_cohort"
    assert r.freeze(history,{"sources":{"official_schedule":{"round":709,"date":"2026-12-18"}}},
                    "x",tmp_path,reg,now)=="outside_verified_predraw_window"
    assert not list(tmp_path.iterdir())


def test_late_recovery_checks_keep_deadline_and_separate_production():
    workflow = Path(".github/workflows/r25_prospective_oos.yml").read_text()
    watchdog = Path(".github/workflows/friday_production_publication_watchdog.yml").read_text()
    assert 'cron: "5 4-7 * * 5"' in workflow
    assert 'cron: "35,50 7 * * 5"' in workflow
    assert "production_publication_deadline.py --before-push" in workflow
    assert workflow.index("production_publication_deadline.py --before-push") < workflow.index("timeout 30 git push")
    assert 'group: r25-independent-prospective' in workflow
    assert '      - "R25 Independent Prospective OOS"' in watchdog
    assert 'cron: "0,15,30,45 4-7 * * 5"' in watchdog
    assert 'cron: "1 8 * * 5"' in watchdog
    assert "NEEDS_PUBLICATION" in watchdog
    assert "SKIPPED_OUTSIDE_WINDOW" in watchdog

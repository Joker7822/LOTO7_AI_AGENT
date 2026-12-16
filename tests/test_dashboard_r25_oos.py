from datetime import datetime
from pathlib import Path
import json

import dashboard_r25_oos as d


def source(latest=707):
    return {"status":"ok","verification":"verified_two_result_sources","latest":{"round":latest},
            "sources":{"official_schedule":{"round":708,"date":"2026-12-18"}}}


def test_missing_registration_does_not_invent_progress(tmp_path):
    result, hashes = d.project(tmp_path, source(), datetime(2026,12,16,15,tzinfo=d.JST))
    assert result["status"] == "not_registered"
    assert not hashes and "graded" not in result


def test_projection_covers_deadline_and_invalid_registration(tmp_path, monkeypatch):
    folder=tmp_path/"research/r25_oos"
    folder.mkdir(parents=True)
    (folder/"registration.json").write_text("{}")
    monkeypatch.setattr(d,"registration",lambda root:{})
    monkeypatch.setattr(d,"validate_archive",lambda folder,reg: ({},{}))
    result,hashes=d.project(tmp_path,source(),datetime(2026,12,18,16,59,tzinfo=d.JST))
    assert result["status"]=="awaiting_first_freeze"
    assert result["arms"]["R25"]["roi"] is None
    assert len(hashes)==1
    result,_=d.project(tmp_path,source(),datetime(2026,12,18,17,tzinfo=d.JST))
    assert result["status"]=="attention"
    assert result["missed_freeze_targets"]==[708]
    def invalid(root):
        raise ValueError("invalid")
    monkeypatch.setattr(d,"registration",invalid)
    result,hashes=d.project(tmp_path,source(),datetime(2026,12,18,17,tzinfo=d.JST))
    assert result["status"]=="invalid_or_unverified"
    assert result["registration_integrity"] is False and not hashes


def test_same_set_aggregation_and_privacy(tmp_path,monkeypatch):
    folder=tmp_path/"research/r25_oos"
    folder.mkdir(parents=True)
    (folder/"registration.json").write_text("{}")
    monkeypatch.setattr(d,"registration",lambda root:{})
    monkeypatch.setattr(d,"validate_archive",lambda folder,reg: (
        {708:{},709:{},710:{}},
        {708:{"payouts":{"R100":0,"R25":1500},"tickets":"SECRET"},
         709:{"payouts":{"R100":999,"R25":None}}}))
    result,_=d.project(tmp_path,source(710),datetime(2026,12,30,15,tzinfo=d.JST))
    assert result["graded"]==2 and result["complete_grades"]==1
    assert result["ungraded_targets"]==[710]
    assert result["incomplete_payout_targets"]==[709]
    assert result["arms"]["R100"]["payout_yen"]==0
    assert result["arms"]["R25"]["roi"]==1
    assert result["authorizes_promotion"] is False
    assert "SECRET" not in json.dumps(result) and "tickets" not in result

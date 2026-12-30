from pathlib import Path
import shutil

import pytest

import audit_ledger as ledger
import prediction_report as report


def test_refresh_preserves_audited_ledger_and_uses_current_reconciliation(tmp_path):
    source = tmp_path / "loto7.csv"
    out = tmp_path / "results"
    out.mkdir()
    shutil.copyfile("loto7.csv", source)
    for name in ("predictions.csv", "actual_results.csv", "prediction_corrections.csv"):
        original = Path("loto7_agent_output") / name
        if original.is_file():
            shutil.copyfile(original, out / name)
    preds, actuals, corrections = (out / name for name in
                                  ("predictions.csv", "actual_results.csv", "prediction_corrections.csv"))
    rows = ledger.reconcile(preds, actuals, out / "reconciliation.csv", corrections)
    target = out / "prediction_results.txt"
    target.write_text("base report", encoding="utf-8")
    inputs = {p: p.read_bytes() for p in tmp_path.rglob("*.csv")}
    expected = report.render_results(preds, actuals, rows, corrections, history=ledger.read_csv(source))
    report.refresh(source, out)
    current = target.read_text(encoding="utf-8")
    # Ignore only the generation timestamp, which may tick between renders.
    assert current.splitlines()[2:] == expected.splitlines()[2:]
    for title in ("正式予測の当選率", "全5口落選の内訳", "除外2数字の検証", "配置の研究"):
        assert f"【{title}】" in current
    assert {p: p.read_bytes() for p in tmp_path.rglob("*.csv")} == inputs
    assert set(out.iterdir()) == {p for p in inputs if p.parent == out} | {target}


def test_missing_reconciliation_preserves_previous_report(tmp_path):
    prior = tmp_path / "prediction_results.txt"
    prior.write_text("unchanged", encoding="utf-8")
    (tmp_path / "actual_results.csv").touch()
    with pytest.raises(FileNotFoundError, match="reconciliation.csv"):
        report.refresh(Path("loto7.csv"), tmp_path)
    assert prior.read_text(encoding="utf-8") == "unchanged"


def test_audit_workflows_refresh_after_ledger():
    callers = set()
    for workflow in Path(".github/workflows").glob("*.yml"):
        lines = workflow.read_text(encoding="utf-8").splitlines()
        for index, command in enumerate(lines):
            if not command.strip().startswith("python audit_ledger.py "):
                continue
            callers.add(workflow.stem)
            while lines[index].rstrip().endswith("\\"):
                index += 1
            assert lines[index+1].strip() == (
                "python prediction_report.py --loto-csv loto7.csv --out-dir loto7_agent_output")
    assert {"weekly_production_publisher", "weekly_production_fallback", "publish_production_now",
            "friday_result_check_watchdog", "continuous_loto7_v4"} <= callers

"""Read-only Plan A monitoring shared by the production report and public snapshot."""
from __future__ import annotations

import csv
from math import comb
from pathlib import Path

import audit_ledger as ledger
import bonus_pair_comparison as plan
from first_prize_research import checked_source, load_json, numbers, sha_bytes
from production_pair_evidence import FIRST_TARGET, VERSION, ROI_COOCCURRENCE_VERSION
from production_publication_status import round_no, stamp
from public_issued_prediction import forecast_group

SCHEMA = "production-exclusion-v1"
# Draw-level probabilities for 0, 1 and 2 main numbers in a uniformly chosen pair.
RANDOM = tuple(comb(7, m)*comb(30, 2-m)/comb(37, 2) for m in range(3))
BAD_EVIDENCE = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
                RuntimeError, OverflowError, csv.Error)


def _issued(out, active, target, prefix):
    group = forecast_group(active, target, required=True)
    model = group[0]["model_version"]
    if not model.endswith(f"+{VERSION}+{ROI_COOCCURRENCE_VERSION}"):
        raise ValueError("not Plan A")
    if any(r["data_sha256"] != prefix for r in group):
        raise ValueError("draw history does not match the issued prefix")
    if target <= plan.END:
        # Do not rebuild a missing comparison archive or admit a substitute.
        plan.verified_baskets(target, load_json(plan._path(out, target)), group)
    else:
        # Only the original paired study ends at 734. Keep tracking the same
        # approved model from the canonical issue events after that date.
        when = stamp(group[0]["prediction_created_at_jst"])
        plan.verify_issue_events(target, group, when, prefix)
    return group


def _evaluate(out, loto_csv):
    history, _, digest = checked_source(loto_csv, out/"source_validation.json")
    raw = loto_csv.read_bytes()
    if sha_bytes(raw) != digest:
        raise ValueError("history changed during projection")
    lines = raw.splitlines(keepends=True)
    latest = len(history)
    if latest < FIRST_TARGET-1 or len(lines) != latest+1:
        raise ValueError("invalid or insufficient history")
    paths = [out/name for name in ("predictions.csv", "prediction_corrections.csv", "actual_results.csv")]
    for path, fields in zip(paths, (ledger.PRED_FIELDS, ledger.CORRECTION_FIELDS, ledger.ACTUAL_FIELDS)):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            header = next(csv.reader(stream), [])
        if not set(fields).issubset(header) or len(header) != len(set(header)):
            raise ValueError("incomplete official ledger")
    active = ledger.active_prediction_rows(*paths[:2])
    # The last event supersedes prior results even if trust has been withdrawn.
    actuals = {round_no(r["round"]): r for r in ledger.read_csv(paths[2])}
    targets = {round_no(r["target_round"]) for r in active}
    if any(t is None or t > latest+1 for t in targets | actuals.keys()):
        raise ValueError("unexpected ledger round")
    has_next = latest+1 in targets or latest+1 in actuals or (
        latest < plan.END and plan._path(out, latest+1).exists())
    waiting, held, counts = [], [], [0, 0, 0]
    wins = retained_wins = 0
    last = initial_missed = None
    for target in range(FIRST_TARGET, latest+1+int(has_next)):
        try:
            group = _issued(out, active, target, sha_bytes(b"".join(lines[:target])))
            actual = actuals.get(target)
            if target > latest and actual:
                raise ValueError("result ahead of verified history")
            observed = plan.confirmed_numbers(target, group, actual)
            if observed is None:
                waiting.append(target)
                continue
            row = history[target-1]
            main, bonus = observed
            if (actual["draw_date"] != row["抽せん日"]
                    or numbers(actual["main_numbers"], 7) != numbers(row["本数字"], 7)
                    or numbers(actual["bonus_numbers"], 2) != numbers(row["ボーナス数字"], 2)):
                raise ValueError("actual and draw history disagree")
            tickets = [numbers(r["predicted_numbers"], 7) for r in group]
            pair = set(range(1, 38)).difference(*tickets)
            missed = len(pair.intersection(main))
            won = any(ledger.grade_ticket(t, main, bonus)[2] != "はずれ" for t in tickets)
        except BAD_EVIDENCE:
            held.append(target)
            continue
        counts[missed] += 1
        wins += int(won)
        retained_wins += int(won and missed == 0)
        if target == FIRST_TARGET:
            initial_missed = missed
        last = dict(round=target, missed=missed, won=won)
    return dict(version=SCHEMA, first=FIRST_TARGET, through=latest, initial_missed=initial_missed,
                counts=counts, wins=wins, retained_wins=retained_wins, last=last,
                waiting=waiting, held=held, automatic_promotion=False)


def project(out: Path, loto_csv: Path):
    """No private vectors, future choices, or zero-filled results on input failure."""
    try:
        return _evaluate(out, loto_csv)
    except BAD_EVIDENCE:
        return None


def report_lines(data):
    lines = ["【本番・案Aの除外2数字】第709回からの正式発行分。旧方式・過去再現を除く。"]
    if data is None:
        return lines + ["抽せん履歴または台帳を確認できないため集計保留"]
    for key, label in (("waiting", "結果確認待ち"), ("held", "記録不足・不一致で保留")):
        if data[key]:
            lines.append(label+"　"+"、".join(f"第{t}回" for t in data[key]))
    zero, one, two = data["counts"]
    n = zero+one+two
    known = data["initial_missed"]
    future = n - int(known is not None)
    future_kept = zero - int(known == 0)
    if not n:
        return lines + ["照合済みの案Aはまだありません。"]
    lines += [
        f"本数字7個を残した回 {zero}/{n}回（{zero/n:.2%}）・無作為 {RANDOM[0]:.2%}",
        f"除外した2数字のうち本数字は延べ {one+2*two}/{2*n}個（{(one+2*two)/(2*n):.2%}）・無作為 {7/37:.2%}",
        *(f"本数字を{i}個除外　{count}回・無作為の期待回数 {n*RANDOM[i]:.2f}回"
          for i, count in enumerate(data["counts"])),
        f"6等以上が1口以上 {data['wins']}/{n}回・7個を残した回のうち当せん {data['retained_wins']}回",
        (f"第710回以降に7個を残した回 {future_kept}/{future}回" if future else "第710回以降はまだ照合なし"),
        "第709回は集計導入時に結果判明済み。除外の成績は当せん率や予測力の証明にはなりません。",
    ]
    return lines

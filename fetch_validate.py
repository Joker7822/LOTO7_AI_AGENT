#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html as html_lib
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import scrapingloto7

MIZUHO_URL = "https://www.mizuhobank.co.jp/takarakuji/check/loto/loto7/index.html"
RAKUTEN_BANK_URL = "https://www.rakuten-bank.co.jp/takarakuji/backnumber/"
RAKUTEN_BANK_RESULT_URL = "https://sfes.rakuten-bank.co.jp/MS/main/fis?PageID=WinNumberLoto7PresentationLogicBean"
OFFICIAL_URL = "https://www.takarakuji-official.jp/ec/loto7/?knyschm=0&kujiprdShbt=61"
RAKUTEN_LOTO_SALES_URL = "https://takarakuji.rakuten.co.jp/loto/"
JST = dt.timezone(dt.timedelta(hours=9))


def now_jst() -> dt.datetime:
    return dt.datetime.now(JST)


def http_get(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36 LOTO7_AI_AGENT/4.2",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ja,en;q=0.8",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Referer": "https://www.rakuten-bank.co.jp/takarakuji/",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        try:
            return raw.decode(charset, errors="replace")
        except LookupError:
            return raw.decode("utf-8", errors="replace")


def strip_html(value: str) -> str:
    value = re.sub(r"(?is)<script.*?>.*?</script>", " ", value)
    value = re.sub(r"(?is)<style.*?>.*?</style>", " ", value)
    value = re.sub(r"(?s)<[^>]+>", " ", value)
    value = html_lib.unescape(value).replace("\u3000", " ").replace("\xa0", " ")
    value = unicodedata.normalize("NFKC", value)
    return re.sub(r"\s+", " ", value).strip()


def parse_round(value: str) -> Optional[int]:
    m = re.search(r"\d+", str(value or ""))
    return int(m.group()) if m else None


def parse_nums(value: str) -> Tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", str(value or "")))


def validate_numbers(main: Tuple[int, ...], bonus: Tuple[int, ...]) -> None:
    if len(main) != 7 or len(set(main)) != 7:
        raise ValueError(f"invalid main numbers: {main}")
    if len(bonus) != 2 or len(set(bonus)) != 2:
        raise ValueError(f"invalid bonus numbers: {bonus}")
    if any(n < 1 or n > 37 for n in main + bonus):
        raise ValueError("numbers outside 1..37")
    if set(main) & set(bonus):
        raise ValueError("bonus overlaps main numbers")


def read_rows(csv_path: Path) -> List[Dict[str, str]]:
    if not csv_path.exists():
        return []
    return scrapingloto7.read_existing_csv(str(csv_path))


def latest_row(rows: List[Dict[str, str]]) -> Optional[Dict[str, str]]:
    if not rows:
        return None
    return max(rows, key=lambda r: (parse_round(r.get("回別", "")) or -1, r.get("抽せん日", "")))


def validate_row(row: Dict[str, str]) -> Dict[str, object]:
    round_no = parse_round(row.get("回別", ""))
    if round_no is None:
        raise ValueError("latest row has no valid round")
    try:
        date = dt.date.fromisoformat(row.get("抽せん日", ""))
    except ValueError as exc:
        raise ValueError("latest row has invalid date") from exc
    main = parse_nums(row.get("本数字", ""))
    bonus = parse_nums(row.get("ボーナス数字", ""))
    validate_numbers(main, bonus)
    return {"round": round_no, "date": date.isoformat(), "main": list(main), "bonus": list(bonus)}


def expected_new_round(before: Optional[Dict[str, str]], now: Optional[dt.datetime] = None,
                       schedule: Optional[dict] = None) -> Optional[Tuple[int, str]]:
    """Keep the oldest missing next round due until retrieved, even on later days."""
    if before is None:
        return None
    now = now or now_jst()
    if now.tzinfo is None:
        raise ValueError("timezone-aware clock required")
    now = now.astimezone(JST)
    r = parse_round(before.get("回別", ""))
    if r is None:
        return None
    try:
        d = dt.date.fromisoformat(before.get("抽せん日", ""))
    except ValueError:
        return None
    due = d + dt.timedelta(days=7)
    if isinstance(schedule, dict) and schedule.get("round") == r + 1:
        try:
            observed = dt.date.fromisoformat(schedule["date"])
            if observed > d and observed.weekday() == 4:
                due = observed
        except (KeyError, TypeError, ValueError):
            pass
    if now >= dt.datetime.combine(due, dt.time(20), JST):
        return r + 1, due.isoformat()
    return None


def freshness_expected(before: Optional[Dict[str, str]], production_snapshot: bool = False,
                       now: Optional[dt.datetime] = None, schedule: Optional[dict] = None) -> Optional[Tuple[int, str]]:
    if production_snapshot:
        return None
    return expected_new_round(before, now, schedule)


def prior_draw_schedule(report, before, digest):
    """Only carry a directly observed next date across identical draw prefixes."""
    if not isinstance(report, dict) or not before:
        return None
    proof, sources = report.get("verification_provenance"), report.get("sources")
    if (report.get("status") != "ok" or report.get("verification") != "verified_two_result_sources"
            or not isinstance(proof, dict) or not digest or proof.get("draw_csv_sha256") != digest
            or not isinstance(sources, dict) or report.get("latest") != validate_row(before)):
        return None
    schedule = sources.get("official_schedule")
    if schedule_continuity(report["latest"], schedule)["status"] != "continuous":
        return None
    try:
        day = dt.date.fromisoformat(schedule["date"])
        if day.weekday() == 4 and day > dt.date.fromisoformat(before["抽せん日"]):
            return schedule
    except (KeyError, ValueError, TypeError):
        pass
    return None


def schedule_unavailable(sources) -> bool:
    """Both lookups failed or only a legacy failure was recorded. Never
    include a partial, invalid or conflicting listing in this category.
    """
    def unavailable(schedule):
        return (isinstance(schedule, dict)
                and schedule.get("status") in ("unavailable", "not_parseable")
                and "round" not in schedule and "date" not in schedule)

    return (isinstance(sources, dict) and unavailable(sources.get("official_schedule"))
            and ("retailer_schedule_fetch" not in sources
                 or unavailable(sources["retailer_schedule_fetch"])))


def schedule_continuity(primary: dict, schedule: dict) -> dict:
    """A sales schedule is not proof that an intervening result was obtained."""
    observed = schedule.get("round") if isinstance(schedule, dict) else None
    expected = int(primary["round"]) + 1
    if type(observed) is not int:
        return {"status": "unverified_schedule", "expected_next_round": expected}
    return {"status": ("continuous" if observed == expected else "missing_result_gap" if observed > expected else "stale_schedule"),
            "expected_next_round": expected, "observed_schedule_round": observed,
            "missing_round_count": max(0, observed - expected)}


def verify_fresh_result(rows, primary, expected):
    if expected is None:
        return
    expected_round, earliest_date = expected
    through = int(primary["round"])
    by_round = {}
    for row in rows:
        number = parse_round(row.get("回別", ""))
        if number is not None and expected_round <= number <= through:
            if number in by_round:
                raise RuntimeError("duplicate fresh result round")
            by_round[number] = row
    if through < expected_round or sorted(by_round) != list(range(expected_round, through + 1)):
        raise RuntimeError(f"fresh result not available yet: expected contiguous round={expected_round}; got={through}")
    first = validate_row(by_round[expected_round])
    if first["date"] < earliest_date:
        raise RuntimeError("fresh result date precedes expected draw date")
    for number in range(expected_round+1, through+1):
        if validate_row(by_round[number])["date"] <= validate_row(by_round[number-1])["date"]:
            raise RuntimeError("fresh result dates are not increasing")


def _round_segments(text: str, target_round: Optional[int]) -> List[str]:
    if target_round is None:
        return [text]
    pat = re.compile(rf"第\s*0*{int(target_round)}\s*回")
    matches = list(pat.finditer(text))
    if not matches:
        return []
    return [text[max(0, m.start() - 120): m.start() + 2200] for m in reversed(matches)]


def parse_result_text(text: str, target_round: Optional[int] = None) -> Optional[Dict[str, object]]:
    text = unicodedata.normalize("NFKC", text)
    for segment in _round_segments(text, target_round):
        if target_round is not None:
            mr = re.search(rf"第\s*0*({int(target_round)})\s*回", segment)
        else:
            mr = re.search(r"(?:第\s*)?0*(\d{1,6})\s*回", segment)
        md = re.search(r"(20\d{2})\s*(?:年|/)\s*(\d{1,2})\s*(?:月|/)\s*(\d{1,2})\s*日?", segment)
        mm = re.search(
            r"本\s*数字\s*[:：]?\s*([0-9\s\-‐‑–—ー－()（）]+?)\s*ボーナス\s*数字",
            segment,
        )
        mb = re.search(
            r"ボーナス\s*数字\s*[:：]?\s*([0-9\s\-‐‑–—ー－()（）]+?)(?:1\s*等|等級|販売実績額|キャリー|次回|開催回|$)",
            segment,
        )
        if not (mr and mm and mb):
            continue
        main = tuple(int(x) for x in re.findall(r"\d{1,2}", mm.group(1)))[:7]
        bonus = tuple(int(x) for x in re.findall(r"\d{1,2}", mb.group(1)))[:2]
        try:
            validate_numbers(main, bonus)
        except ValueError:
            continue
        round_no = int(mr.group(1))
        if target_round is not None and round_no != int(target_round):
            continue
        date_text = ""
        if md:
            date_text = f"{int(md.group(1)):04d}-{int(md.group(2)):02d}-{int(md.group(3)):02d}"
        return {"round": round_no, "date": date_text, "main": list(main), "bonus": list(bonus)}
    return None


def parse_mizuho(html: str, target_round: Optional[int] = None) -> Optional[Dict[str, object]]:
    return parse_result_text(strip_html(html), target_round)


def parse_rakuten_bank(html: str, target_round: Optional[int] = None) -> Optional[Dict[str, object]]:
    return parse_result_text(strip_html(html), target_round)


def iframe_urls(html: str, base_url: str) -> List[str]:
    urls: List[str] = []
    seen = set()
    for src in re.findall(r"(?is)<iframe[^>]+src\s*=\s*[\"']([^\"']+)[\"']", html):
        url = urllib.parse.urljoin(base_url, html_lib.unescape(src).strip())
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"} or url in seen:
            continue
        seen.add(url)
        urls.append(url)
    return urls


def fetch_rakuten_bank_result(target_round: int) -> Dict[str, object]:
    try:
        direct_html = http_get(RAKUTEN_BANK_RESULT_URL)
        direct = parse_rakuten_bank(direct_html, target_round)
        if direct is not None:
            return {**direct, "transport": "direct_public_result_page", "url": RAKUTEN_BANK_RESULT_URL}
        direct_status: Dict[str, object] = {"status": "target_not_on_direct_page"}
    except Exception as exc:
        direct_status = {"status": "direct_unavailable", "error": str(exc)[:300]}

    root = http_get(RAKUTEN_BANK_URL)
    direct_root = parse_rakuten_bank(root, target_round)
    if direct_root is not None:
        return {**direct_root, "transport": "root_page", "url": RAKUTEN_BANK_URL}

    checked: List[str] = []
    queue = iframe_urls(root, RAKUTEN_BANK_URL)
    for url in queue[:12]:
        checked.append(url)
        try:
            child = http_get(url)
        except Exception:
            continue
        got = parse_rakuten_bank(child, target_round)
        if got is not None:
            return {**got, "transport": "iframe", "url": url}
        for nested in iframe_urls(child, url):
            if nested not in queue and len(queue) < 20:
                queue.append(nested)
    return {"status": "target_not_parseable", "direct": direct_status, "iframes_checked": len(checked)}


def parse_official_schedule(html: str) -> Optional[Dict[str, object]]:
    text = strip_html(html)
    m = re.search(r"ロト\s*7\s*[（(]\s*第\s*(\d+)\s*回\s*[）)]", text, re.I)
    d = re.search(r"抽せん日\s*[:：]?\s*(20\d{2})[/年]\s*(\d{1,2})[/月]\s*(\d{1,2})日?", text)
    if not m:
        return None
    return {
        "round": int(m.group(1)),
        "date": f"{int(d.group(1)):04d}-{int(d.group(2)):02d}-{int(d.group(3)):02d}" if d else "",
    }


def parse_retailer_next_schedule(html: str, next_round: int) -> Optional[Dict[str, object]]:
    """Parse *explicitly published* LOTO7 round/date from Rakuten's sales page.

    Never compute a future draw from the weekday. Reject other lottery
    products, a mismatched round, malformed dates, and conflicting notices.
    This is an authorized retailer's public listing, NOT a bank/organizer
    schedule; keep that provenance visible to downstream research.
    """
    listing = _retailer_schedule_evidence(html, next_round)
    return listing if "round" in listing else None


def _retailer_schedule_evidence(html: str, next_round: int) -> dict:
    # During a sales pause the product headings are images. Preserve only
    # product labels, including the boundaries between adjacent lotteries.
    html = re.sub(r"(?s)<!--.*?-->", " ", html)
    html = re.sub(
        r"""(?is)<img\b[^>]*?\salt\s*=\s*(['"])\s*(ロト\s*[67６７]|ミニロト)\s*\1[^>]*>""",
        r" \2 ", html,
    )
    text = strip_html(html)
    dates = set()
    pattern = re.compile(
        r"第\s*0*(\d{1,6})\s*回\s*"
        r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日"
        r"\s*\(\s*([月火水木金土日])\s*\)"
    )
    for match in pattern.finditer(text):
        if int(match.group(1)) != next_round:
            continue
        context = text[max(0, match.start() - 90):match.start()]
        regular = re.search(
            r"毎週\s*金曜日\s*が\s*抽せん日(?:(?!毎週|第\s*\d+\s*回|ロト\s*6|ミニロト).)*$",
            context,
        )
        paused = (re.search(r"(?:^|\s)ロト\s*7\s*$", context)
                  and text[match.end():].lstrip().startswith("抽せん分より購入開始"))
        if not (regular or paused):
            continue
        try:
            date = dt.date(int(match.group(2)), int(match.group(3)),
                           int(match.group(4)))
        except ValueError:
            return {"status": "invalid_date"}
        if match.group(5) != "金" or date.weekday() != 4:
            return {"status": "invalid_date"}
        dates.add(date.isoformat())
    if not dates:
        return {"status": "not_parseable"}
    if len(dates) > 1:
        return {"status": "conflicting_dates"}
    return {"round": next_round, "date": dates.pop(),
            "source_tier": "authorized_retailer_sales_listing",
            "publisher": "Rakuten x Takarakuji (sales portal, not organizer)"}


def source_snapshot(target_round: int) -> Dict[str, object]:
    out: Dict[str, object] = {}
    try:
        out["mizuho"] = parse_mizuho(http_get(MIZUHO_URL), target_round) or {"status": "target_not_parseable"}
    except Exception as exc:
        out["mizuho"] = {"status": "unavailable", "error": str(exc)[:300]}
    try:
        out["rakuten_bank"] = fetch_rakuten_bank_result(target_round)
    except Exception as exc:
        out["rakuten_bank"] = {"status": "unavailable", "error": str(exc)[:300]}
    # Independently operated publisher fallback: never treat the Rakuten
    # parent site's duplicate pages as an independent second result source.
    # Only attempt when neither approved bank result endpoint was parseable.
    if not any(isinstance(out.get(name), dict) and "main" in out[name]
               for name in ("mizuho", "rakuten_bank")):
        try:
            from verify_independent_loto7_result import fetch_secondary
            out["loto7_tsushin"] = fetch_secondary(target_round)
        except Exception as exc:
            out["loto7_tsushin"] = {"status": "unavailable", "error": str(exc)[:300]}
    try:
        out["official_schedule"] = parse_official_schedule(http_get(OFFICIAL_URL)) or {"status": "not_parseable"}
    except Exception as exc:
        out["official_schedule"] = {"status": "unavailable", "error": str(exc)[:300]}
    candidate = out["official_schedule"]
    # The original organizer site sometimes returns HTTP 403 or an SPA shell
    # with no parseable calendar. Preserve the high-priority official listing
    # when it explicitly names the next draw; otherwise check a published
    # *retailer* listing. Missing or conflicting evidence remains a WAIT.
    valid_official = False
    if isinstance(candidate, dict) and candidate.get("round") == target_round + 1:
        try:
            official_date = dt.date.fromisoformat(candidate["date"])
            valid_official = official_date.weekday() == 4
        except (KeyError, TypeError, ValueError):
            pass
    if not valid_official:
        try:
            page = http_get(RAKUTEN_LOTO_SALES_URL)
            observed = _retailer_schedule_evidence(page, target_round + 1)
            if "round" in observed:
                out["official_schedule"] = {
                    **observed,
                    "url": RAKUTEN_LOTO_SALES_URL,
                    "fetched_at_jst": now_jst().isoformat(timespec="seconds"),
                    "html_text_sha256": hashlib.sha256(page.encode("utf-8")).hexdigest(),
                    "organizer_verified": False,
                }
            else:
                out["retailer_schedule_fetch"] = observed
        except Exception as exc:
            out["retailer_schedule_fetch"] = {
                "status": "unavailable", "error": str(exc)[:300]}
    return out


def result_matches(primary: Dict[str, object], candidate: Dict[str, object]) -> bool:
    return (
        int(candidate.get("round", -1)) == int(primary["round"])
        and list(candidate.get("main", [])) == list(primary["main"])
        and list(candidate.get("bonus", [])) == list(primary["bonus"])
        and (not candidate.get("date") or candidate.get("date") == primary["date"])
    )


def compare_sources(primary: Dict[str, object], sources: Dict[str, object]) -> Tuple[str, List[str]]:
    notes: List[str] = []
    verified: List[str] = []
    for key, label in (("mizuho", "Mizuho"), ("rakuten_bank", "Rakuten Bank")):
        candidate = sources.get(key, {})
        if not isinstance(candidate, dict) or "main" not in candidate:
            continue
        if int(candidate.get("round", -1)) != int(primary["round"]):
            continue
        if not result_matches(primary, candidate):
            return "mismatch", [f"Rakuten primary and {label} results disagree"]
        verified.append(label)
        transport = candidate.get("transport")
        suffix = f" via {transport}" if transport else ""
        notes.append(f"{label} result matches Rakuten primary main/bonus numbers{suffix}")

    # Independent third-party publication is a separate, explicitly
    # non-official evidence tier. Accept only a freshly fetched, exact
    # round-specific HTTPS URL with complete matching date and numbers.
    candidate = sources.get("loto7_tsushin", {})
    if isinstance(candidate, dict) and "main" in candidate:
        expected_url = f"https://loto7.money-plan.net/round/{int(primary['round'])}/"
        eligible = (
            candidate.get("url") == expected_url
            and candidate.get("source_tier") == "independent_non_official"
            and candidate.get("transport") == "direct_independent_publisher_page"
            and isinstance(candidate.get("response_sha256"), str)
            and len(candidate["response_sha256"]) == 64
            and bool(candidate.get("fetched_at_jst"))
        )
        if eligible:
            if not result_matches(primary, candidate) or not candidate.get("date"):
                return "mismatch", ["Rakuten primary and independent LOTO7通信 results disagree"]
            verified.append("LOTO7通信 independent non-official publication")
            notes.append("LOTO7通信 independent non-official result matches Rakuten primary round/date/main/bonus")

    official = sources.get("official_schedule", {})
    if isinstance(official, dict) and "round" in official:
        tier = official.get("source_tier", "organizer_site")
        notes.append(
            f"next schedule listing tier={tier}: round={official.get('round')} "
            f"date={official.get('date','')}; this does not independently "
            "corroborate the draw result"
        )

    if verified:
        notes.append("result verification succeeded using at least two published result endpoints")
        return "verified_two_result_sources", notes

    notes.append("No secondary result endpoint was parseable for this round; operating in degraded single-result-source mode")
    return "degraded_single_result_source", notes


def result_provenance(csv_path, primary, sources, *, retained):
    """Bind independent status to the actual matching receipt, never note text."""
    receipt = sources.get("loto7_tsushin")
    status, _ = compare_sources(primary, sources)
    independent = (
        status == "verified_two_result_sources"
        and isinstance(receipt, dict)
        and compare_sources(primary, {"loto7_tsushin": receipt})[0] == status
        and bool(re.fullmatch(r"[a-fA-F0-9]{64}", receipt["response_sha256"]))
    )
    return {
        "primary_domain": "takarakuji.rakuten.co.jp",
        "primary_method": "recorded_published_csv_result",
        "secondary_domain": "loto7.money-plan.net" if independent else None,
        "secondary_official": False if independent else None,
        "source_tier": "independent_non_official" if independent else None,
        "independent_domains": independent,
        "secondary_fetch": ("retained_receipt" if retained else "live_https_response")
                           if independent else None,
        "draw_csv_sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
    }


def previously_verified_secondary(
    report_path: Path, csv_path: Path, primary: Dict[str, object]
) -> Optional[Dict[str, object]]:
    """Keep a real, previously fetched and validated second-source receipt.

    A transient site outage cannot annul historical corroboration, but a
    *changed* CSV, date, round, numbers, or missing receipt must fail closed.
    No fresh fetch is implied when this prior evidence is reused.
    """
    try:
        prior = json.loads(report_path.read_text(encoding="utf-8"))
        if prior.get("status") != "ok" or prior.get("verification") != "verified_two_result_sources":
            return None
        if prior.get("latest") != primary:
            return None
        provenance = prior.get("verification_provenance", {})
        if (provenance.get("primary_domain") != "takarakuji.rakuten.co.jp"
                or provenance.get("secondary_domain") != "loto7.money-plan.net"
                or provenance.get("draw_csv_sha256") != hashlib.sha256(csv_path.read_bytes()).hexdigest()):
            return None
        candidate = prior.get("sources", {}).get("loto7_tsushin", {})
        url = f"https://loto7.money-plan.net/round/{int(primary['round'])}/"
        if (candidate.get("url") != url
                or candidate.get("source_tier") != "independent_non_official"
                or candidate.get("transport") != "direct_independent_publisher_page"
                or not candidate.get("response_sha256")
                or not candidate.get("fetched_at_jst")
                or not result_matches(primary, candidate)):
            return None
        return dict(candidate)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, json.JSONDecodeError):
        return None


def write_report(path: Path, obj: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def transient_fetch_error(exc: Exception) -> bool:
    """Only infrastructure transport failures can permit cached WAIT evidence."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in (408, 429, 500, 502, 503, 504)
    return isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError))


def cached_wait_is_safe(
    csv_path: Path,
    report_path: Path,
    guard_path: Path,
    prior_csv_sha256: str,
    before: Optional[Dict[str, str]],
    *,
    now: dt.datetime,
) -> bool:
    """Fail closed unless a research WAIT can reuse its *unchanged* last draw.

    A degraded historical verification stays degraded. This never verifies a new
    result, changes the report or alters the pre-draw freeze policy.
    """
    if before is None or not all(p.is_file() for p in (csv_path, report_path, guard_path)):
        return False
    try:
        if hashlib.sha256(csv_path.read_bytes()).hexdigest() != prior_csv_sha256:
            return False
        guard = json.loads(guard_path.read_text(encoding="utf-8"))
        prior = json.loads(report_path.read_text(encoding="utf-8"))
        if not isinstance(prior, dict) or not isinstance(guard, dict):
            return False
        if (guard.get("mode") != "WAIT_FOR_NEW_DATA"
                or guard.get("search_enabled") is not False
                or guard.get("data_sha256") != prior_csv_sha256
                or prior.get("status") not in ("ok", "degraded")
                or prior.get("verification") not in (
                    "verified_two_result_sources", "degraded_single_result_source"
                )):
            return False
        previous_result = validate_row(before)
        if previous_result != prior.get("latest"):
            return False
        # Do not pass an outage as success after the next scheduled draw's
        # release window. In particular, Saturday must NOT be considered safe
        # merely because expected_new_round() checks only Friday evenings.
        last_date = dt.date.fromisoformat(previous_result["date"])
        schedule = prior_draw_schedule(prior, before, prior_csv_sha256)
        if expected_new_round(before, now, schedule) or now < dt.datetime.combine(last_date, dt.time(), tzinfo=JST):
            return False
    except (ValueError, TypeError, KeyError, OSError, json.JSONDecodeError):
        return False
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="Fetch LOTO7 with freshness gate and redundant cross-source validation")
    ap.add_argument("--csv", type=Path, default=Path("loto7.csv"))
    ap.add_argument("--report", type=Path, default=Path("loto7_agent_output/source_validation.json"))
    ap.add_argument("--max-attempts", type=int, default=10)
    ap.add_argument("--interval-seconds", type=int, default=600)
    ap.add_argument("--months", type=int, default=3)
    ap.add_argument("--require-two-result-sources", action="store_true")
    ap.add_argument(
        "--allow-cached-wait-on-transient-error", action="store_true",
        help="Research WAIT only: retain byte-identical already validated history on 5xx/timeout before next draw deadline.",
    )
    ap.add_argument("--research-guard", type=Path,
                    default=Path("loto7_agent_output/research_cycle_guard.json"))
    ap.add_argument(
        "--production-snapshot",
        action="store_true",
        help=(
            "Validate the latest completed draw as the immutable Production input snapshot "
            "without requiring the current Friday draw result to exist."
        ),
    )
    args = ap.parse_args()

    before_rows = read_rows(args.csv)
    before = latest_row(before_rows)
    prior_csv_sha256 = hashlib.sha256(args.csv.read_bytes()).hexdigest() if args.csv.is_file() else ""
    prior_schedule = None
    try:
        previous = json.loads(args.report.read_text(encoding="utf-8"))
        prior_schedule = prior_draw_schedule(previous, before, prior_csv_sha256)
        if not isinstance(previous, dict) or not isinstance(previous.get("sources", {}), dict):
            raise ValueError("malformed previous validation report")
    except (ValueError, TypeError, KeyError):
        # Preserve the original for diagnosis without trusting its contents.
        backup = args.report.with_suffix(".invalid")
        backup.write_bytes(args.report.read_bytes())
        print(f"[RECOVERY] invalid report copied to {backup}", file=sys.stderr)
    except FileNotFoundError:
        pass
    expected = freshness_expected(before, production_snapshot=args.production_snapshot, schedule=prior_schedule)
    last_error = ""
    transient_only = True

    for attempt in range(1, max(1, args.max_attempts) + 1):
        print(f"[FETCH] attempt {attempt}/{args.max_attempts}")
        try:
            scrapingloto7.update_loto7_csv(
                str(args.csv), months=max(1, args.months), all_history=not args.csv.exists() or not before_rows
            )
            rows = read_rows(args.csv)
            latest = latest_row(rows)
            if latest is None:
                raise RuntimeError("loto7.csv is empty after fetch")
            primary = validate_row(latest)

            sources = source_snapshot(int(primary["round"]))
            listing = sources.get("official_schedule")
            unchanged = hashlib.sha256(args.csv.read_bytes()).hexdigest() == prior_csv_sha256
            if prior_schedule and unchanged:
                advanced = schedule_continuity(primary, listing)["status"] == "missing_result_gap"
                if advanced or schedule_unavailable(sources):
                    sources["advanced_listing" if advanced else "schedule_refresh_failure"] = listing
                    sources["official_schedule"] = prior_schedule
                    sources["schedule_retained_from_verified_prefix"] = True

            # A newly observed holiday listing can correct the default +7 day
            # estimate even on the first fetch after 20:00. Never postpone an
            # observed deadline or use a later listing to bridge a missing draw.
            continuity = schedule_continuity(primary, sources.get("official_schedule", {}))
            verification, notes = compare_sources(primary, sources)
            if (not prior_schedule and unchanged and continuity["status"] == "continuous"
                    and verification == "verified_two_result_sources"):
                expected = freshness_expected(before, args.production_snapshot, schedule=listing)
            else:
                expected = expected or freshness_expected(
                    before, args.production_snapshot, schedule=prior_schedule)
            verify_fresh_result(rows, primary, expected)
            if not args.production_snapshot and continuity["status"] == "missing_result_gap":
                # After 20:00, a schedule jump cannot be accepted as a fresh result.
                if expected is not None or expected_new_round(latest) is not None:
                    raise RuntimeError("official next schedule advances past missing result round(s)")
            retained = False
            if verification == "degraded_single_result_source":
                prior_secondary = previously_verified_secondary(args.report, args.csv, primary)
                if prior_secondary is not None:
                    retained = True
                    sources["loto7_tsushin"] = prior_secondary
                    verification, notes = compare_sources(primary, sources)
                    if verification == "verified_two_result_sources":
                        notes.append(
                            "Previously live-fetched independent publisher receipt retained "
                            "for exactly unchanged CSV/source during temporary HTTP outage; "
                            "this execution did NOT perform a new secondary fetch."
                        )
            if verification == "mismatch":
                raise RuntimeError("cross-source mismatch: " + "; ".join(notes))
            if args.require_two_result_sources and verification != "verified_two_result_sources":
                raise RuntimeError("second result source not yet verified")

            report = {
                "checked_at_jst": now_jst().isoformat(timespec="seconds"),
                "attempt": attempt,
                "status": "ok" if verification == "verified_two_result_sources" else "degraded",
                "verification": verification,
                "primary_source": "Rakuten backnumber via scrapingloto7.py",
                "secondary_policy": (
                    "Mizuho preferred; Rakuten Bank direct result, or an "
                    "explicitly non-official, independently operated LOTO7通信 "
                    "result page with live fetched response SHA as fallback"
                ),
                "latest": primary,
                "freshness_expected": {"round": expected[0], "date": expected[1]} if expected else None,
                "freshness_policy": (
                    "production_snapshot_latest_completed_draw"
                    if args.production_snapshot
                    else "require_current_draw_after_friday_20_jst"
                ),
                "sources": sources,
                "schedule_continuity": continuity,
                "result_freshness": "pending_missing_round" if continuity["status"] == "missing_result_gap" else "verified_latest_result" if verification == "verified_two_result_sources" else "unverified_latest_result",
                "verification_provenance": result_provenance(
                    args.csv, primary, sources, retained=retained),
                "notes": notes,
            }
            write_report(args.report, report)
            print(f"[VALIDATION] {verification} round={primary['round']} date={primary['date']}")
            return 0
        except Exception as exc:
            transient_only = transient_only and transient_fetch_error(exc)
            last_error = str(exc)
            print(f"[WAIT] {last_error}", file=sys.stderr)
            if attempt < args.max_attempts and args.interval_seconds > 0:
                time.sleep(args.interval_seconds)

    if (args.allow_cached_wait_on_transient_error and transient_only and
            expected is None and cached_wait_is_safe(
                args.csv, args.report, args.research_guard,
                prior_csv_sha256, before, now=now_jst()
            )):
        print("[WAIT-CACHE] Transient source outage; preserving prior validation "
              "and unchanged CSV in WAIT_FOR_NEW_DATA. No new results verified, "
              "no prospective grading or model selection authorized.")
        return 0

    write_report(args.report, {
        "checked_at_jst": now_jst().isoformat(timespec="seconds"),
        "status": "failed",
        "verification": "failed",
        "freshness_expected": {"round": expected[0], "date": expected[1]} if expected else None,
        "freshness_policy": (
            "production_snapshot_latest_completed_draw"
            if args.production_snapshot
            else "require_current_draw_after_friday_20_jst"
        ),
        "error": last_error,
    })
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

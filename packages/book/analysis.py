"""The Book tab's Analysis sub-tab: one checklist per STOCK, pairs derived.

PM, 2026-10-10: "I think we analyze individually. Pairs can change" — so the
work lives on the stock and survives any re-pairing; a pair is only
long juice minus short juice, read off whatever specs/book.yaml dictates today.
"start with the 32 stocks, chat first" — the roster is the 32 dictated legs and
every entry arrives through chat (`--add`), so the tab is read-only for now.

THE FIVE CHECKS (the flowchart agreed in chat, same day):

  priced   what's priced in — price, consensus FY+1 EPS, forward P/E, P/E
           relative to its sector. AUTOMATIC where a daily consensus exists
           (the IT and EMS names in `estimates`), otherwise a chat entry.
  qbuild   the quarter build — actuals, then the PM's view of the next quarter.
  h2       the later quarters against what the street has already assumed
           (e.g. TechM: consensus FY27 implies a +24% step-up in Q3/Q4).
  price    the PM's price, bear case and confidence — the JUICE lives here,
           as data.juice_pct (the lean) with optional juice_low/high/horizon.
  rerate   re-rating check: is the relative P/E move earnings or multiple,
           and is it a nameable, lasting re-rating or noise.

Plus free `note` entries for the log. The table `book_analysis` is APPEND-ONLY:
a revision is a new row and the latest row per (stock, step) is live, so the
whole history stays for the "where was I right" review the PM asked for.
A row needs a non-empty note (invariant 1's spirit — no number without words).

Nothing here writes to `prices`, `estimates` or anything a pillar reads.

    python packages/book/analysis.py --add '{"entity":"tech_mahindra","step":"qbuild",
        "status":"done","note":"Q2 PAT Rs1,554cr, EPS 17.50 — in line with street",
        "data":{"q2_eps":17.5}}'
    python packages/book/analysis.py --show tech_mahindra
    python packages/book/analysis.py --selftest
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sqlite3
import statistics as st
import sys

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
DB = REPO / "data" / "ims.db"
BOOK_YAML = REPO / "specs" / "book.yaml"
sys.path.insert(0, str(REPO / "packages" / "core"))   # corporate_actions.yahoo_basis

STEPS = [("priced", "What's priced in"), ("qbuild", "Quarter build"),
         ("h2", "Later quarters vs street"), ("price", "Price, bear, confidence"),
         ("rerate", "Re-rating check")]
STEP_KEYS = [k for k, _ in STEPS]
STATUSES = ("done", "partial", "open")

# Peer sets for relative P/E. A stock is measured against the names that have
# a daily consensus in its own sector; anything else has no automatic read.
# EMS names carry no `sector` in the entities table, hence listed by id.
EMS_IDS = ("dixon", "amber", "kaynes", "pg_electroplast", "syrma_sgs", "avalon")

DDL = """
CREATE TABLE IF NOT EXISTS book_analysis (
  id         INTEGER PRIMARY KEY,
  entity_id  TEXT NOT NULL,
  as_of      TEXT NOT NULL,
  step       TEXT NOT NULL CHECK (step IN ('priced','qbuild','h2','price','rerate','note')),
  status     TEXT NOT NULL CHECK (status IN ('done','partial','open')),
  data       TEXT,
  note       TEXT NOT NULL CHECK (length(trim(note)) > 0),
  via        TEXT NOT NULL DEFAULT 'chat',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
)"""


def connect(path: pathlib.Path | str = DB) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute(DDL)
    return conn


# --------------------------------------------------------------- roster
def _held(sides: dict | None) -> dict:
    """{token: 'L'|'S'} as HELD on the latest snapshot (book_io.held_sides).
    An unreadable store falls back to the dictation ({}), never to a guess."""
    if sides is not None:
        return sides
    try:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import book_io
        return book_io.held_sides()
    except Exception:                                    # noqa: BLE001
        return {}


def _book_io():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import book_io
    return book_io


def _pairs(cfg: dict, tags: bool) -> dict:
    """specs/book.yaml `pairs`, plus the IMS-tag pairs for every held leg the
    dictation does not cover (PM 2026-11-24, book_io.tag_pairs) when `tags` —
    i.e. when the sides come from the store. A caller passing its own sides
    (the selftest's fixtures) gets the dictation alone."""
    sp = cfg.get("pairs") or {}
    return _book_io().effective_pairs(sp, None) if tags else sp


def _reconciled(cfg: dict, sides: dict, tags: bool = False) -> list[tuple[str, dict, dict]]:
    """The pairs IN FORCE today (specs/book.yaml `since`/`until`, PM
    2026-11-09), each reconciled against the held sides. A retired pair is
    not here; its legs still on the book come back through _unpaired()."""
    book_io = _book_io()
    live = book_io.pairs_in_force(_pairs(cfg, tags), None)
    return [(g, p, book_io.reconcile_pair(p["name"], p.get("long") or [],
                                          p.get("short") or [], sides))
            for g, ps in live.items() for p in ps]


def _unpaired(cfg: dict, sides: dict, tags: bool = False) -> list[dict]:
    """Held legs whose pair was retired and that no pair in force names
    (book_io.unpaired_legs). They stay on the roster: still a position."""
    return _book_io().unpaired_legs(_pairs(cfg, tags), None, sides)


def roster(cfg: dict | None = None, sides: dict | None = None) -> list[dict]:
    """The dictated legs, in dictation order, one row per stock.

    The LIST and the group come from specs/book.yaml `pairs`; the SIDE is the
    one HELD on the latest snapshot (PM 2026-11-07: MPHL went short on 05-11
    and the tab still called it long — book_io.reconcile_pair has the rule).
    A leg off the book keeps its dictated side. `dictated_side` is set only
    where the two disagree, so the tab can say so. A token dictated on both
    sides and off the book (none today) is reported as "both", never resolved.
    """
    cfg = cfg or yaml.safe_load(BOOK_YAML.read_text(encoding="utf-8"))
    tags = sides is None
    sides = _held(sides)
    tmap, names = cfg.get("ticker_map") or {}, cfg.get("names") or {}
    # PM, 2026-10-27: cash names off the Analysis roster (Syrma kept). The
    # tokens live in specs/book.yaml analysis_exclude with the reason.
    skip = set(cfg.get("analysis_exclude") or {})
    word = {"L": "long", "S": "short"}
    out: dict[str, dict] = {}
    for group, p, rc in _reconciled(cfg, sides, tags):
        for dside, held in (("long", rc["long"]), ("short", rc["short"])):
            for tok in held:
                ent = tmap.get(tok)
                if not ent or tok in skip:
                    continue
                dic = "long" if tok in rc["dictated_long"] else "short"
                if ent in out:
                    if out[ent]["side"] != dside:
                        out[ent]["side"] = "both"
                    out[ent]["pairs"].append(p["name"])
                    continue
                row = {"entity": ent, "token": tok, "name": names.get(tok, tok),
                       "side": dside, "group": group, "pairs": [p["name"]]}
                if tok in sides and word[sides[tok]] != dic:
                    row["dictated_side"] = dic
                out[ent] = row
    for u in _unpaired(cfg, sides, tags):
        ent = tmap.get(u["token"])
        if not ent or u["token"] in skip or ent in out:
            continue
        out[ent] = {"entity": ent, "token": u["token"], "name": names.get(u["token"], u["token"]),
                    "side": word[u["side"]], "group": u["group"], "pairs": [],
                    "unpaired": u["was"]}
    # Coverage names (PM, 2026-11-09: "Let's start with Powergrid modelling
    # and agent"): a stock with a case agent and NO book position, listed in
    # specs/book.yaml analysis_coverage. It sits on the roster with side
    # "coverage" and no pair, so the brief, the σ fetch, the orchestrator's
    # daily watch and its sector day all see it, while dictated_pairs() never
    # does: no pair, no Kelly edge, until the PM dictates one that names it.
    for c in cfg.get("analysis_coverage") or []:
        tok = c.get("token")
        ent = tmap.get(tok)
        if not ent or tok in skip or ent in out:
            continue
        out[ent] = {"entity": ent, "token": tok, "name": names.get(tok, tok),
                    "side": "coverage", "group": c.get("group") or "COVERAGE", "pairs": [],
                    "coverage": True}
    # Keep each group's rows TOGETHER, groups in first-appearance order. The
    # lone legs are appended after every pair leg, so Ambuja (CEMENT) and APL
    # Apollo (STEEL) landed after MINING and the tab, which starts a heading
    # whenever the group changes, printed a second CEMENT and a second STEEL
    # heading (PM, 2026-11-12: "why is ambuja a separate entity in a
    # different cement heading?"). The sort is stable: order inside a group
    # is untouched, a lone leg sits last under its own heading.
    rows = list(out.values())
    first = {}
    for r in rows:
        first.setdefault(r["group"], len(first))
    return sorted(rows, key=lambda r: first[r["group"]])


def coverage_groups(cfg: dict | None = None) -> list[str]:
    """The groups analysis_coverage adds beyond the pair headings, for the
    rota check and the sector day (a coverage group with no rota day would
    never be reviewed, the same silent shape as a missing pair group)."""
    cfg = cfg or yaml.safe_load(BOOK_YAML.read_text(encoding="utf-8"))
    pairs = cfg.get("pairs") or {}
    seen = []
    for c in cfg.get("analysis_coverage") or []:
        g = c.get("group") or "COVERAGE"
        if g not in pairs and g not in seen:
            seen.append(g)
    return seen


def expected_legs(cfg: dict | None = None, sides: dict | None = None) -> int:
    """How many stocks the dictation names, counting an UNMAPPED token too.

    roster() skips a token with no ticker_map entry, so len(roster()) falling
    short of this is the drift check. It replaced a hardcoded 32 on 2026-10-25,
    when PGEL_AMBER made it 33 — a constant would have flagged a correct
    dictation as a broken one.
    """
    cfg = cfg or yaml.safe_load(BOOK_YAML.read_text(encoding="utf-8"))
    tmap = cfg.get("ticker_map") or {}
    skip = set(cfg.get("analysis_exclude") or {})        # counted out by name, as roster() leaves them out
    # the same set roster() walks: pairs in force today plus the held legs a
    # retired pair left behind (PM 2026-11-09, dated dictation)
    tags = sides is None
    live = _book_io().pairs_in_force(_pairs(cfg, tags), None)
    toks = {t for ps in live.values() for p in ps
            for side in ("long", "short") for t in p.get(side) or []}
    toks |= {u["token"] for u in _unpaired(cfg, sides if sides is not None else _held(None), tags)}
    toks |= {c["token"] for c in cfg.get("analysis_coverage") or [] if c.get("token")}   # coverage names, 2026-11-09
    return len({tmap.get(t) or f"UNMAPPED:{t}" for t in toks if t not in skip})


def dictated_pairs(cfg: dict | None = None, sides: dict | None = None) -> list[dict]:
    """The dictated pairs with each side AS HELD (book_io.reconcile_pair).
    `direction` is as_dictated / reversed / broken / off; a broken pair gets
    no pair juice, so it never reaches the Kelly edge."""
    cfg = cfg or yaml.safe_load(BOOK_YAML.read_text(encoding="utf-8"))
    tags = sides is None
    sides = _held(sides)
    tmap = cfg.get("ticker_map") or {}
    return [{"name": p["name"], "group": g,
             "long": [tmap.get(t) for t in rc["long"]],
             "short": [tmap.get(t) for t in rc["short"]],
             "direction": rc["direction"], "display": rc["display"],
             "direction_note": rc["note"]}
            for g, p, rc in _reconciled(cfg, sides, tags)]


# --------------------------------------------------------------- priced in
def fy_label(d: dt.date, ahead: int = 0) -> str:
    """Indian fiscal year label: Apr-2026..Mar-2027 is FY27."""
    return f"FY{(d.year + (1 if d.month >= 4 else 0) + ahead) % 100:02d}"


def _consensus(conn, ent: str, fy: str):
    """(capture date, EPS on the price store's basis, basis note or None).
    The EPS goes through corporate_actions.yahoo_basis: after Tech Mahindra's
    1:1 bonus (ex 30-Nov-2026) the closes were halved and Yahoo's FY28 EPS was
    not, and this read P/E 10.2x against a sector median of 18.8x."""
    from corporate_actions import yahoo_basis
    r = conn.execute("SELECT as_of, value_num FROM estimates WHERE entity_id=? AND "
                     "broker='consensus_yahoo' AND period=? AND metric='eps' "
                     "ORDER BY as_of DESC LIMIT 1", (ent, fy)).fetchone()
    # Yahoo's exact-0.0 is a placeholder, not an estimate (results_io._usable_eps).
    if not (r and r["value_num"] and r["value_num"] > 0):
        return None
    v, note = yahoo_basis(conn, ent, r["as_of"], fy, "eps", r["value_num"])
    return (r["as_of"], v, note)


def _close(conn, ent: str):
    r = conn.execute("SELECT date, close FROM prices WHERE entity_id=? ORDER BY date DESC LIMIT 1",
                     (ent,)).fetchone()
    return (r["date"], r["close"]) if r else None


def _peers(conn, ent: str) -> list[str]:
    if ent in EMS_IDS:
        return list(EMS_IDS)
    row = conn.execute("SELECT sector FROM entities WHERE id=?", (ent,)).fetchone()
    if row and row["sector"] == "it":
        return [r["id"] for r in conn.execute("SELECT id FROM entities WHERE sector='it'")]
    return []


def priced_auto(conn, ent: str, today: dt.date | None = None) -> dict | None:
    """Price, consensus FY+1 EPS, forward P/E and P/E relative to the sector
    median — or None where no daily consensus exists for the name."""
    today = today or dt.date.today()
    fy0, fy1 = fy_label(today), fy_label(today, 1)
    px, c0, c1 = _close(conn, ent), _consensus(conn, ent, fy0), _consensus(conn, ent, fy1)
    if not (px and c1):
        return None
    pe = px[1] / c1[1]
    peer_pe = []
    for p in _peers(conn, ent):
        pp, pc = _close(conn, p), _consensus(conn, p, fy1)
        if pp and pc:
            peer_pe.append(pp[1] / pc[1])
    med = st.median(peer_pe) if len(peer_pe) >= 3 else None
    return {"price": round(px[1], 2), "price_date": px[0],
            "fy0": fy0, "eps_fy0": round(c0[1], 2) if c0 else None,
            "fy1": fy1, "eps_fy1": round(c1[1], 2), "consensus_as_of": c1[0],
            "pe_fy1": round(pe, 1),
            "eps_growth": round(c1[1] / c0[1] - 1, 4) if c0 else None,
            "sector_pe_median": round(med, 1) if med else None,
            "rel_pe": round(pe / med, 2) if med else None, "n_peers": len(peer_pe),
            # Yahoo rows moved onto the closes' basis (a bonus / split), named
            "basis": [n for n in ((c0 or (None,) * 3)[2], c1[2]) if n] or None}


# --------------------------------------------------------------- entries
def add_entry(conn, doc: dict, today: dt.date | None = None) -> int:
    """Append one chat entry. Refuses an unknown stock, step or status, an
    empty note, and juice that is not a number — each with the reason."""
    ents = {r["entity"] for r in roster()}
    ent, step = doc.get("entity"), doc.get("step")
    status = doc.get("status", "done" if step != "note" else "done")
    note = (doc.get("note") or "").strip()
    probs = []
    if ent not in ents:
        probs.append(f"entity {ent!r} is not one of the dictated legs")
    if step not in STEP_KEYS + ["note"]:
        probs.append(f"step {step!r} not in {STEP_KEYS + ['note']}")
    if status not in STATUSES:
        probs.append(f"status {status!r} not in {STATUSES}")
    if not note:
        probs.append("note is empty — every entry says what it is in words")
    data = doc.get("data") or {}
    for k in ("juice_pct", "juice_low", "juice_high"):
        if k in data and not isinstance(data[k], (int, float)):
            probs.append(f"data.{k} must be a number (percent), got {data[k]!r}")
    if probs:
        raise ValueError("; ".join(probs))
    as_of = doc.get("as_of") or (today or dt.date.today()).isoformat()
    cur = conn.execute("INSERT INTO book_analysis (entity_id, as_of, step, status, data, note, via) "
                       "VALUES (?,?,?,?,?,?,?)",
                       (ent, as_of, step, status, json.dumps(data) if data else None, note,
                        doc.get("via", "chat")))
    conn.commit()
    return cur.lastrowid


def pm_lean(log: list[dict]) -> dict | None:
    """The `price` entry holding the PM's live lean: the latest one that CARRIES
    a juice_pct, unless a later price entry says {"clear_lean": true}.

    NOT the latest price entry. Agents log price entries with the range only
    (juice_low/high, never juice_pct), and the view used to read the lean off
    the latest one — so an agent re-striking its anchor AFTER the PM set a lean
    would have silently replaced, say, Wipro's -20.6% with the default base,
    and moved the Kelly edge with it. Nothing would have raised: a default lean
    is a valid state. Caught 2026-10-27 while wiring the daily target search,
    whose whole job is to send agents back to re-strike; no lean had been lost
    yet (every leg's last price entry carried its lean)."""
    for e in reversed(log):
        if e["step"] != "price":
            continue
        d = e.get("data") or {}
        if d.get("clear_lean"):
            return None
        if isinstance(d.get("juice_pct"), (int, float)):
            return e
    return None


def _entries(conn, ent: str) -> list[dict]:
    rows = conn.execute("SELECT * FROM book_analysis WHERE entity_id=? ORDER BY as_of, id",
                        (ent,)).fetchall()
    return [dict(r, data=json.loads(r["data"]) if r["data"] else {}) for r in rows]


# --------------------------------------------------------------- view
# PM, 2026-10-27: "for stocks with no lean, put medium by default", which the PM
# then defined as the BASE case (the middle scenario), and on EV/EBITDA legs the
# base AT THE ANCHOR. So a stock with a case build and no PM lean takes its live
# base juice on the headline year as a DEFAULT lean, labelled
# juice_source='default_base' everywhere it travels (Analysis pane, pair juice,
# the Kelly edge note, the orchestrator). The PM's own juice_pct always wins.
# It is computed at read time, never written: a stored default would freeze at
# the day it was written while the base moves with the price.
_LIVE_RANGE: dict = {}
_PIN: dict = {}        # selftest only: (entity, iso date) -> a range, bypassing the brief


def _range_key(conn, ent: str, today: dt.date) -> tuple:
    """Everything the brief reads, cheaply: the case files (build, valuation,
    deals — brief.json is only written by --json, so it is excluded), the
    stock's sigma file, specs/book.yaml (anchor, band and multiple rules), this
    stock's LATEST CLOSE, the newest row of prices / estimates (peers) and this
    stock's log. Any of them moving re-runs the brief.

    The latest close is read as a VALUE, not a rowid (fixed 2026-12-02).
    prices_io writes with ON CONFLICT ... DO UPDATE, so a same-day close
    revised in place (Yahoo improving its own close on a 15:00 double-click)
    leaves MAX(rowid) unchanged: the first key held only MAX(rowid), and the
    range stayed on the day's FIRST close until another new row landed.
    Estimates are insert-only, so MAX(rowid) does see every new one."""
    d = REPO / "data" / "analysis" / "cases" / ent
    mt = max((f.stat().st_mtime for f in d.glob("*") if f.is_file() and f.name != "brief.json"),
             default=0.0) if d.exists() else 0.0
    sig = REPO / "data" / "analysis" / "multiples" / f"{ent}.json"
    files = (mt, sig.stat().st_mtime if sig.exists() else 0.0,
             BOOK_YAML.stat().st_mtime if BOOK_YAML.exists() else 0.0)
    q = lambda sql, *a: conn.execute(sql, a).fetchone()
    last = q("SELECT date, close FROM prices WHERE entity_id=? ORDER BY date DESC LIMIT 1", ent)
    return (ent, today.isoformat(), files, tuple(last) if last else None,
            q("SELECT MAX(rowid) FROM prices")[0], q("SELECT MAX(rowid) FROM estimates")[0],
            q("SELECT MAX(id) FROM book_analysis WHERE entity_id=?", ent)[0])


def live_range(conn, ent: str, today: dt.date) -> dict | None:
    """Bear / base / bull juice on the headline year AT TODAY'S PRICE, from the
    case build (case_brief.brief), or None for a stock with no build.

    PM, 2026-11-12: "update the analysis sub tab daily ... calculate the
    upside range everyday". The pane used to print the range the agent LOGGED
    on its last run, frozen at that day's price: Ambuja's default lean (+7.8%,
    the live base) sat BELOW its own logged range (+10.4% to +32.1%, 30-Oct),
    and UltraTech showed +18.6 / +35.4 against a live +7.2 / +22.5. Like the
    default lean, the range is computed at read time and never stored; the
    agent's logged range stays in the log beside it."""
    if (ent, today.isoformat()) in _PIN:
        return _PIN[(ent, today.isoformat())]
    # ONE entry per stock, replaced when its key moves: keyed on the full
    # key, a server running for weeks kept every superseded range.
    key = _range_key(conn, ent, today)
    hit = _LIVE_RANGE.get(ent)
    if not hit or hit[0] != key:
        import case_brief as cb                       # lazy: case_brief imports this module
        v = None
        if cb.load_build(ent):
            b = cb.brief(ent, conn, today, pairs=False)
            hfy = b.get("headline_fy")
            sc = b.get("scenarios") or {}
            j = {k: ((sc.get(k) or {}).get("juice") or {}).get(hfy, {}).get("juice_pct")
                 for k in ("bear", "base", "bull")}
            px = (b.get("priced") or {}) if b.get("multiple") == "P/E" else (b.get("ev") or {})
            if not px.get("price_date"):      # a build-consensus P/E leg (Power Grid) has no `priced`
                c = cb._close_on(conn, ent, today.isoformat())
                px = {"price_date": c[0], "price": c[1]} if c else {}
            if j["base"] is not None:
                v = {**j, "fy": hfy, "price": px.get("price"), "price_date": px.get("price_date"),
                     "multiple": b.get("multiple")}
        _LIVE_RANGE[ent] = (key, v)
    return _LIVE_RANGE[ent][1]


def default_lean(conn, ent: str, today: dt.date) -> float | None:
    r = live_range(conn, ent, today)
    return r["base"] if r else None


def view(conn=None, today: dt.date | None = None, defaults: bool = True) -> dict:
    own = conn is None
    conn = conn or connect()
    try:
        today = today or dt.date.today()
        stocks = []
        for s in roster():
            log = _entries(conn, s["entity"])
            live = {}
            for e in log:                      # ordered, so the last one wins
                if e["step"] != "note":
                    live[e["step"]] = e
            auto = priced_auto(conn, s["entity"], today)
            steps = {}
            for k in STEP_KEYS:
                e = live.get(k)
                if e:
                    steps[k] = {"status": e["status"], "note": e["note"],
                                "as_of": e["as_of"], "data": e["data"]}
                elif k == "priced" and auto:
                    steps[k] = {"status": "done", "auto": True, "as_of": auto["price_date"],
                                "note": None, "data": auto}
                else:
                    steps[k] = {"status": "open"}
            pr = live.get("price")
            le = pm_lean(log)
            juice = le["data"]["juice_pct"] if le else None
            src = "pm" if juice is not None else None
            # The price step is DONE while a PM lean is live, whatever the
            # latest price entry says. Agents and re-strikes log the RANGE only,
            # with status `partial`, and the last entry used to set the status:
            # on 2026-10-28 the σ-range re-log showed Wipro (lean -20.6%) and
            # Infosys (lean -2.67%) as `partial` while both leans still sized
            # Kelly. The same shape pm_lean() fixed for the number itself.
            if le and "price" in steps and steps["price"].get("status") != "done":
                steps["price"] = {**steps["price"], "status": "done", "lean_from": le["as_of"]}
            live_r = live_range(conn, s["entity"], today) if defaults else None
            if juice is None and live_r:
                juice, src = live_r["base"], "default_base"
            lo = pr["data"].get("juice_low") if pr else None
            hi = pr["data"].get("juice_high") if pr else None
            stocks.append({**s, "priced_auto": auto, "steps": steps,
                           "juice": juice, "juice_source": src,
                           # today's bear / bull where a build exists, else the logged range
                           "juice_low": live_r["bear"] if live_r and live_r["bear"] is not None else lo,
                           "juice_high": live_r["bull"] if live_r and live_r["bull"] is not None else hi,
                           "range_live": live_r,
                           "range_logged": ({"low": lo, "high": hi, "as_of": pr["as_of"]}
                                            if pr and (lo is not None or hi is not None) else None),
                           "horizon": pr["data"].get("horizon") if pr else None,
                           "updated": log[-1]["as_of"] if log else None,
                           "log": list(reversed(log))})
        by_ent = {s["entity"]: s for s in stocks}
        pairs = []
        for p in dictated_pairs():
            L = [by_ent.get(e, {}).get("juice") for e in p["long"]]
            S = [by_ent.get(e, {}).get("juice") for e in p["short"]]
            lj = st.mean(L) if L and all(v is not None for v in L) else None
            sj = st.mean(S) if S and all(v is not None for v in S) else None
            if p["direction"] == "broken":       # one-sided as held: no spread
                lj = sj = None
            pairs.append({**p, "long_names": [by_ent[e]["name"] for e in p["long"] if e in by_ent],
                          "short_names": [by_ent[e]["name"] for e in p["short"] if e in by_ent],
                          "long_juice": lj, "short_juice": sj,
                          # A pair has juice only when BOTH sides do; half a
                          # pair's view is not a pair view.
                          "pair_juice": round(lj - sj, 2) if lj is not None and sj is not None else None})
        return {"as_of": today.isoformat(), "fy1": fy_label(today, 1),
                "steps": [{"key": k, "label": l} for k, l in STEPS],
                "stocks": stocks, "pairs": pairs,
                "n_auto": sum(1 for s in stocks if s["priced_auto"])}
    finally:
        if own:
            conn.close()


# --------------------------------------------------------------- selftest
def _selftest() -> None:
    import tempfile, os
    import corporate_actions as ca
    ok = 0
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False); tmp.close()
    # The fixture's synthetic IT names include `tech_mahindra`, whose REAL 1:1
    # bonus (ex 30-Nov-2026) is registered: it would halve the fixture's
    # October EPS. The registry is emptied for the fixture and restored after.
    live_actions = dict(ca.SHARE_ACTIONS)
    ca.SHARE_ACTIONS.clear()
    try:
        conn = connect(tmp.name)
        conn.executescript("""
          CREATE TABLE entities (id TEXT PRIMARY KEY, sector TEXT);
          CREATE TABLE prices (entity_id TEXT, date TEXT, close REAL);
          CREATE TABLE estimates (entity_id TEXT, broker TEXT, period TEXT, metric TEXT,
                                  as_of TEXT, value_num REAL);""")
        it = ["tech_mahindra", "ltimindtree", "tcs", "infosys"]
        for i, e in enumerate(it):
            conn.execute("INSERT INTO entities VALUES (?, 'it')", (e,))
            conn.execute("INSERT INTO prices VALUES (?, '2026-10-09', ?)", (e, 100.0 * (i + 1)))
            conn.execute("INSERT INTO estimates VALUES (?, 'consensus_yahoo', 'FY28', 'eps', '2026-10-09', ?)",
                         (e, 10.0 * (i + 1) / (1 + 0.1 * i)))
            conn.execute("INSERT INTO estimates VALUES (?, 'consensus_yahoo', 'FY27', 'eps', '2026-10-09', ?)",
                         (e, 9.0 * (i + 1)))
        conn.execute("INSERT INTO entities VALUES ('sail', 'steel')")
        conn.execute("INSERT INTO prices VALUES ('sail', '2026-10-09', 150)")
        conn.commit()
        today = dt.date(2026, 10, 10)

        # fiscal labels, both sides of April
        assert fy_label(dt.date(2026, 10, 10)) == "FY27" and fy_label(dt.date(2026, 10, 10), 1) == "FY28"
        assert fy_label(dt.date(2026, 3, 31)) == "FY26"; ok += 2

        # priced in: automatic for a name with consensus, None without (acceptance + rejection)
        a = priced_auto(conn, "tech_mahindra", today)
        assert a and a["pe_fy1"] == 10.0 and a["n_peers"] == 4 and a["rel_pe"] is not None; ok += 1
        assert a["basis"] is None; ok += 1
        # a bonus registered after the capture: the EPS moves onto the closes' basis, and says so
        ca.SHARE_ACTIONS["tech_mahindra"] = [("2026-10-10", 2.0, "test 1:1 bonus")]
        a = priced_auto(conn, "tech_mahindra", today)
        assert a["pe_fy1"] == 20.0 and a["eps_fy1"] == 5.0 and len(a["basis"]) == 2 and "before" in a["basis"][1]["why"]; ok += 1
        ca.SHARE_ACTIONS.clear()
        assert priced_auto(conn, "sail", today) is None; ok += 1
        # Yahoo's 0.0 placeholder is refused, not divided by
        conn.execute("INSERT INTO estimates VALUES ('sail','consensus_yahoo','FY28','eps','2026-10-09',0.0)")
        assert priced_auto(conn, "sail", today) is None; ok += 1

        # The pair this block works on is read from the LIVE book every run
        # (dictation + IMS tag pairs, book_io.effective_pairs), never named
        # here: the PM re-cuts pairs, and a hardcoded TECHM_LTM failed the
        # day it left the book (2026-12-02). Any working one-vs-one pair will
        # do; its two legs get fixture consensus so `priced` is automatic.
        live_pairs = view(conn, today, defaults=False)["pairs"]
        lp = next((x for x in live_pairs if x["direction"] in ("as_dictated", "reversed")
                   and len(x["long"]) == 1 and len(x["short"]) == 1), None)
        assert lp, "no one-vs-one pair on the live book to test with"
        PN, L, S = lp["name"], lp["long"][0], lp["short"][0]
        for e in (L, S):
            if e in it:
                continue
            conn.execute("INSERT INTO entities VALUES (?, 'fx')", (e,))
            conn.execute("INSERT INTO prices VALUES (?, '2026-10-09', 100.0)", (e,))
            conn.execute("INSERT INTO estimates VALUES (?, 'consensus_yahoo', 'FY28', 'eps', '2026-10-09', 5.0)", (e,))
        conn.commit()

        # entries: refusals each name their reason
        for bad, why in [({"entity": "nope", "step": "qbuild", "note": "x"}, "dictated legs"),
                         ({"entity": L, "step": "bogus", "note": "x"}, "step"),
                         ({"entity": L, "step": "qbuild", "note": "  "}, "note is empty"),
                         ({"entity": L, "step": "price", "note": "x",
                           "data": {"juice_pct": "4%"}}, "must be a number")]:
            try:
                add_entry(conn, bad, today); raise AssertionError(f"accepted {bad}")
            except ValueError as e:
                assert why in str(e), (why, str(e)); ok += 1

        # latest row per step is live; history kept
        add_entry(conn, {"entity": L, "step": "price", "status": "partial",
                         "note": "first view", "data": {"juice_pct": 1.0}}, today)
        add_entry(conn, {"entity": L, "step": "price", "status": "done",
                         "note": "revised", "data": {"juice_pct": 2.0, "juice_low": -1, "juice_high": 4}}, today)
        # defaults=False: the real case builds on disk would otherwise lend
        # their base juice to this fixture through default_lean()
        v = view(conn, today, defaults=False)
        tm = next(s for s in v["stocks"] if s["entity"] == L)
        assert tm["juice"] == 2.0 and tm["steps"]["price"]["note"] == "revised" and len(tm["log"]) == 2; ok += 1
        assert tm["steps"]["priced"].get("auto") is True and tm["juice_source"] == "pm"; ok += 1

        # pair juice only when BOTH legs have juice
        p = next(x for x in v["pairs"] if x["name"] == PN)
        assert p["pair_juice"] is None and p["long_juice"] == 2.0; ok += 1

        # PM 2026-10-27: no lean -> the base is the default lean, labelled; a PM
        # lean always wins over a default (injected through the cache)
        pin = lambda b, lo, hi: {"bear": lo, "base": b, "bull": hi, "fy": "FY28",
                                 "price": 100.0, "price_date": today.isoformat(), "multiple": "P/E"}
        for e, val in ((S, 6.5), (L, 9.9)):
            _PIN[(e, today.isoformat())] = pin(val, round(val - 10, 2), round(val + 10, 2))
        vd = view(conn, today)
        lt = next(s for s in vd["stocks"] if s["entity"] == S)
        tm = next(s for s in vd["stocks"] if s["entity"] == L)
        assert lt["juice"] == 6.5 and lt["juice_source"] == "default_base"; ok += 1
        assert tm["juice"] == 2.0 and tm["juice_source"] == "pm"; ok += 1      # the PM's lean wins
        # PM 2026-11-12: the range is TODAY's bear/bull, not the logged one;
        # the PM's lean is never re-marked, and the logged range rides beside
        assert (tm["juice_low"], tm["juice_high"]) == (-0.1, 19.9), (tm["juice_low"], tm["juice_high"])
        assert tm["range_live"]["base"] == 9.9 and tm["range_logged"]["as_of"] == today.isoformat(); ok += 1
        # rejection: with defaults off (case_brief's pair context) nothing is re-marked
        tmo = next(s for s in view(conn, today, defaults=False)["stocks"] if s["entity"] == L)
        assert tmo["range_live"] is None and tmo["juice_low"] == (tmo["range_logged"] or {}).get("low"); ok += 1
        p = next(x for x in vd["pairs"] if x["name"] == PN)
        assert p["pair_juice"] == round(2.0 - 6.5, 2); ok += 1
        _PIN[(S, today.isoformat())] = None   # no build: still no juice, logged range kept
        assert next(s for s in view(conn, today)["stocks"] if s["entity"] == S)["juice"] is None; ok += 1

        # the range cache (2026-12-02): a same-day close revised IN PLACE must
        # move the key though MAX(rowid) does not (prices_io upserts), and the
        # cache holds one entry per stock, never one per superseded key
        k1, r1 = _range_key(conn, L, today), conn.execute("SELECT MAX(rowid) FROM prices").fetchone()[0]
        conn.execute("UPDATE prices SET close = close + 1 WHERE entity_id=? AND date="
                     "(SELECT MAX(date) FROM prices WHERE entity_id=?)", (L, L))
        assert conn.execute("SELECT MAX(rowid) FROM prices").fetchone()[0] == r1
        assert _range_key(conn, L, today) != k1; ok += 1
        assert _range_key(conn, L, today) == _range_key(conn, L, today); ok += 1      # stable when nothing moves
        assert _LIVE_RANGE and all(isinstance(k, str) for k in _LIVE_RANGE), list(_LIVE_RANGE)[:3]; ok += 1

        add_entry(conn, {"entity": S, "step": "price", "note": "short leg view",
                         "data": {"juice_pct": -1.5}}, today)
        p = next(x for x in view(conn, today)["pairs"] if x["name"] == PN)
        assert p["pair_juice"] == 3.5; ok += 1     # long +2.0 minus short -1.5

        # an agent's re-strike logs the RANGE only, after the PM's lean: the lean
        # must survive it (it used to fall to the default base) and the range moves
        add_entry(conn, {"entity": S, "step": "price", "status": "partial", "via": "agent:ltm-agent",
                         "note": "anchor re-struck", "data": {"juice_low": -4.0, "juice_high": 1.0}}, today)
        lt = next(s for s in view(conn, today)["stocks"] if s["entity"] == S)
        assert lt["juice"] == -1.5 and lt["juice_source"] == "pm" and lt["juice_low"] == -4.0; ok += 1
        assert lt["steps"]["price"]["status"] == "done"; ok += 1                   # a live lean keeps the step done
        add_entry(conn, {"entity": S, "step": "price", "note": "PM drops the lean",
                         "data": {"clear_lean": True}}, today)
        lt = next(s for s in view(conn, today, defaults=False)["stocks"] if s["entity"] == S)
        assert lt["juice"] is None and lt["juice_source"] is None; ok += 1         # an explicit clear clears
        add_entry(conn, {"entity": S, "step": "price", "status": "partial", "via": "agent:ltm-agent",
                         "note": "range only", "data": {"juice_low": -4.0, "juice_high": 1.0}}, today)
        lt = next(s for s in view(conn, today, defaults=False)["stocks"] if s["entity"] == S)
        assert lt["steps"]["price"]["status"] == "partial"; ok += 1                # no lean: a range stays partial

        # roster is the dictated legs, every one mapped, sides from the dictation
        r = roster()
        assert len(r) == expected_legs(), (len(r), expected_legs())
        assert all(x["side"] != "both" for x in r), [x["entity"] for x in r if x["side"] == "both"]
        assert next(x for x in r if x["entity"] == L)["side"] == "long"
        assert next(x for x in r if x["entity"] == S)["side"] == "short"; ok += 1
        # the HELD side wins (PM 2026-11-07), on a fixture dictation so the
        # test does not depend on today's pairs: A and B held the other way
        # round reverse A_B; C long beside a D that went long breaks C_D
        fx = {"ticker_map": {"A": "a", "B": "b", "C": "c", "D": "d"},
              "pairs": {"G": [{"name": "A_B", "long": ["A"], "short": ["B"]},
                              {"name": "C_D", "long": ["C"], "short": ["D"]}]}}
        hs = {"A": "S", "B": "L", "C": "L", "D": "L"}
        rf = {x["entity"]: x for x in roster(fx, sides=hs)}
        assert rf["a"]["side"] == "short" and rf["a"]["dictated_side"] == "long"
        assert rf["c"]["side"] == "long" and "dictated_side" not in rf["c"]
        dp = {p["name"]: p for p in dictated_pairs(fx, sides=hs)}
        assert dp["A_B"]["direction"] == "reversed" and dp["A_B"]["long"] == ["b"]
        assert dp["C_D"]["direction"] == "broken" and dp["C_D"]["short"] == []; ok += 1
        # Fixture configs carry their own held sides: with none, roster() and
        # expected_legs() read the LIVE book and add its IMS tag pairs (PM
        # 2026-11-24), so a 3-leg fixture counted 33.
        FXS = {"A": "L", "B": "S", "C": "L"}
        # cash names off (PM 2026-10-27), Syrma kept; the count follows the exclusion
        fx = {"ticker_map": {"A": "a", "B": "b", "C": "c"},
              "pairs": {"G": [{"name": "A_B", "long": ["A"], "short": ["B"]},
                              {"name": "C_B", "long": ["C"], "short": ["B"]}]}}
        assert [x["entity"] for x in roster(fx, sides=FXS)] == ["a", "b", "c"] and expected_legs(fx, sides=FXS) == 3; ok += 1
        fx["analysis_exclude"] = {"C": "cash"}
        assert [x["entity"] for x in roster(fx, sides=FXS)] == ["a", "b"] and expected_legs(fx, sides=FXS) == 2; ok += 1
        # a coverage name (2026-11-09): on the roster with side "coverage", no
        # pair, its own group; counted by expected_legs; never in dictated_pairs
        fx["ticker_map"]["P"] = "p"; fx["analysis_coverage"] = [{"token": "P", "group": "POWER"}]
        rp = roster(fx, sides=FXS)
        assert [x["entity"] for x in rp] == ["a", "b", "p"] and expected_legs(fx, sides=FXS) == 3
        assert rp[-1]["side"] == "coverage" and rp[-1]["pairs"] == [] and rp[-1]["group"] == "POWER"
        assert coverage_groups(fx) == ["POWER"]
        assert all("p" not in p["long"] + p["short"] for p in dictated_pairs(fx, sides=FXS)); ok += 1
        fx["analysis_coverage"] = [{"token": "C", "group": "POWER"}]           # an excluded token stays excluded
        assert [x["entity"] for x in roster(fx, sides=FXS)] == ["a", "b"] and expected_legs(fx, sides=FXS) == 2; ok += 1
        live = {x["token"] for x in r}
        assert "SYRMA" in live and not live & {"DALBHARA", "LTTS"}, live; ok += 1
        # a group's rows are contiguous (2026-11-12): a lone leg appended last
        # must not open a second heading for its group. Fixture: a retired
        # pair in G leaves C held alone, with group H dictated after it.
        fx = {"ticker_map": {"A": "a", "B": "b", "C": "c", "D": "d", "E": "e"},
              "pairs": {"G": [{"name": "A_B", "long": ["A"], "short": ["B"]},
                              {"name": "C_B", "long": ["C"], "short": ["B"], "until": "2000-01-01"}],
                        "H": [{"name": "D_E", "long": ["D"], "short": ["E"]}]}}
        rg = roster(fx, sides={"A": "L", "B": "S", "C": "L", "D": "L", "E": "S"})
        assert [x["entity"] for x in rg] == ["a", "b", "c", "d", "e"], [x["entity"] for x in rg]
        assert rg[2]["unpaired"] == "C_B" and rg[2]["group"] == "G"
        gs = [x["group"] for x in r]
        assert len([i for i in range(len(gs)) if i == 0 or gs[i] != gs[i - 1]]) == len(set(gs)), gs; ok += 1
        conn.close()
    finally:
        ca.SHARE_ACTIONS.clear()
        ca.SHARE_ACTIONS.update(live_actions)
        os.unlink(tmp.name)
    print(f"analysis selftest: {ok} checks passed")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--add", help="JSON entry: entity, step, status, note, data, as_of")
    ap.add_argument("--show", help="print one stock's live checks and log")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    if a.add:
        conn = connect()
        rid = add_entry(conn, json.loads(a.add))
        print(f"logged #{rid}")
        a.show = a.show or json.loads(a.add)["entity"]
        conn.close()
    if a.show:
        s = next((x for x in view()["stocks"] if x["entity"] == a.show), None)
        if not s:
            sys.exit(f"{a.show!r} is not one of the dictated legs")
        print(f"{s['name']} ({s['side']}, {s['group']})  juice: {s['juice']}")
        for k, lbl in STEPS:
            st_ = s["steps"][k]
            print(f"  [{st_['status']:7s}] {lbl}: {st_.get('note') or ('auto' if st_.get('auto') else '')}")
        for e in s["log"]:
            print(f"    {e['as_of']} {e['step']:7s} {e['note']}")


if __name__ == "__main__":
    main()

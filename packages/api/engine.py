"""Structured results for the API — specs + PM overrides, scored.

Wraps bridge.py rather than refactoring it, so the CLI keeps working unchanged.

THE OVERRIDE MERGE IS THE POINT. YAML is the checked-in baseline; the desk's
corrections live in the `overrides` table and are applied on top at read time.
Nothing rewrites a spec file, so the analyst's original stays diffable and a
bad input is one DELETE away from reverting.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
DB = REPO / "data" / "ims.db"
sys.path.insert(0, str(REPO / "packages" / "score"))

from bridge import (  # noqa: E402
    load_specs, load_scoring, load_accumulation, run_bridge, shocks_from_store,
    _series_in_store,
)
from scoring import score as to_score  # noqa: E402
sys.path.insert(0, str(REPO / "packages" / "adapters"))
from vault_oi import raw_pct_3m  # noqa: E402  — one percentile definition


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


# ---- why the Book tab took 3.3s, and the two fixes (2026-11-14) -------------
# PM: "the frontend is too bulky to load, specially the book tab. Is it because
# we have the excel loaded there?" It was NOT the Excel viewer: /api/book_model
# is fetched only when "View model" is clicked. Measured in the browser, the
# tab waited 3.3s on /api/book alone, which recomputed VaR (46 snapshot
# replays), Kelly, grading and sector_rel on every visit, and parsed
# specs/book.yaml ~20 times with PyYAML's pure-Python parser along the way.
#
# 1. YAML. In this process every yaml.safe_load parses with libyaml's C parser
#    and parses a given TEXT once. Keyed on the text itself, so an edited file
#    is new text and re-parses; the caller gets a deep copy, so a caller that
#    mutates its config cannot change the next caller's. Checked before
#    switching: SafeLoader and CSafeLoader agree on all 17 spec files.
try:
    import copy as _copy
    import yaml as _yaml
    if getattr(_yaml, "CSafeLoader", None) is not None and not getattr(_yaml.safe_load, "_ims_fast", False):
        _YAML_MEMO: dict = {}
        _py_safe_load = _yaml.safe_load

        def _fast_safe_load(stream):
            text = stream.read() if hasattr(stream, "read") else stream
            if not isinstance(text, str):
                return _py_safe_load(text)
            if text not in _YAML_MEMO:
                if len(_YAML_MEMO) > 256:
                    _YAML_MEMO.clear()
                _YAML_MEMO[text] = _yaml.load(text, Loader=_yaml.CSafeLoader)
            return _copy.deepcopy(_YAML_MEMO[text])
        _fast_safe_load._ims_fast = True
        _yaml.safe_load = _fast_safe_load
except ImportError:                                   # pragma: no cover
    pass


# 2. The Book payloads are cached until an INPUT changes. The stamp hashes
#    (path, mtime, size) of every file under specs/, data/book/ and
#    data/analysis/ (case files, models, Excel's ~$ lock file), plus ims.db and
#    its WAL, plus today's date. A hash rather than the newest mtime, because a
#    DELETED file (the lock file going away when a workbook closes) moves no
#    mtime. The stamp is taken BEFORE computing, so a write that lands mid-
#    compute makes the next request recompute rather than keep a stale answer.
#    Costs ~40ms a request. serve.py warms the defaults in the background.
import datetime as _dt
import hashlib as _hashlib
import os as _os

_BOOK_MEMO: dict = {}
_BOOK_ROOTS = (REPO / "specs", REPO / "data" / "book", REPO / "data" / "analysis")


def book_inputs_stamp() -> str:
    h = _hashlib.blake2b(digest_size=16)
    h.update(_dt.date.today().isoformat().encode())
    # The DB by mtime and size; the WAL by SIZE and HEADER only, never mtime.
    # Corrected 2026-12-14 (PM: "loading the book tab is taking too long"):
    # SQLite touches ims.db-wal's mtime whenever the last connection closes,
    # even after a pure read (measured: four GETs to /api/overview, /api/oi,
    # /api/sector, /api/morning moved it, the DB untouched). So every click
    # anywhere on the page invalidated the whole Book cache, the next Book
    # request recomputed ~11s cold, and the minute-warmer re-ran everything in
    # a thread that held the GIL against live requests. A real write grows the
    # WAL (size) or checkpoints it (the DB's own mtime moves), and a WAL reset
    # rewrites its header salts, so content changes are still caught.
    try:
        st = DB.stat()
        h.update(f"{DB.name}|{st.st_mtime_ns}|{st.st_size}\n".encode())
    except OSError:
        pass
    # A MISSING WAL and an EMPTY one are the same state: SQLite deletes the
    # file when the last connection closes and recreates it (size 0) on the
    # next open, so existence flips with every request on its own.
    wal = DB.with_name(DB.name + "-wal")
    try:
        with open(wal, "rb") as fh:
            head = fh.read(32)
        size = wal.stat().st_size
    except OSError:
        head, size = b"", 0
    h.update(f"wal|{size}|".encode() + head + b"\n")
    for root in _BOOK_ROOTS:
        for dp, dn, fn in _os.walk(root):
            dn.sort()
            for f in sorted(fn):
                try:
                    st = _os.stat(_os.path.join(dp, f))
                except OSError:
                    continue
                h.update(f"{dp}/{f}|{st.st_mtime_ns}|{st.st_size}\n".encode())
    return h.hexdigest()


_BOOK_LOCKS: dict = {}
_BOOK_LOCKS_GUARD = __import__("threading").Lock()


def _book_memo(key, compute):
    """One computation per key at a time (2026-12-14): a click that lands
    while the warmer is mid-compute waits for that result instead of starting
    a second copy of it beside the first."""
    stamp = book_inputs_stamp()
    hit = _BOOK_MEMO.get(key)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    with _BOOK_LOCKS_GUARD:
        lock = _BOOK_LOCKS.setdefault(key, __import__("threading").Lock())
    with lock:
        hit = _BOOK_MEMO.get(key)
        if hit is not None and hit[0] == stamp:
            return hit[1]
        val = compute()
        if not (isinstance(val, dict) and val.get("error")):
            _BOOK_MEMO[key] = (stamp, val)
        return val


def book_warm() -> None:
    """Recompute the Book tab's default payloads if their inputs moved.
    serve.py calls this at boot and every minute, so the PM's click finds them
    ready. A failure here is only a cold cache, never an error on the page."""
    for key, fn in ((("book", None), lambda: _book_view(None)),
                    (("index", "5y"), lambda: _book_index("5y")),
                    (("analysis",), _book_analysis),
                    (("factors",), _book_factors)):
        try:
            _book_memo(key, fn)
        except Exception:                             # noqa: BLE001
            pass


def active_overrides(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM overrides WHERE active=1 ORDER BY created_at DESC")]


def apply_overrides(entities: dict, fins: dict, conn) -> list[dict]:
    """Mutate specs in memory with active overrides. Returns what was applied."""
    applied = []
    for o in active_overrides(conn):
        eid, scope, item, field, val = (o["entity_id"], o["scope"], o["item"],
                                        o["field"], o["value_num"])
        if scope == "financial":
            if eid in fins:
                fins[eid][field] = val
                applied.append(o)
            continue
        ent = entities.get(eid)
        if not ent:
            continue
        for line in ent.get("outputs" if scope == "output" else "inputs") or []:
            if line.get("item") == item:
                line[field] = val
                applied.append(o)
    return applied


def compute(peer_group: str, window: int = 30, materiality: float = 0.015) -> dict:
    entities, units, fin = load_specs()
    fins = fin["companies"]
    conn = connect()
    applied = apply_overrides(entities, fins, conn)

    acc, hl = load_accumulation()
    shocks, detail, as_of, fx = shocks_from_store(window, None, acc, hl)
    usdinr = fx or fin["usdinr"]
    available = set(shocks) | _series_in_store()
    form, k, p = load_scoring()

    rows = []
    for ent in sorted(entities.values(), key=lambda e: e["id"]):
        if ent.get("peer_group") != peer_group:
            continue
        f = fins.get(ent["id"], {})
        r = run_bridge(ent, shocks, units, f.get("base_ebitda", 0), usdinr,
                       available)
        pct = r["pct_of_ebitda"]
        r["score"] = (to_score(pct, k, form, p)
                      if (pct is not None and r["coverage_ok"]) else None)
        if not r["coverage_ok"]:
            r["verdict"] = f"no bridge ({r['n_priced']}/{r['n_total']} priced)"
        elif pct is None:
            r["verdict"] = "no denominator"
        elif abs(pct) < materiality:
            r["verdict"] = "immaterial"
        else:
            r["verdict"] = "positive" if pct > 0 else "negative"
        r["name"] = ent.get("name", ent["id"])
        r["base_ebitda"] = f.get("base_ebitda")
        rows.append(r)

    pairs = []
    scored = [r for r in rows if r["score"] is not None]
    for i in range(len(scored)):
        for j in range(i + 1, len(scored)):
            a, b = scored[i], scored[j]
            d = a["pct_of_ebitda"] - b["pct_of_ebitda"]
            lng, sht = (a, b) if d > 0 else (b, a)
            pairs.append({
                "long": lng["entity"], "short": sht["entity"],
                "pct_spread": abs(d),
                "pair_score": to_score(abs(d), k, form, p),
                "naive_diff": abs(lng["score"] - sht["score"]),
            })
    pairs.sort(key=lambda x: -x["pair_score"])

    # Only the series this peer group actually CONSUMES. Equity closes are in
    # the same store but are not price_links for anything — they are what the
    # bridge is trying to explain, not an input to it. Listing them as
    # "drivers" invites reading a stock move as a cause of its own score.
    def in_group(ent: dict) -> bool:
        if ent.get("peer_group") == peer_group:
            return True
        # A reporting unit has no peer_group of its own; it belongs wherever its
        # PARENT sits. Without the parent check, novelis leaked its LME line
        # into the zinc group's drivers.
        parent = entities.get(ent.get("parent_id") or "")
        return bool(parent) and parent.get("peer_group") == peer_group

    used = set()
    for ent in entities.values():
        if not in_group(ent):
            continue
        for line in (ent.get("outputs") or []) + (ent.get("inputs") or []):
            if line.get("price_link"):
                used.add(line["price_link"])

    drivers = [{"series": e, "from": d[1], "to": d[3], "from_date": d[0],
                "to_date": d[2], "pct": d[4], "stale_days": d[5],
                "origin": d[6]}
               for e, d in sorted(detail.items()) if e in shocks and e in used]

    conn.close()
    return {
        "peer_group": peer_group, "as_of": as_of, "window": window,
        "usdinr": usdinr, "rows": rows, "pairs": pairs, "drivers": drivers,
        "overrides_applied": len(applied),
        "scoring": {"form": form, "k": k, "p": p},
    }


def inputs_for_ui() -> list[dict]:
    """Every editable number, with spec value, active override and provenance."""
    entities, _units, fin = load_specs()
    fins = fin["companies"]
    conn = connect()
    ovr = {(o["entity_id"], o["scope"], o["item"], o["field"]): o
           for o in active_overrides(conn)}
    conn.close()

    out = []
    for ent in sorted(entities.values(), key=lambda e: e["id"]):
        eid = ent["id"]
        if not ent.get("peer_group") and not ent.get("outputs"):
            continue
        f = fins.get(eid, {})
        if "base_ebitda" in f:
            key = (eid, "financial", None, "base_ebitda")
            o = ovr.get(key)
            out.append({
                "entity_id": eid, "scope": "financial", "item": None,
                "field": "base_ebitda", "label": "Base EBITDA (INR cr)",
                "spec_value": f["base_ebitda"],
                "override": o["value_num"] if o else None,
                "override_id": o["id"] if o else None,
                "note": o["note"] if o else None,
                "verify": f.get("verify", "pending"),
                "source_note": (f.get("source_note") or "").strip(),
            })
        for scope, lines in (("output", ent.get("outputs") or []),
                             ("input", ent.get("inputs") or [])):
            for ln in lines:
                fields = (["volume", "asp_premium"] if scope == "output"
                          else ["intensity", "market_pct", "basis_pass_through"])
                for fld in fields:
                    if fld not in ln:
                        continue
                    key = (eid, scope, ln["item"], fld)
                    o = ovr.get(key)
                    out.append({
                        "entity_id": eid, "scope": scope, "item": ln["item"],
                        "field": fld, "label": f"{ln['item']} · {fld}",
                        "spec_value": ln[fld],
                        "override": o["value_num"] if o else None,
                        "override_id": o["id"] if o else None,
                        "note": o["note"] if o else None,
                        "verify": ln.get("verify", "pending"),
                        "source_note": (ln.get("source_note") or "").strip(),
                    })
    return out


OI_PCT_SESSIONS = 42   # Positioning percentile window, ~2 months of sessions


def oi_snapshot() -> list[dict]:
    conn = connect()
    rows = [dict(r) for r in conn.execute(
        "SELECT o.* FROM oi o JOIN (SELECT entity_id, MAX(date) d FROM oi "
        "GROUP BY entity_id) m ON o.entity_id=m.entity_id AND o.date=m.d "
        "ORDER BY o.entity_id")]
    # Sector + display name: specs first (modelled names), then the entities
    # table (OI-only names — IT since 2026-08-31 — whose rows vault_oi
    # ensure-inserts with the vault folder name and sector), then "other" so
    # nothing ever vanishes from the Positioning tab for want of a label.
    try:
        entities, _u, _f = load_specs()
    except Exception:
        entities = {}
    db_ent = {r["id"]: r for r in conn.execute(
        "SELECT id, name, sector FROM entities")}
    for r in rows:
        e = entities.get(r["entity_id"]) or {}
        d = dict(db_ent.get(r["entity_id"]) or {})
        r["sector"] = e.get("sector") or d.get("sector") or "other"
        r["name"] = e.get("name") or d.get("name") or r["entity_id"]
    for r in rows:
        hist = conn.execute(
            "SELECT date, oi FROM oi WHERE entity_id=? ORDER BY date",
            (r["entity_id"],)).fetchall()
        r["spark"] = [h[1] for h in hist][-60:]
        # The 3m percentile is RECOMPUTED here from the same rows the chart
        # draws, not trusted from the stored column (PM 2026-09-15: raw 3m
        # rank, never the vault's cycle-normalised frontmatter). The loader
        # writes the same number, but a stored value can outlive the rows it
        # was ranked against — Dalmia carried a frontmatter 46th on rows whose
        # OI is NULL because the vault file stopped at 25-Aug. Same rule as
        # vault_oi.raw_pct_3m, one definition: strict-below over the last 63
        # sessions. NULL latest OI ⇒ no rank, not a stale one.
        # WINDOW CUT TO 2 MONTHS (PM, 2026-09-30: "measure the % for rolling
        # 2 months"): 42 sessions, same strict-below rule. The STORED
        # oi.oi_percentile column is still the loader's 63-session rank and
        # is rendered nowhere; this displayed number is not that column.
        r["oi_percentile"] = raw_pct_3m(
            [{"oi": h[1]} for h in reversed(hist)], n=OI_PCT_SESSIONS)
        r["oi_pct_sessions"] = OI_PCT_SESSIONS
    conn.close()
    # Options columns (2026-09-30): ATM IV + its 1y percentile. The row's mini
    # chart was the 60-session weighted average range until 2026-11-15; it is
    # now the front expiry's call/put OI by strike (`strk`), PM: "just simply
    # have the normal graph of call/put OI at each strike".
    for r in rows:
        o = options_series(r["entity_id"])
        if not o or not o.get("dates"):
            r["opt"] = None
            continue
        r["opt"] = {k: o[k] for k in ("symbol", "iv_now", "iv_exp_now",
                                      "iv_pctile", "iv_n", "iv_lo", "iv_hi",
                                      "iv_min_obs")}
        r["opt"]["date"] = o["dates"][-1]
        r["opt"]["strk"] = _strike_mini(option_strikes(r["entity_id"]))
    return rows


def oi_history(entity_id: str) -> dict:
    """Full daily OI + futures-price series for ONE name — the Positioning
    tab's expandable OI-vs-time chart (the Sensibull grammar: OI area against
    the price line, so buildup is visible as a relation rather than a label).

    Whole history on purpose: ~100 rows per name today, a few KB. Windowing
    belongs in the client, which already has the data to do it."""
    conn = connect()
    rows = [{"date": r["date"], "oi": r["oi"], "price": r["price"]}
            for r in conn.execute(
                "SELECT date, oi, price FROM oi WHERE entity_id=? "
                "ORDER BY date", (entity_id,))]
    ent = conn.execute("SELECT name FROM entities WHERE id=?",
                       (entity_id,)).fetchone()
    lot = conn.execute(
        "SELECT lot_size FROM oi WHERE entity_id=? AND lot_size IS NOT NULL "
        "ORDER BY date DESC LIMIT 1", (entity_id,)).fetchone()
    conn.close()
    # Display name: specs first, entities second — the same resolution
    # oi_snapshot uses. Modelled names store their SLUG in entities.name;
    # only the OI-only names (IT) carry a display name there.
    try:
        entities, _u, _f = load_specs()
    except Exception:
        entities = {}
    name = ((entities.get(entity_id) or {}).get("name")
            or (ent["name"] if ent else None) or entity_id)
    return {
        "entity_id": entity_id,
        "name": name,
        "lot_size": (lot["lot_size"] if lot else None),
        "rows": rows,
        # Options layer (2026-09-30) rides on the SAME route, so the vault
        # copy's per-id oi_history bake carries it with no new enumeration.
        # Since 2026-11-15 the page draws only its IV from `options`; the
        # chart is call/put OI by strike, from `strikes`.
        "options": options_series(entity_id),
        "strikes": option_strikes(entity_id),
    }


def option_strikes(entity_id: str) -> dict | None:
    """Call and put OI at each strike, LATEST session, every live expiry —
    the plain OI-by-strike chart (PM, 2026-11-15: "instead of the weighted
    average of the options OI, just simply have the normal graph of call/put
    OI at each strike"). fo_option_strikes is rolling (fo_options.STRIKE_KEEP
    sessions), so only the newest date is ever drawn; OI is SHARES, and the
    day's change rides along for the hover. No split restatement: one date
    cannot straddle an action."""
    sym = _nse_symbol(entity_id)
    if not sym:
        return None
    conn = connect()
    try:
        d = conn.execute("SELECT MAX(date) FROM fo_option_strikes WHERE symbol=?",
                         (sym,)).fetchone()[0]
        if not d:
            conn.close()
            return {"symbol": sym, "date": None, "expiries": []}
        rows = conn.execute(
            "SELECT expiry, strike, call_oi, put_oi, call_chg, put_chg FROM "
            "fo_option_strikes WHERE symbol=? AND date=? ORDER BY expiry, strike",
            (sym, d)).fetchall()
        meta = {r["expiry"]: r for r in conn.execute(
            "SELECT expiry, fut, spot, lot FROM fo_options WHERE symbol=? AND date=?",
            (sym, d))}
    except sqlite3.OperationalError:          # table not created yet
        conn.close()
        return {"symbol": sym, "date": None, "expiries": []}
    conn.close()
    exps: dict[str, dict] = {}
    for r in rows:
        e = exps.setdefault(r["expiry"], {"expiry": r["expiry"], "k": [], "c": [],
                                          "p": [], "cc": [], "pc": []})
        e["k"].append(r["strike"]); e["c"].append(r["call_oi"])
        e["p"].append(r["put_oi"]); e["cc"].append(r["call_chg"])
        e["pc"].append(r["put_chg"])
    spot = lot = None
    for e in exps.values():
        m = meta.get(e["expiry"])
        e["fut"] = m["fut"] if m else None
        spot = spot or (m["spot"] if m else None)
        lot = lot or (m["lot"] if m else None)
    return {"symbol": sym, "date": d, "spot": spot, "lot": lot,
            "expiries": sorted(exps.values(), key=lambda e: e["expiry"])}


STRIKE_MINI_BAND = 0.15   # the row's mini profile: strikes within 15% of futures


def _strike_mini(s: dict | None) -> dict | None:
    """Front expiry's profile for the Positioning row, cut to strikes within
    STRIKE_MINI_BAND of its futures (spot when no future is listed)."""
    if not s or not s.get("expiries"):
        return None
    e = s["expiries"][0]
    ref = e.get("fut") or s.get("spot")
    keep = [i for i, k in enumerate(e["k"])
            if not ref or abs(k / ref - 1) <= STRIKE_MINI_BAND]
    if not keep:
        return None
    co, po = sum(e["c"]), sum(e["p"])
    return {"date": s["date"], "expiry": e["expiry"], "fut": ref,
            "k": [e["k"][i] for i in keep], "c": [e["c"][i] for i in keep],
            "p": [e["p"][i] for i in keep],
            "pcr": round(po / co, 2) if co else None}


# ---------------------------------------------------------------------------
# OPTIONS — weighted average range + ATM IV, the Positioning tab (2026-09-30)
# ---------------------------------------------------------------------------
# PM: "Let the futures remain there, just add the weighted average graph.
# Include IV %ile." Data: fo_options (packages/adapters/fo_options.py).
#
# WEIGHTED AVERAGE RANGE, per session: every live expiry POOLED by OI —
# call line Σ(strike × call OI) / Σ call OI, put line likewise — against the
# FRONT expiry's futures. Pooled rather than one expiry because a single
# contract's series ends at its expiry and restarts thin in the next; the
# pooled line is continuous across rolls.
#
# IV: the ATM IV of the front expiry, ROLLED to the next once <= IV_ROLL_DAYS
# calendar days remain — a contract in its last week has almost no time value
# and its ATM IV swings on a few paise of premium. The expiry actually used
# is returned beside every point. IV percentile = share of the trailing
# IV_WINDOW sessions' IVs strictly below today's (the raw_pct_3m convention),
# withheld under IV_MIN_OBS readings: a rank over a month is not a 1-year
# percentile and must not be printed as one.
IV_ROLL_DAYS = 7
IV_WINDOW = 252
IV_MIN_OBS = 60
_SPLIT_RATIOS = (1.5, 2, 2.5, 3, 4, 5, 10)
# NSE symbol renames: the bhavcopy files history under the OLD ticker. LTM
# (LTIMindtree, renamed "LTM Limited") is LTIM through 2026-02-26 and LTM from
# 2026-02-27 — checked for date overlap before joining (none). Without this
# the IV percentile ran on 144 sessions instead of 270.
_SYMBOL_PREDECESSORS = {"LTM": ["LTIM"]}


def _nse_symbol(entity_id: str) -> str | None:
    """entity_id -> NSE symbol via yahoo_prices.CANDIDATES (.NS), the repo's
    existing id->ticker source of truth. Verified 2026-09-30 for all 30
    Positioning names against the fo_oi roster."""
    try:
        sys.path.insert(0, str(REPO / "packages" / "adapters"))
        from yahoo_prices import CANDIDATES
    except Exception:
        return None
    for c in CANDIDATES.get(entity_id) or []:
        t = c[0] if isinstance(c, tuple) else c
        if isinstance(t, str) and t.endswith(".NS"):
            return t[:-3]
    # OI-only names with no Yahoo candidate (the four renewable-equipment
    # names, 2026-11-20) carry their NSE symbol in vault_oi.BHAVCOPY.
    try:
        from vault_oi import BHAVCOPY
        return BHAVCOPY[entity_id][0] if entity_id in BHAVCOPY else None
    except Exception:
        return None


def options_series(entity_id: str) -> dict | None:
    sym = _nse_symbol(entity_id)
    if not sym:
        return None
    conn = connect()
    try:
        syms = [sym] + _SYMBOL_PREDECESSORS.get(sym, [])
        rows = conn.execute(
            "SELECT date, expiry, fut, spot, lot, call_oi, call_wtd, put_oi, "
            "put_wtd, atm_strike, atm_iv FROM fo_options WHERE symbol IN (%s) "
            "ORDER BY date, expiry" % ",".join("?" * len(syms)),
            syms).fetchall()
    except sqlite3.OperationalError:      # table not created yet
        rows = []
    conn.close()
    if not rows:
        return {"symbol": sym, "dates": []}

    import datetime as _dt
    by_date: dict[str, list] = {}
    for r in rows:
        by_date.setdefault(r["date"], []).append(r)
    dates = sorted(by_date)
    fut, call, put, spot, lot, iv, iv_exp, iv_k = [], [], [], [], [], [], [], []
    for d in dates:
        ex = by_date[d]                                  # sorted by expiry
        front = next((e for e in ex if e["fut"]), None)
        cs = sum(e["call_wtd"] * e["call_oi"] for e in ex if e["call_wtd"])
        co = sum(e["call_oi"] for e in ex if e["call_wtd"])
        ps = sum(e["put_wtd"] * e["put_oi"] for e in ex if e["put_wtd"])
        po = sum(e["put_oi"] for e in ex if e["put_wtd"])
        fut.append(front["fut"] if front else None)
        call.append(cs / co if co else None)
        put.append(ps / po if po else None)
        spot.append(ex[0]["spot"]); lot.append(ex[0]["lot"])
        d0 = _dt.date.fromisoformat(d)
        pick = next((e for e in ex if (_dt.date.fromisoformat(e["expiry"])
                                       - d0).days > IV_ROLL_DAYS), None)
        iv.append(pick["atm_iv"] * 100 if pick and pick["atm_iv"] else None)
        iv_exp.append(pick["expiry"] if pick else None)
        iv_k.append(pick["atm_strike"] if pick else None)

    # Splits/bonuses (the guide's rule): spot falls by a clean ratio WHILE the
    # lot rises -> restate every earlier strike/price in today's terms. IV is
    # a ratio and needs no restatement.
    adj = None
    fac = [1.0] * len(dates)
    for i in range(1, len(dates)):
        s0, s1, l0, l1 = spot[i - 1], spot[i], lot[i - 1], lot[i]
        if s0 and s1 and l0 and l1 and l1 > l0:
            rr = s0 / s1
            fx = next((x for x in _SPLIT_RATIOS if abs(rr / x - 1) < 0.12), None)
            if rr > 1.4 and fx:
                for j in range(i):
                    fac[j] *= fx
                adj = {"date": dates[i], "ratio": fx}
    rd = lambda v, f: None if v is None else round(v / f, 2)
    fut = [rd(v, f) for v, f in zip(fut, fac)]
    call = [rd(v, f) for v, f in zip(call, fac)]
    put = [rd(v, f) for v, f in zip(put, fac)]
    iv = [None if v is None else round(v, 2) for v in iv]
    # CONFIRMED CORPORATE ACTIONS BLANK THE IV OF THE SESSION BEFORE THEM.
    # Measured 2026-09-30: VEDL 2026-04-29, the eve of the demerger, solved
    # to 2.1% ATM IV (fut == spot == 773.55, premiums priced for the NSE
    # contract adjustment, not for volatility) — it set the 1y LOW of VEDL's
    # range, beside a true floor near 15%. Only the hand-verified allow-list
    # is used (core/corporate_actions), never a jump scan: a wrong entry would
    # silently delete a real reading.
    try:
        sys.path.insert(0, str(REPO / "packages" / "core"))
        from corporate_actions import CONFIRMED_ACTIONS
        acts = sorted(CONFIRMED_ACTIONS.get(entity_id) or {})
    except Exception:
        acts = []
    # The eve was not alone: 28-Apr read 10.9%, 27-Apr 13.7%. Any contract
    # whose expiry SPANS the action is priced across the adjustment, so the
    # rule is "the IV expiry straddles a confirmed action", not "the eve".
    for a in acts:
        for i, d in enumerate(dates):
            if iv_exp[i] and d < a <= iv_exp[i]:
                iv[i] = None

    cur = iv[-1]
    win = [v for v in iv[-IV_WINDOW:] if v is not None]
    pct = None
    if cur is not None and len(win) >= IV_MIN_OBS:
        pct = round(100.0 * sum(1 for v in win if v < cur) / len(win), 1)
    return {
        "symbol": sym, "dates": dates, "fut": fut, "call": call, "put": put,
        "iv": iv, "iv_exp": iv_exp, "iv_strike": iv_k, "adj": adj,
        "iv_now": cur, "iv_exp_now": iv_exp[-1], "iv_pctile": pct,
        "iv_n": len(win), "iv_lo": min(win) if win else None,
        "iv_hi": max(win) if win else None,
        "iv_window": IV_WINDOW, "iv_min_obs": IV_MIN_OBS,
        "iv_roll_days": IV_ROLL_DAYS,
    }


def guidance_rows() -> list[dict]:
    import math
    conn = connect()
    rows = []
    for g in conn.execute(
            "SELECT * FROM guidance WHERE status='open' ORDER BY entity_id"):
        ev = conn.execute(
            "SELECT direction, weight, quote, as_of FROM guidance_evidence "
            "WHERE guidance_id=? ORDER BY as_of", (g["id"],)).fetchall()
        lo = 0.0
        for d, w, _q, _a in ev:
            lo += d * w * 1.2
        conf = 1 / (1 + math.exp(-lo))
        rows.append({
            "entity_id": g["entity_id"], "period": g["period"],
            "metric": g["metric"], "unit": g["unit"], "quote": g["quote"],
            "target": (f"{g['target_low']:g}-{g['target_high']:g}"
                       if g["target_type"] == "range"
                       else (f"{g['target_value']:g}"
                             if g["target_value"] is not None else "—")),
            "n_for": sum(1 for d, _, _, _ in ev if d > 0),
            "n_against": sum(1 for d, _, _, _ in ev if d < 0),
            "confidence": conf, "p4": 1 + 4 * conf,
            "evidence": [{"direction": d, "weight": w, "quote": q, "as_of": a}
                         for d, w, q, a in ev],
        })
    conn.close()
    return rows


def set_override(entity_id: str, scope: str, item, field: str,
                 value: float, note: str, prev: float | None) -> int:
    conn = connect()
    conn.execute(
        "UPDATE overrides SET active=0 WHERE entity_id=? AND scope=? "
        "AND IFNULL(item,'')=IFNULL(?,'') AND field=? AND active=1",
        (entity_id, scope, item, field))
    from datetime import datetime, timezone
    cur = conn.execute(
        "INSERT INTO overrides (entity_id,scope,item,field,value_num,"
        "prev_value,note,author,created_at,active) VALUES (?,?,?,?,?,?,?,?,?,1)",
        (entity_id, scope, item, field, value, prev, note, "pm",
         datetime.now(timezone.utc).isoformat(timespec="seconds")))
    conn.commit()
    rid = cur.lastrowid
    conn.close()
    return rid


def clear_override(override_id: int) -> None:
    conn = connect()
    conn.execute("UPDATE overrides SET active=0 WHERE id=?", (override_id,))
    conn.commit()
    conn.close()

def power_watch() -> dict:
    """The Power tab's three tracked series: demand, IEX price, India 10Y.

    PM 2026-12-10 / 11: "2 major things we track: india interest rates and
    power demand", then, after IEX was tested, "track all three". Reads
    `power_series` (packages/adapters/power_watch.py), never `prices`.

    TRACKED, NOT SIZED. The sensitivity test (weekly, Apr-23..Dec-26, the 12
    power names on Nifty + each factor) found nothing usable: demand and the
    10Y add <=4% R2 over Nifty; IEX moves every name the same way but JSW
    Energy, the merchant earner, not at all. So no beta is served, and the
    note says so on every render.

    YoY IS MEASURED 364 DAYS BACK, not one calendar year: same weekday, so a
    Sunday is never set against a Monday (demand runs ~6% lower on Sundays).
    """
    conn = connect()
    try:
        have = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                            "AND name='power_series'").fetchone()
        if not have:
            return {"state": "no_data", "note": "power_series not created yet: "
                    "run packages/adapters/power_watch.py --all"}
        raw = {}
        for r in conn.execute("SELECT series_id, date, value, source FROM power_series "
                              "ORDER BY series_id, date"):
            raw.setdefault(r["series_id"], []).append((r["date"], r["value"], r["source"]))
    finally:
        conn.close()
    if not raw:
        return {"state": "no_data", "note": "power_series is empty"}

    D = _dt.date.fromisoformat

    def avg(series: dict, end: "_dt.date", n: int):
        vals = [series.get((end - _dt.timedelta(days=k)).isoformat()) for k in range(n)]
        vals = [v for v in vals if v is not None]
        return sum(vals) / len(vals) if len(vals) >= max(1, n - 1) else None

    def daily(sid):
        return {d: v for d, v, _ in raw.get(sid, [])}

    START = "2023-04-01"                      # first date with a year-ago for demand
    energy, iex, peak, y10 = (daily("demand_energy_mu"), daily("iex_dam_rs_kwh"),
                              daily("demand_peak_mw"), daily("india_10y_par"))
    dem = {"d7": [], "d28": []}
    iexs = {"now": [], "ago": []}
    for d in sorted(energy):
        if d < START:
            continue
        t, a = D(d), D(d) - _dt.timedelta(days=364)
        for key, n in (("d7", 7), ("d28", 28)):
            x, y = avg(energy, t, n), avg(energy, a, n)
            if x is not None and y:
                dem[key].append({"d": d, "v": round((x / y - 1) * 100, 2)})
        x, y = avg(iex, t, 7), avg(iex, a, 7)
        if x is not None:
            iexs["now"].append({"d": d, "v": round(x, 3)})
        if y is not None:
            iexs["ago"].append({"d": d, "v": round(y, 3)})
    rates = [{"d": d, "v": round(v, 3)} for d, v in sorted(y10.items()) if d >= "2023-01-01"]

    def row(label, unit, series_pts, fmt_dp, src, kind="level"):
        if not series_pts:
            return {"label": label, "unit": unit, "last": None}
        last = series_pts[-1]
        idx = {p["d"]: p["v"] for p in series_pts}

        def back(days):
            t = D(last["d"]) - _dt.timedelta(days=days)
            # nearest earlier print within a week: the 10Y before the first
            # daily top-up is WEEKLY (power_watch.load_fbil), so 6 days missed
            for k in range(8):
                v = idx.get((t - _dt.timedelta(days=k)).isoformat())
                if v is not None:
                    return v
            return None
        out = {"label": label, "unit": unit, "last": last["v"], "date": last["d"],
               "source": src, "dp": fmt_dp, "kind": kind}
        for key, days in (("w1", 7), ("w4", 28), ("y1", 364)):
            b = back(days)
            out[key] = None if b is None else round(last["v"] - b, 3)
        return out

    peak_pts = [{"d": d, "v": v} for d, v in sorted(peak.items())]
    rows = [
        row("Demand growth, 7d avg energy met, YoY", "%", dem["d7"], 1, "nuvama", "pp"),
        row("Demand growth, 28d avg, YoY", "%", dem["d28"], 1, "nuvama", "pp"),
        row("Peak demand met (daily max)", "MW", peak_pts, 0, "nuvama"),
        row("IEX day-ahead, 7d avg", "Rs/kWh", iexs["now"], 2, "nuvama"),
        row("India 10Y G-sec par yield (FBIL)", "%", rates, 2, "fbil", "bp"),
    ]
    today = _dt.date.today()
    stale = []
    for r in rows:
        if r.get("date") and (today - D(r["date"])).days > 5:
            stale.append(f"{r['label']}: last {r['date']}")
    return {
        "state": "live",
        "rows": rows,
        "demand": dem, "iex": iexs, "rates": rates,
        "stale": stale,
        "note": ("Tracked, not sized. A weekly test of the 12 power names against "
                 "these three factors (Apr-2023 to Dec-2026, net of the Nifty) found "
                 "no usable sensitivity: demand and the 10Y explain at most 4% of "
                 "weekly moves, and IEX moves every name the same way except JSW "
                 "Energy, the clearest merchant earner. Read them as context."),
        "sources": {
            "nuvama": "Nuvama daily power file (Grid-India energy met, peak, IEX "
                      "DAM), arrives ~09:15 IST, data to T-2",
            "fbil": "FBIL G-sec par yield, tenor 10, semi-annual; published each "
                    "business day",
        },
    }


def cement_watch() -> dict:
    """IndiaMART day-to-day cement ask move, for the Overview banner.

    A WATCH, NOT A SCORE, and the API keeps that separation visible: this reads
    `cement_watch`, never `prices`, and no pillar consumes it. It exists because
    the Kotak pack's prints land ~15 days late (PM), so a multi-region move in
    dealer asks is knowable well before the priced series shows it.

    Returns `{state: no_data|calibrating|live, ...}`. `calibrating` is a real
    state, not an error: the panel's own day-to-day noise has never been
    measured, so a threshold set today would be invented rather than observed.
    The page must SAY it is calibrating rather than render an empty banner —
    silence would read as "no move", which is the one thing it does not mean.
    """
    import importlib.util as _u
    try:
        sp = _u.spec_from_file_location(
            "_im", REPO / "packages" / "adapters" / "indiamart_cement.py")
        mod = _u.module_from_spec(sp)
        sp.loader.exec_module(mod)
    except Exception as e:
        return {"state": "error", "regions": [], "alerts": [],
                "note": f"cement watch unavailable: {type(e).__name__}: {e}"}
    conn = connect()
    try:
        rep = mod.report(conn)
        # THE LEVEL SERIES, for the chart on the Cement tab (PM, 2026-09-20:
        # the ask chart sits under the score chart and above the price chart).
        # It rides on THIS route rather than a new one, because it is the same
        # table and the Overview already fetches this — and because a new route
        # would have to be added to export_static.py's enumeration or the vault
        # copy would render that panel empty.
        #
        # MEAN, not median: see indiamart_cement.summarize(). ~20 dates x 5
        # regions, so the whole series is cheaper than a second round trip.
        by: dict[str, dict] = {}
        dates: list[str] = []
        for d, r, m, n in conn.execute(
                "SELECT capture_date, region, mean_bag, n_listings "
                "FROM cement_watch ORDER BY capture_date, region"):
            if d not in dates:
                dates.append(d)
            by.setdefault(r, {})[d] = (m, n)
        rep["series"] = {
            "dates": dates,
            "regions": {r: {"mean": [round(v[d][0], 2) if d in v else None
                                     for d in dates],
                            "n": [v[d][1] if d in v else None for d in dates]}
                        for r, v in sorted(by.items())},
        }
        return rep
    except Exception as e:
        return {"state": "error", "regions": [], "alerts": [],
                "note": f"cement watch failed: {type(e).__name__}: {e}"}
    finally:
        conn.close()


# auto_share() and auto_inventory() (Vahan maker share, SIAM channel
# inventory) were REMOVED 2026-10-21 with the Auto tab — PM: "auto is no
# longer in coverage". The adapters stay on disk, linked from nothing.


# ---------------------------------------------------------------------------
# SECTORS — the front end's top-level navigation, defined here rather than in
# the page so adding one is a data edit, not a JavaScript edit.
#
# `peer_groups` is what makes a sector LIVE. A sector with none is not broken
# and not coming-soon vapour: its prices are already being captured daily by
# the metals pack, and what it lacks is a spec — peer groups, base_ebitda,
# intensities. Saying exactly that is more useful than an empty tab, and it is
# the honest version of "not built": the raw material is on disk and countable.
#
# `commodities` lists the pack series that sector will consume. They are loaded
# and `price_link`-ed from NO spec, so nothing reads them yet — see
# metals_pack.PARKED. Move an id out of a sector's list only when a spec
# actually links it.
# ---------------------------------------------------------------------------
SECTORS = [
    {
        "id": "non_ferrous",
        "label": "Non-Ferrous",
        "peer_groups": ["aluminium_primary", "zinc"],
        "commodities": [
            "lme_aluminium", "alumina_index", "cp_coke",
            "thermal_coal_seaborne", "lme_zinc", "silver",
            "aluminium_shfe_cny", "alumina_shfe_usd", "alumina_shfe_cny",
            "midwest_premium", "zinc_shfe",
        ],
    },
    {
        "id": "steel",
        "label": "Steel",
        # LIVE 2026-08-25. Four groups, because a peer group is a scoring
        # universe and these do not share a cost stack — see specs/sectors/
        # steel.yaml. steel_stainless and steel_secondary carry NO economics
        # lines by design, so those two names score on valuation and mood only
        # and their economics pillar is WITHHELD rather than absent.
        # FIVE SCORED NAMES in two groups. steel_secondary (shyam_metalics)
        # removed 2026-08-25 and steel_stainless (jindal_stainless) 2026-08-26,
        # both PM decisions, both `peer_group: null` in the entity spec rather
        # than deleted. See specs/entities/steel.yaml for the evidence on each.
        "peer_groups": ["steel_integrated", "steel_converter"],
        "commodities": [
            "coking_coal_spot_aus", "coking_coal_contract_qtr",
            "iron_ore_china_cfr62", "iron_ore_china_import62",
            "iron_ore_sgx_tsi62", "iron_ore_futures_china_cny", "iron_ore",
            "hrc_china_export_fob", "hrc_china_domestic", "hrc_cis_fob",
            "hrc_india_inr", "hrc_india_usd", "hrc_uk", "hrc_germany",
            "rebar_china_cny", "rebar_india_primary_inr",
            "rebar_india_secondary_inr", "scrap_turkey",
            "thermal_coal_seaborne", "thermal_coal_indonesia_6322",
        ],
    },
    {
        "id": "cement",
        "label": "Cement",
        # LIVE 2026-08-28. One peer group where steel needed two: the four
        # scored names share a cost stack (same kiln, same bought fuels) and
        # differ by REVENUE REGION, which lives on the entity output lines
        # (regional price_links) rather than in the grouping. Four scored of
        # nine — ultratech, ambuja, shree, dalmia were the F&O names when
        # scored (Dalmia left F&O late Aug 2026 and was dropped from OI
        # tracking 2026-09-15; its scoring stands untouched); the other
        # five are peer_group: null per invariant 7. See
        # specs/sectors/cement.yaml for the validation runs.
        "peer_groups": ["cement"],
        "commodities": [
            "cement_price_india_inr", "cement_price_north_inr",
            "cement_price_central_inr", "cement_price_east_inr",
            "cement_price_west_inr", "cement_price_south_inr",
            "thermal_coal_seaborne", "thermal_coal_indonesia_6322",
            "cp_coke", "brent", "usdinr",
        ],
        # An awaiting-spec tab with a chart, because this sector's output price
        # is the one series in the store worth LOOKING at before any spec
        # exists: five regions on one axis is the comparison the pack was
        # captured for. Declared as data so the next sector with a chartable
        # series is a dict edit, not an engine edit.
        #
        # `divide: 20` — the store holds Rs/TONNE (bridge arithmetic needs it);
        # the desk, the pack and every broker note quote Rs/50kg BAG. The API
        # serves the display unit so the page never grows unit arithmetic.
        "chart": {
            "ids": ["cement_price_north_inr", "cement_price_central_inr",
                    "cement_price_east_inr", "cement_price_west_inr",
                    "cement_price_south_inr", "cement_price_india_inr"],
            "divide": 20.0,
            "unit": "Rs/bag",
            # Title and caption are DATA, like everything else here — they
            # were hardcoded in app.html until mining's chart rendered under
            # cement's "by region" heading and its Kotak-vs-Nomura caption.
            "title": "Cement price by region · Rs/bag · monthly",
            "caption": "Kotak pack levels. These run ~Rs30/bag above Nomura's "
                       "trade-only channel checks — a basis difference, "
                       "recorded in adapters/cement_pack.py; the deltas are "
                       "what matter. The current month is a month-to-date "
                       "average dated at its capture.",
            # Drawn as a dated rule, same visual as the pair chart's corporate
            # actions, but the meaning is the opposite and the caption says so:
            # PM-confirmed REAL move (2026-08-28), not an artefact to break on.
            "marks": [{"d": "2025-10-31",
                       "label": "Oct-2025 — real ~9% drop, PM-confirmed"}],
        },
        # Embed the IndiaMART watch payload on this tab too. Same source as
        # /api/cement_watch — the Overview banner answers "did something move
        # today"; this tab is where the per-region detail belongs.
        "watch": True,
    },
    {
        "id": "mining",
        "label": "Mining",
        # LIVE 2026-08-29. Two peer groups: mining_bulk (nmdc, coal_india —
        # the two F&O names, administered/auction domestic bulk) and
        # mining_copper (hindustan_copper alone — LME-linked, NOT in F&O,
        # scored on explicit PM instruction as a cash-only expression; its
        # singleton group keeps every default pair inside mining_bulk).
        # lloyds_metals is peer_group: null ("Leave Lloyds Metals", PM).
        # See specs/sectors/mining.yaml for the validation runs.
        "peer_groups": ["mining_bulk", "mining_copper"],
        "commodities": [
            "nmdc_lumps_inr", "nmdc_fines_inr", "nmdc_sales_ttm_mt",
            "coal_eauction_realisation_inr", "coal_fsa_realisation_inr",
            "coalindia_offtake_ttm_mt",
            "lme_copper", "iron_ore_china_cfr62", "thermal_coal_seaborne",
            "brent", "usdinr",
        ],
        # NMDC's own circular sequence — the sector's administered output
        # price, one axis, Rs/t as filed (ex-royalty basis from 2026-01-09;
        # earlier inclusive-basis circulars are deliberately NOT in the
        # series, so the chart starts where the current measure starts).
        "chart": {
            "ids": ["nmdc_lumps_inr", "nmdc_fines_inr"],
            "divide": 1.0,
            "unit": "Rs/t",
            "title": "NMDC administered iron ore price · Rs/t · per circular",
            "caption": "NMDC's own circulars, Baila lump 65.5% / fines 64%, "
                       "FOR EX-ROYALTY basis — the series starts 2026-01-09 "
                       "because that circular changed the basis (earlier "
                       "prints include royalty+DMF+NMET, ~18% higher, and are "
                       "deliberately not loaded; adapters/mining_filings.py). "
                       "Steps are change events, not daily carries.",
            "marks": [{"d": "2026-08-08",
                       "label": "Aug-26 circular — 2nd consecutive cut"}],
        },
    },
    {
        "id": "ems",
        "label": "EMS",
        # LIVE 2026-08-30. One peer group, four F&O names — and the first
        # NON-COMMODITY sector: P3 is FORWARD P/E vs growth (peer-relative,
        # packages/score/valuation_pe.py), mood rides beside it, economics
        # and guidance withhold by construction. There is deliberately no
        # margin bridge — these are converters, and the binding cost drivers
        # the digests name (copper-clad laminate, resin) have no series at
        # all. See specs/sectors/ems.yaml.
        "peer_groups": ["ems_assemblers"],
        # "Maybe some commodity prices" (PM, 2026-08-29) lands here: the cost
        # complex is DISPLAYED as context, linked from no spec, scoring
        # nothing. usdinr earns its row twice over — both PGEL and Amber name
        # rupee depreciation as a live margin driver in the digests.
        "commodities": [
            "lme_copper", "lme_aluminium", "hrc_india_inr",
            "brent", "usdinr",
        ],
        "chart": {
            "ids": ["lme_copper"],
            "divide": 1.0,
            "unit": "USD/t",
            "title": "LME copper · USD/t · the most-cited EMS input",
            "caption": "Context, not a driver: EMS economics is deliberately "
                       "not bridged (pass-through contracts, unsourced "
                       "intensities — specs/entities/ems.yaml). Copper is the "
                       "input the digests name first for RAC/PCBA cost "
                       "pressure; aluminium, HRC, brent and USDINR sit in the "
                       "table below.",
            "marks": [],
        },
        # The tab's real content: the consensus panel — forward P/E, growth,
        # PEG and estimate-revision momentum per name, live from `estimates`.
        "estimates": True,
    },
    {
        "id": "it",
        "label": "IT",
        # PM 2026-09-01: "rather than scoring, we will look at 1 year forward
        # p/e ratios" — so IT gets a tab whose content IS the consensus panel,
        # and deliberately nothing else: no specs, no peer groups, no pillars.
        # The roster lives only in the `entities` table (vault_oi.UNMODELLED
        # ensure-inserts it for the OI FK); consensus_panel falls back to that
        # table when a sector has no spec entities. Closes land in `prices`
        # via yahoo_prices (invariant 7 keeps unscored names out of every
        # scoring path — peer_group stays NULL).
        "peer_groups": [],
        # USDINR is the one macro series the IT notes cite as a margin driver;
        # context only, linked from nothing.
        "commodities": ["usdinr"],
        "estimates": True,
        # Display sub-groups for the consensus panel/scatter — the vault
        # coverage convention, NOT peer groups (nothing scores against them).
        # LTIMindtree trades as LTM.NS since its rename to "LTM Limited"
        # (found 2026-09-02); the entity id stays `ltimindtree`.
        "est_groups": {
            "IT Large Cap": ["tcs", "infosys", "hcl_tech", "wipro",
                             "tech_mahindra", "ltimindtree"],
            "IT Mid Cap":   ["persistent", "coforge", "mphasis", "ofss"],
            "IT ER&D":      ["kpit", "tata_elxsi", "ltts"],
        },
    },
    # `auto` REMOVED 2026-10-21 (PM: "auto is no longer in coverage").
    {
        "id": "power",
        "label": "Power",
        # Added 2026-11-09. PM: "Add a power tab to the active coverage and
        # the front-end. We will start with modelling and tracking soon." So
        # this is the IT shape on 2026-08-31 — a tab, a roster, no pillars —
        # with one difference: the roster is a SPEC (specs/entities/power.yaml,
        # eight names, every one peer_group: null) rather than the entities
        # table alone, so the Results tab, Futures-vs-cash, results_today and
        # grading's sector map all pick it up through the paths that already
        # read specs. Invariant 7 keeps all eight out of scoring until a peer
        # group is written. Do NOT give `power` a peer group to make the tab
        # look finished — that is the day the model exists, not before.
        "peer_groups": [],
        # Demand, IEX day-ahead and the India 10Y, tracked daily (PM
        # 2026-12-11). Display only, from power_series; see power_watch().
        "power_watch": True,
        # The fuel complex, as context. Seaborne thermal coal is the input
        # that reaches the imported-coal plants (Mundra x2, Ratnagiri); the
        # Coal India realisation series are the domestic linkage price; brent
        # rides along as the gas/LNG proxy until a gas series exists; copper
        # and aluminium are the T&D capex inputs (Power Grid, Adani Energy).
        # Linked from no spec; nothing scores off this list.
        "commodities": [
            "thermal_coal_seaborne", "thermal_coal_indonesia_6322",
            "coal_eauction_realisation_inr", "coal_fsa_realisation_inr",
            "coalindia_offtake_ttm_mt",
            "brent", "usdinr", "lme_copper", "lme_aluminium",
        ],
        "chart": {
            "ids": ["thermal_coal_seaborne", "thermal_coal_indonesia_6322"],
            "divide": 1.0,
            "unit": "USD/t",
            "title": "Thermal coal · USD/t · Richards Bay and Indonesia 6,322 GAR",
            "caption": "Context, not a driver: no power name is bridged yet. "
                       "The two seaborne grades are what the imported-coal "
                       "plants burn (Tata Power and Adani Power at Mundra, JSW "
                       "Energy at Ratnagiri); the regulated fleet (NTPC, NHPC, "
                       "Power Grid) passes fuel through and sees none of it. "
                       "Both series are the Kotak metals pack's.",
            "marks": [],
        },
    },
    # ------------------------------------------------------------------
    # Three TRACKED, UNSCORED sectors, 2026-12-16. PM: "Add a Capital Goods &
    # Defence subtab to the front-end. Also add Oil & Gas, Auto Ancs". The
    # Power shape: a spec roster with every peer_group null, no pillars. Do
    # NOT give them a peer group to make a tab look finished. `roster` is the
    # tab's content: without it an unscored tab lists commodities and never
    # names a stock. Its groups are display only, not scoring universes.
    # ------------------------------------------------------------------
    {
        "id": "capgoods_defence",
        "label": "Capital Goods & Defence",
        "peer_groups": [],
        "roster": {
            "Electrical & T&D": [
                "abb", "siemens", "siemens_energy", "ge_vernova_td",
                "hitachi_energy", "cg_power", "bhel", "cummins_india"],
            "Consumer electricals": [
                "havells", "polycab", "kei_industries", "crompton", "voltas"],
            "Infra & EPC": [
                "larsen_toubro", "nbcc", "rvnl"],
            "Defence": [
                "hal", "bharat_electronics", "bharat_dynamics", "mazagon_dock",
                "cochin_shipyard", "solar_industries"],
        },
        "commodities": ["lme_copper", "lme_aluminium", "hrc_india_inr",
                        "usdinr"],
        "chart": {
            "ids": ["lme_copper"],
            "divide": 1.0,
            "unit": "USD/t",
            "title": "LME copper · USD/t",
            "caption": "Context, not a driver: no name here is modelled. "
                       "Copper goes into windings, switchgear and cable; the "
                       "defence names are driven by orders, which have no "
                       "series in the store.",
            "marks": [],
        },
    },
    {
        "id": "oil_gas",
        "label": "Oil & Gas",
        "peer_groups": [],
        "roster": {
            "Integrated": ["reliance"],
            "Upstream": ["ongc", "oil_india"],
            "Fuel marketers": ["indian_oil", "bpcl", "hpcl"],
            "Gas": ["gail", "petronet_lng"],
        },
        "commodities": ["brent", "usdinr"],
        "chart": {
            "ids": ["brent"],
            "divide": 1.0,
            "unit": "USD/bbl",
            "title": "Brent · USD/bbl",
            "caption": "Context, not a driver: no name here is modelled, and "
                       "crude pulls the groups in opposite directions. It is "
                       "revenue for ONGC and Oil India and a cost for the "
                       "fuel marketers when pump prices are held. Refining "
                       "margins, product cracks and LNG have no series in the "
                       "store.",
            "marks": [],
        },
    },
    {
        "id": "auto_ancs",
        "label": "Auto Ancs",
        "peer_groups": [],
        "roster": {
            "Component makers": [
                "bharat_forge", "motherson", "sona_blw", "uno_minda",
                "tube_investments"],
        },
        "commodities": ["hrc_india_inr", "lme_aluminium", "lme_copper",
                        "usdinr"],
        "chart": {
            "ids": ["hrc_india_inr"],
            "divide": 1.0,
            "unit": "Rs/t",
            "title": "India HRC · Rs/t",
            "caption": "Context, not a driver: no name here is modelled. "
                       "Steel is the main input for forgings and tubes, and "
                       "supply contracts usually pass it through with a lag.",
            "marks": [],
        },
    },
]

# Series the pack carries that no sector claims yet. Surfaced so a captured
# column cannot go quietly unused — the reason for capturing them at all is that
# the connector route can never backfill.
# lme_copper left 2026-08-29 — mining claims it (hindustan_copper).
UNCLAIMED_HINT = ["lme_lead", "lme_nickel", "gold", "dxy"]


def consensus_panel(sector_id: str, as_of: str | None = None) -> dict:
    """The consensus-estimates table for a sector that declares one (EMS/IT).

    LIVE-COMPUTED from `estimates` + latest closes via
    valuation_pe.compute_row — the same arithmetic the scorer persists, so
    the panel and the pillar cannot use two different formulas. It is NOT
    the persisted score: the panel shows today's close against the latest
    capture (including one dated after the last scored close), which is what
    the desk wants to LOOK at; the persisted P3 stays strictly as-of and is
    what the tape shows. The unscored names (peer_group null — Syrma,
    Avalon) appear too, flagged: their consensus is captured daily even
    though nothing scores them.

    `as_of` (PM 2026-09-03: "let me view with dates in past") replays the
    panel POINT-IN-TIME: the consensus capture on or before that date against
    the close on or before that date, BBG capture and drift likewise. Nothing
    is snapshotted — the dated captures in `estimates` ARE the history, so a
    past date is a recomputation, not a saved copy, and it is identical every
    time. History floor: the first capture (2026-08-29 EMS / 2026-09-01 IT);
    earlier dates withhold honestly. A bad or future date falls back to today.
    """
    import datetime as _dt
    import valuation_pe as _vpe  # packages/score is on sys.path above

    entities, _u, _f = load_specs()
    ents = [e for e in entities.values() if e.get("sector") == sector_id
            and e.get("kind") == "company"]
    conn = connect()
    tracked_only = False
    if not ents:
        # A sector with no specs at all (IT): the roster lives only in the
        # `entities` table. Nothing here is scored, so every row is display.
        tracked_only = True
        ents = [{"id": r["id"], "name": r["name"],
                 "peer_group": r["peer_group"]}
                for r in conn.execute(
                    "SELECT id, name, peer_group FROM entities "
                    "WHERE sector=? AND kind='company' AND active=1",
                    (sector_id,))]
    spec = next((x for x in SECTORS if x["id"] == sector_id), {})
    group_of = {eid: g for g, eids in (spec.get("est_groups") or {}).items()
                for eid in eids}
    # Bloomberg 2-yr fwd P/E — a hand-captured screenshot feed (bbg_pe2y.py).
    # THE CAPTURE PINS AN IMPLIED 24-MONTH EPS (close on the capture date /
    # captured multiple), and the panel re-marks that EPS at each day's close —
    # so the 2-yr view stays price-current between screenshots (PM instruction
    # 2026-09-02: "keep updating the BBG 2 year numbers daily"). What CANNOT
    # self-update is the EPS itself, so each row also carries the drift of the
    # Yahoo consensus since the capture date: when the street has moved its
    # numbers, the pinned BBG EPS has probably moved too, and the page warns.
    today = _dt.date.today().isoformat()
    view = today
    if as_of:
        try:
            view = min(_dt.date.fromisoformat(as_of).isoformat(), today)
        except ValueError:
            pass
    pe2y_asof = conn.execute(
        "SELECT MAX(as_of) FROM estimates WHERE broker='bloomberg' "
        "AND metric='pe_fwd_2y' AND as_of<=?", (view,)).fetchone()[0]
    pe2y = dict(conn.execute(
        "SELECT entity_id, value_num FROM estimates WHERE broker='bloomberg' "
        "AND metric='pe_fwd_2y' AND as_of=?", (pe2y_asof,))) if pe2y_asof else {}

    def _pe2y_marked(eid: str, row: dict
                     ) -> tuple[float | None, float | None, float | None]:
        """(re-marked 2-yr multiple, implied 24m EPS, EPS drift since capture).

        The PM's stated mechanism (2026-09-02): back-calculate the 2-yr EPS
        from the capture-day price and captured multiple, then re-price it
        with each new day's close. The EPS is the stable half — 2-yr
        estimates move once or twice a quarter — so it is served explicitly
        rather than left as internal arithmetic."""
        p2 = pe2y.get(eid)
        if p2 is None:
            return None, None, None
        cap_close = conn.execute(
            "SELECT close FROM prices WHERE entity_id=? AND date<=? "
            "ORDER BY date DESC LIMIT 1", (eid, pe2y_asof)).fetchone()
        live, implied_eps = p2, None
        if cap_close and cap_close[0] and row.get("close"):
            implied_eps = cap_close[0] / p2
            live = row["close"] / implied_eps
        drift = None
        cap_est = _vpe.consensus_asof(conn, eid, pe2y_asof)
        if cap_est:
            deltas = []
            for fy, now in ((row.get("fy1"), row.get("eps_fy1")),
                            (row.get("fy2"), row.get("eps_fy2"))):
                old = (cap_est.get(fy) or {}).get("eps")
                if old and now:
                    deltas.append(now / old - 1.0)
            if deltas:
                drift = max(deltas, key=abs)
        return live, implied_eps, drift
    rows, pegs = [], []
    for ent in sorted(ents, key=lambda e: e["id"]):
        # require_growth=False: the growth floor is a scoring gate; the panel
        # still shows a low-growth name's multiple, with peg=None.
        row, why = _vpe.compute_row(conn, ent["id"], view,
                                    require_growth=False)
        scored = bool(ent.get("peer_group")) and not tracked_only
        state = ("tracked" if tracked_only
                 else "scored" if scored else "not in F&O")
        if row is None:
            rows.append({"id": ent["id"], "name": ent.get("name") or ent["id"],
                         "scored": scored, "state": state,
                         "group": group_of.get(ent["id"]),
                         "pe_2y": pe2y.get(ent["id"]), "withheld": why})
            continue
        # The display median must stay the SCORER's median: a low-growth name
        # now carries a (flagged) display PEG, but the scorer withholds it,
        # so it must not tilt the median the green/red colouring compares to.
        if scored and row["peg"] is not None and row["growth"] >= _vpe.MIN_GROWTH:
            pegs.append(row["peg"])
        p2_live, p2_eps, p2_drift = _pe2y_marked(ent["id"], row)
        rows.append({
            "id": ent["id"], "name": ent.get("name") or ent["id"],
            "scored": scored, "state": state,
            "group": group_of.get(ent["id"]),
            "pe_2y": round(p2_live, 1) if p2_live is not None else None,
            "eps_2y_implied": (round(p2_eps, 2)
                               if p2_eps is not None else None),
            "pe_2y_drift": (round(p2_drift, 4)
                            if p2_drift is not None else None),
            "close": row["close"], "px_date": row["px_date"],
            "fy1": row["fy1"], "fy2": row["fy2"],
            "eps_fy1": round(row["eps_fy1"], 2),
            "eps_fy2": round(row["eps_fy2"], 2),
            "n_analysts": int(row["n_analysts"]),
            "fwd_pe": round(row["fwd_pe"], 1),
            "ttm_pe": (round(row["ttm_pe"], 1)
                       if row.get("ttm_pe") is not None else None),
            "growth": round(row["growth"], 4),
            "peg": (round(row["peg"], 3)
                    if row["peg"] is not None else None),
            "rev_90d": (round(row["rev_90d"], 4)
                        if row["rev_90d"] is not None else None),
            "capture": row["capture"],
        })
    _dates = conn.execute(
        "SELECT DISTINCT as_of FROM estimates WHERE broker='consensus_yahoo' "
        "ORDER BY as_of").fetchall()
    conn.close()
    med = None
    if len(pegs) >= _vpe.MIN_GROUP:
        import statistics as _st
        med = round(_st.median(pegs), 3)
    return {"rows": rows, "peg_median": med,
            "anchor_ratio": _vpe.PEG_ANCHOR_RATIO,
            "min_analysts": _vpe.MIN_ANALYSTS,
            # display-group order for the scatter's colour assignment; empty
            # for a sector that declares none (EMS)
            "groups": list((spec.get("est_groups") or {}).keys()),
            # capture date of the Bloomberg 2-yr fwd screenshot feed (None
            # when nothing loaded — the toggle then does not render)
            "pe_2y_asof": pe2y_asof,
            # the replayed date (== today unless a past date was asked for)
            # and the capture dates that exist — the page's date picker uses
            # the first as its floor
            "as_of_view": view,
            "as_of_is_today": view == today,
            "today": today,
            "est_dates": [r[0] for r in _dates]}


def sector_list() -> list[dict]:
    """Sector nav plus a live/awaiting-spec flag for each."""
    return [{"id": s["id"], "label": s["label"],
             "peer_groups": s["peer_groups"],
             "live": bool(s["peer_groups"])} for s in SECTORS]


# Look-backs in CALENDAR days, never row counts (the windows rule).
_ROSTER_WINDOWS = (("w1", 7), ("m1", 30), ("m3", 91), ("y1", 365))
_ROSTER_SLACK = 10      # an anchor close older than this is no anchor


def _roster_move(px: list[tuple[str, float]], prev: str | None) -> dict:
    """Last close and % moves off ascending (date, close). A window with no
    close near its start is None, not measured from the first print: Siemens
    Energy listed in 2025 and must not show a 1y move over a shorter span.

    `prev` is the session before this close, taken across the whole tab. d1
    needs a close ON it: Yahoo had no 2026-12-15 bar for six of these names,
    and the row-before difference printed their two-session move as 1d."""
    import bisect
    import datetime as _dt
    out = {"last": None, "date": None, "d1": None,
           **{k: None for k, _n in _ROSTER_WINDOWS}}
    if not px:
        return out
    dates = [d for d, _c in px]
    d0, c0 = px[-1]
    out["last"], out["date"] = c0, d0
    if len(px) > 1 and px[-2][1] and px[-2][0] == prev:
        out["d1"] = (c0 / px[-2][1] - 1) * 100.0
    for key, n in _ROSTER_WINDOWS:
        want = _dt.date.fromisoformat(d0) - _dt.timedelta(days=n)
        i = bisect.bisect_right(dates, want.isoformat()) - 1
        if i < 0 or not px[i][1]:
            continue
        if (want - _dt.date.fromisoformat(dates[i])).days > _ROSTER_SLACK:
            continue
        out[key] = (c0 / px[i][1] - 1) * 100.0
    return out


def sector_roster(groups: dict[str, list[str]]) -> list[dict]:
    """The stocks of an unscored sector tab, by display group. Price only:
    reads `prices`, writes nothing, scores nothing."""
    import datetime as _dt
    entities, _u, _f = load_specs()
    since = (_dt.date.today() - _dt.timedelta(days=400)).isoformat()
    conn = connect()
    px_of = {eid: [(r["date"], r["close"]) for r in conn.execute(
        "SELECT date, close FROM prices WHERE entity_id=? AND date>=? "
        "AND close IS NOT NULL ORDER BY date", (eid, since))]
        for ids in groups.values() for eid in ids}
    conn.close()
    sessions = sorted({d for px in px_of.values() for d, _c in px})
    out = []
    for g, ids in groups.items():
        rows = []
        for eid in ids:
            e = entities.get(eid) or {}
            px = px_of[eid]
            i = sessions.index(px[-1][0]) if px else 0
            prev = sessions[i - 1] if i else None
            rows.append({"id": eid, "name": e.get("name") or eid,
                         "nse": e.get("nse_symbol"), **_roster_move(px, prev)})
        out.append({"group": g, "rows": rows})
    return out


def sector_detail(sector_id: str, est_date: str | None = None) -> dict:
    """Everything the page needs for one sector tab.

    For a sector with no peer_groups this IS the tab: the commodity inputs that
    are already landing, with the date and source of each, so the reader can see
    what a build would have to work with. Dates come straight from `prices`, so a
    stale input is visible here rather than only in freshness.py.
    """
    spec = next((x for x in SECTORS if x["id"] == sector_id), None)
    if spec is None:
        return {"error": f"unknown sector {sector_id!r}",
                "known": [x["id"] for x in SECTORS]}

    # Human labels come from the pack's own column notes, not from entities.name
    # — metals_pack.py inserts entities with name = id, so entities.name is the
    # slug and reads as a database key rather than a price.
    try:
        import importlib.util as _u
        _sp = _u.spec_from_file_location(
            "_mp", REPO / "packages" / "adapters" / "metals_pack.py")
        _mp = _u.module_from_spec(_sp)
        _sp.loader.exec_module(_mp)
        LABELS = {v[0]: v[2] for v in _mp.COLS.values()}
    except Exception:
        LABELS = {}
    # The cement pack is a second adapter with its own labels. Merged rather
    # than special-cased so the Cement tab does not render six rows of raw
    # slugs — the exact thing the comment above says entities.name would do.
    try:
        import importlib.util as _u2
        _sc = _u2.spec_from_file_location(
            "_cp", REPO / "packages" / "adapters" / "cement_pack.py")
        _cp = _u2.module_from_spec(_sc)
        _sc.loader.exec_module(_cp)
        LABELS.update({eid: f"Cement price, {name}, Rs/t (monthly)"
                       for eid, name in _cp.ROWS.values()})
    except Exception:
        pass
    # Mining's six filing series, same mechanism — mining_filings.SERIES is
    # already the id -> human-label map, so it is merged rather than restated.
    # Without this the Mining tab rendered six rows of raw slugs, the exact
    # failure the two blocks above exist to prevent.
    try:
        import importlib.util as _u3
        _sm = _u3.spec_from_file_location(
            "_mf", REPO / "packages" / "adapters" / "mining_filings.py")
        _mf = _u3.module_from_spec(_sm)
        _sm.loader.exec_module(_mf)
        LABELS.update(_mf.SERIES)
    except Exception:
        pass

    conn = connect()
    ids = list(dict.fromkeys(spec["commodities"]))          # dedupe, keep order
    rows = []
    for eid in ids:
        # MOST RECENT 30 ROWS, not the last two. Comparing the newest close to
        # the one immediately before it reports 0.0% on nearly every pack series,
        # because the pack pre-creates the current day's row and carries the
        # previous session forward until tomorrow's file backfills it — so the
        # last two rows are usually identical by construction. Walking back to
        # the last close that actually DIFFERS gives the real move and the date
        # it happened, which is the same row_age / value_age distinction
        # freshness.py draws.
        hist = conn.execute(
            "SELECT date, close, source FROM prices WHERE entity_id=? "
            "AND close IS NOT NULL ORDER BY date DESC LIMIT 30",
            (eid,)).fetchall()
        label = LABELS.get(eid) or eid
        if not hist:
            rows.append({"id": eid, "name": label, "last": None, "date": None,
                         "source": None, "chg_pct": None, "moved_on": None})
            continue
        last = hist[0]
        chg, moved_on = None, None
        for h in hist[1:]:
            if h["close"] != last["close"]:
                if h["close"]:
                    chg = (last["close"] - h["close"]) / h["close"] * 100.0
                break
            moved_on = h["date"]
        rows.append({"id": eid, "name": label, "last": last["close"],
                     "date": last["date"],
                     "source": last["source"] or "legacy",
                     "chg_pct": chg,
                     # None means "the newest row IS the move"; a date means the
                     # value has been carried unchanged since then.
                     "moved_on": moved_on})

    unclaimed = []
    if not spec["peer_groups"]:
        for eid in UNCLAIMED_HINT:
            r = conn.execute(
                "SELECT date, close FROM prices WHERE entity_id=? "
                "ORDER BY date DESC LIMIT 1", (eid,)).fetchone()
            if r:
                unclaimed.append({"id": eid, "last": r["close"],
                                  "date": r["date"]})

    # Full history for the tab's chart, where the sector declares one.
    # Divided into the DISPLAY unit here (Rs/t -> Rs/bag for cement) so the
    # page never carries unit arithmetic — the 20x is exactly the class of
    # constant that gets inverted silently in a second place.
    price_chart = None
    cfg = spec.get("chart")
    if cfg:
        div = cfg.get("divide", 1.0)
        series = []
        for eid in cfg["ids"]:
            pts = conn.execute(
                "SELECT date, close FROM prices WHERE entity_id=? "
                "AND close IS NOT NULL ORDER BY date", (eid,)).fetchall()
            series.append({"id": eid,
                           "pts": [{"d": p["date"], "v": p["close"] / div}
                                   for p in pts]})
        price_chart = {"unit": cfg["unit"], "series": series,
                       "marks": cfg.get("marks", []),
                       # served, not hardcoded in the page — see the cement
                       # chart dict's note
                       "title": cfg.get("title") or f"{spec['label']} prices",
                       "caption": cfg.get("caption") or ""}
    conn.close()

    return {"id": spec["id"], "label": spec["label"],
            "live": bool(spec["peer_groups"]),
            "peer_groups": spec["peer_groups"],
            "commodities": rows,
            "unclaimed": unclaimed,
            "price_chart": price_chart,
            # cement_watch() opens its own connection, hence after conn.close()
            "watch": cement_watch() if spec.get("watch") else None,
            # demand / IEX / India 10Y (PM 2026-12-11); its own table, own conn
            "power_watch": power_watch() if spec.get("power_watch") else None,
            # the stocks themselves, on a tab with no pillars (2026-12-16)
            "roster": (sector_roster(spec["roster"])
                       if spec.get("roster") else None),
            # consensus_panel() likewise
            "estimates": (consensus_panel(spec["id"], est_date)
                          if spec.get("estimates") else None),
            "n_priced": sum(1 for r in rows if r["last"] is not None),
            "n_total": len(rows)}

# ---------------------------------------------------------------------------
# NAV — the page's top-level tabs. Two of them are not sectors, so the nav is a
# separate list rather than SECTORS with special cases bolted on.
# ---------------------------------------------------------------------------
def nav_list() -> list[dict]:
    out = [{"id": "overview", "kind": "overview", "label": "Daily Overview",
            "live": True},
           # The Book got its own tab 2026-08-30 (PM: the Overview is the
           # morning read; the book will be reworked separately). Same data
           # as before — /api/overview's book block — different address.
           {"id": "book", "kind": "book", "label": "The Book", "live": True},
           # live since 2026-09-02: F1 computes and persists; F2-F4 still scoped.
           {"id": "flows", "kind": "flows", "label": "Flows", "live": True}]
    # Company coverage (2026-09-14) is NOT a sector and NOT a scoring path:
    # dossiers are built from earnings-call transcripts alone and feed no
    # pillar; invariant 7 is untouched because nothing here reaches
    # pillar_scores. It WAS a top-level tab. PM 2026-09-16: "sits out like a
    # sore spot. Keep it within the sectors only" — so each sector carries
    # its own dossiers and the page renders them as a "Company historical
    # analysis" sub-view of that sector. A dossier whose sector cannot be
    # resolved is listed on `company_unplaced` (on the overview entry) rather
    # than dropped: a company that vanished from the page because a key was
    # missing is the silent shape.
    companies = company_list()
    for s in sector_list():
        spec = next(x for x in SECTORS if x["id"] == s["id"])
        mine = [c for c in companies if c["sector"] == s["id"]]
        out.append({"id": s["id"], "kind": "sector", "label": s["label"],
                    "live": s["live"], "peer_groups": s["peer_groups"],
                    # The page shows the Prices & Watch sub-view only where a
                    # sector declares content for it — cement and ems today.
                    "has_chart": bool(spec.get("chart")),
                    "has_watch": bool(spec.get("watch")),
                    "has_estimates": bool(spec.get("estimates")),
                    "has_company": bool(mine),
                    "companies": mine})
    unplaced = [c for c in companies if c["sector"] is None]
    if unplaced:
        out[0]["company_unplaced"] = unplaced
    # Results — LAST, per the PM (2026-09-22: "add a Results tab in the end").
    # Sell-side estimates against reported prints, sector -> company -> quarter.
    # A read surface over `estimates` + `observations`(actual) +
    # `results_calendar`; packages/results/results_io.py owns the arithmetic
    # and the loader. Not a sector (no peer groups, no pillars) and not
    # sector-scoped in the page: it carries its own sector/company picker.
    out.append({"id": "results", "kind": "results", "label": "Results",
                "live": True})
    return out


def _read_json(path):
    import json
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _price_linked_ids() -> set:
    """Every series some spec price_links — the modelled inputs, nothing else.

    Shared by overview()'s what-moved table and input_history(), so the
    expandable chart can only ever be asked for a series that table shows.
    Errors collapse to an empty set: a specs problem must not 500 the page.
    """
    try:
        entities, _u, _f = load_specs()
    except Exception:
        return set()
    linked: set = set()

    def _walk(n):
        if isinstance(n, dict):
            if "price_link" in n:
                linked.add(n["price_link"])
            for v in n.values():
                _walk(v)
        elif isinstance(n, list):
            for v in n:
                _walk(v)
    _walk(entities)
    return linked


# WATCH-ONLY series on the what-moved table (PM, 2026-11-06: "add the kotak
# series for the European HRC (german and all) in the front-end daily").
# Both are metals-pack columns (34 Germany, 33 UK — the pack's only European
# coil prints) that NO spec price_links, so they drive no bridge and no score.
# They are shown, and chartable, but every row carries `watch: true` and the
# page labels it "watch · not modelled" — the table's old rule was "a parked
# column beside the modelled ones reads as though it drives something", and
# the label is what keeps that rule true while honouring the instruction.
# hrc_germany IS the Netherlands price driver in Tata Steel's Excel model,
# which is why it earns a place; that model is outside the scoring path.
WATCH_INPUTS = {
    "hrc_germany": "Germany HRC, US$/t, Kotak metals pack, a monthly print "
                   "carried daily. Drives the NL price in Tata Steel's Excel "
                   "model; no score",
    "hrc_uk": "UK HRC, US$/t, Kotak metals pack, a monthly print carried "
              "daily. Watch only; no score",
}

# What-moved GROUPS, in display order (PM, same day: "group the commodity
# series by commodity type: Steel ones together with Steel header, iron
# different, fuel different"). An id missing from here lands in "Other",
# never off the page — a new price_link must show up even if nobody
# remembers this map.
MOVER_GROUPS = [
    ("Steel", ["hrc_india_inr", "rebar_india_primary_inr",
               "hrc_germany", "hrc_uk"]),
    ("Iron ore", ["iron_ore_china_cfr62", "nmdc_fines_inr",
                  "nmdc_lumps_inr", "nmdc_sales_ttm_mt"]),
    ("Fuel & coal", ["coking_coal_spot_aus", "thermal_coal_seaborne",
                     "thermal_coal_indonesia_6322", "cp_coke", "brent",
                     "coal_eauction_realisation_inr",
                     "coal_fsa_realisation_inr", "coalindia_offtake_ttm_mt"]),
    ("Aluminium & alumina", ["lme_aluminium", "alumina_index",
                             "al_scrap_midwest", "can_sheet_spread"]),
    ("Zinc, copper & silver", ["lme_zinc", "lme_copper", "silver"]),
    ("Cement", ["cement_price_india_inr", "cement_price_north_inr",
                "cement_price_east_inr", "cement_price_south_inr"]),
]


def input_history(entity_id: str) -> dict:
    """Price series for ONE modelled input — the Overview's what-moved rows
    expand into this chart on click, the OI-row grammar (2026-09-08, PM).

    SCOPE GUARD: only ids the what-moved table itself lists (price_linked in
    some spec) are served — the endpoint mirrors the table, so it cannot be
    used to chart a parked column and make it read as if it drives something.

    Two years of rows, not all of them: the table's question is "what moved
    lately"; a 2011-to-date cement series at monthly cadence renders as a
    plausible-looking staircase that hides the recent move the click was
    about. The full span is stated in the payload so the cut is visible.

    `source` rides on every row because several series change custody
    mid-stream (pack -> westmetall on lme_zinc, NULL -> yahoo on
    alumina_index) and a shock whose endpoints have different sources is
    worth checking before trusting — the chart captions the mix.
    """
    if entity_id not in _price_linked_ids() and entity_id not in WATCH_INPUTS:
        return {"error": f"'{entity_id}' is not a modelled input "
                         "(nothing price_links it)"}
    conn = connect()
    span = conn.execute(
        "SELECT MIN(date) a, MAX(date) b, COUNT(*) n FROM prices "
        "WHERE entity_id=? AND close IS NOT NULL", (entity_id,)).fetchone()
    if not span or not span["n"]:
        conn.close()
        return {"error": f"no priced rows for '{entity_id}'"}
    rows = conn.execute(
        "SELECT date, close, source FROM prices WHERE entity_id=? "
        "AND close IS NOT NULL AND date >= date(?, '-730 day') "
        "ORDER BY date", (entity_id, span["b"])).fetchall()
    conn.close()
    return {"id": entity_id,
            "rows": [{"date": r["date"], "close": r["close"],
                      "source": r["source"] or "legacy"} for r in rows],
            "first_ever": span["a"], "n_ever": span["n"]}


# _vahan_run() and VAHAN_DUE REMOVED 2026-10-21 with the Auto tab: the
# afternoon Vahan run no longer exists, so the Overview has nothing to warn on.


def overview() -> dict:
    """One screen: did the run work, what is stale, where did the book land.

    THIS IS ASSEMBLED FROM WHAT THE RUN ACTUALLY WROTE, not recomputed. The
    scores come from `pillar_scores` and the sizing from conviction.py, so this
    tab and the Pair tab cannot disagree — a recomputed overview would drift from
    the persisted tape the moment an override was active, and then the first
    screen of the app would be the one telling a different story.
    """
    import datetime as dt
    import sys as _sys

    _sys.path.insert(0, str(REPO / "packages" / "score"))
    _sys.path.insert(0, str(REPO / "packages" / "core"))
    import conviction as cv       # noqa: E402
    import freshness              # noqa: E402

    today = dt.date.today().isoformat()
    out: dict = {"as_of": today}

    # ---- last run -------------------------------------------------------
    st = _read_json(REPO / "data" / "refresh" / "status.json")
    if st:
        out["run"] = {
            "day": st.get("day"), "finished": st.get("finished"),
            "ok": st.get("ok"),
            "steps": [{"step": x.get("step"), "status": x.get("status"),
                       "detail": x.get("data_age") or x.get("error") or ""}
                      for x in (st.get("steps") or [])],
            "manual": st.get("manual") or [],
        }
        # A refresh that ran YESTERDAY and left a green status file is the exact
        # thing this repo keeps getting caught by, so say the age out loud.
        if st.get("day") and st["day"] != today:
            out["run"]["warning"] = (
                f"last refresh was {st['day']}, not {today} — everything below "
                f"is that run's output")
    else:
        out["run"] = {"warning": "no data/refresh/status.json — the refresh has "
                                 "never completed on this machine"}

    fe = _read_json(REPO / "data" / "refresh" / "frontend.json")
    if fe:
        out["frontend"] = {"ok": fe.get("ok"), "n_routes": fe.get("n_routes"),
                           "n_failed": fe.get("n_failed"),
                           "problems": fe.get("problems") or [],
                           "warnings": fe.get("warnings") or []}

    # ---- feeds ----------------------------------------------------------
    fr = freshness.check()
    out["feeds"] = {
        "ok": fr["ok"], "n_stale": fr["n_stale"],
        "n_series": len(fr["series"]),
        "stale": [{"series": x["series"], "feed": x["feed"],
                   "age": x["age_txt"], "last": x["last_date"]}
                  for x in fr["stale"]],
        "parked": sum(1 for x in fr["series"] if x["kind"] == "parked"),
        "oi": fr.get("oi"),
    }

    # ---- the book -------------------------------------------------------
    import json as _json
    conn = connect()
    as_of = conn.execute("SELECT MAX(as_of) FROM pillar_scores").fetchone()[0]
    names = {}
    for r in conn.execute(
            "SELECT entity_id, pillar, score, withheld, detail FROM "
            "pillar_scores WHERE as_of=?", (as_of,)):
        d = names.setdefault(r["entity_id"],
                             {"pillars": {}, "withheld": [], "placeholders": {}})
        d["pillars"][r["pillar"]] = r["score"]
        if r["score"] is None and r["withheld"]:
            d["withheld"].append(r["pillar"])
        # A placeholder is a real score with detail.placeholder set, so it is
        # invisible to any consumer that only looks at the number. The page has
        # to be told, or a manufactured 3.00 renders identically to a measured
        # one — which is the entire risk of having placeholders at all.
        if r["detail"]:
            try:
                det = _json.loads(r["detail"])
            except Exception:
                det = {}
            if det.get("placeholder"):
                d["placeholders"][r["pillar"]] = {
                    "value": det.get("value"),
                    "reason": det.get("reason"),
                    "granted": det.get("granted"),
                    "granted_by": det.get("granted_by"),
                    "review_trigger": det.get("review_trigger"),
                    "overdue": det.get("overdue"),
                    "withheld_reason": det.get("withheld_reason"),
                }

    book = []
    for eid, d in names.items():
        pil = {k: v for k, v in d["pillars"].items() if v is not None}
        c = cv.conviction(pil)
        size = c.get("size")
        book.append({
            "entity": eid,
            "composite": d["pillars"].get("composite"),
            "economics": d["pillars"].get("economics"),
            "valuation": d["pillars"].get("valuation"),
            "mood": d["pillars"].get("mood"),
            "guidance": d["pillars"].get("guidance"),
            "withheld": d["withheld"],
            "placeholders": d["placeholders"],
            "size": size,
            # The two thresholds are specs/scoring.yaml's, not new numbers:
            # 1.00 = a 5%-of-EBITDA move at neutral qualifiers, 0.28 = the 1.5%
            # materiality floor.
            "verdict": (None if size is None else
                        "FULL" if size >= 1.0 else
                        f"{size * 100:.0f}%" if size >= 0.28 else "no trade"),
            "why": c.get("why"),
        })
    book.sort(key=lambda r: -(r["composite"] or 0))
    out["as_of_scores"] = as_of
    out["book"] = book
    # Hoisted to the top level too, so the tab can carry one banner rather than
    # relying on the reader noticing a marker in a table cell.
    out["placeholders"] = [
        {"entity": b["entity"], "pillar": k, **v}
        for b in book for k, v in (b["placeholders"] or {}).items()]

    # ---- what actually moved today --------------------------------------
    # Only series a spec price_links. A "today's movers" list padded with the 27
    # parked steel series would read as though they drive something.
    linked = _price_linked_ids()
    group_of = {e: g for g, ids in MOVER_GROUPS for e in ids}

    movers = []
    for eid in sorted(linked | set(WATCH_INPUTS)):
        # The European HRC columns are MONTHLY prints the pack forward-fills
        # daily (Germany: 1st of each month, last change 2026-09-01), so 30
        # rows is less than one print and always read "flat 30d+". The watch
        # rows look back ~a year; the modelled rows keep 30, unchanged.
        hist = conn.execute(
            "SELECT date, close, source FROM prices WHERE entity_id=? "
            "AND close IS NOT NULL ORDER BY date DESC LIMIT ?",
            (eid, 400 if eid in WATCH_INPUTS else 30)).fetchall()
        if not hist:
            movers.append({"id": eid, "last": None, "date": None,
                           "source": None, "chg_pct": None, "moved_on": None})
            continue
        last, chg, moved_on = hist[0], None, None
        for h in hist[1:]:
            if h["close"] != last["close"]:
                if h["close"]:
                    chg = (last["close"] - h["close"]) / h["close"] * 100.0
                break
            moved_on = h["date"]
        movers.append({"id": eid, "last": last["close"], "date": last["date"],
                       "source": last["source"] or "legacy", "chg_pct": chg,
                       "moved_on": moved_on})
    for m in movers:
        m["group"] = group_of.get(m["id"], "Other")
        m["watch"] = m["id"] in WATCH_INPUTS and m["id"] not in linked
        if m["watch"]:
            m["note"] = WATCH_INPUTS[m["id"]]
    # Group in MOVER_GROUPS order, "Other" last; biggest move first inside.
    gidx = {g: i for i, (g, _ids) in enumerate(MOVER_GROUPS)}
    movers.sort(key=lambda r: (gidx.get(r["group"], len(MOVER_GROUPS)),
                               -abs(r["chg_pct"] or 0)))
    out["movers"] = movers
    out["mover_groups"] = [g for g, _ in MOVER_GROUPS] + ["Other"]

    # ---- positioning ----------------------------------------------------
    oi = conn.execute(
        "SELECT o.entity_id, o.date, o.buildup, o.buildup_15d, "
        "o.oi_percentile, o.oi_percentile_15d, o.z_score_3m, "
        "o.pct_vs_median_3m "
        "FROM oi o JOIN (SELECT entity_id, MAX(date) d FROM oi GROUP BY "
        "entity_id) m ON o.entity_id=m.entity_id AND o.date=m.d "
        "ORDER BY o.entity_id").fetchall()
    out["positioning"] = [dict(r) for r in oi]
    conn.close()
    return out


_BUBBLES_CACHE: dict = {}


def oi_bubbles() -> dict:
    """F2 sector-positioning bubbles: per-sector daily OI level (Rs cr) and
    new-positioning flow, full F&O universe, for the Flows tab's animation.

    Aggregates ~55k fo_oi rows; memoised on (max date, row count) so the
    once-per-morning data change pays the ~80ms and every reload after is a
    dict lookup — the page must render in ms and identically per reload.
    """
    conn = connect()
    key = conn.execute("SELECT MAX(date), COUNT(*) FROM fo_oi").fetchone()
    key = (key[0], key[1])
    if _BUBBLES_CACHE.get("key") == key:
        conn.close()
        return _BUBBLES_CACHE["val"]

    smap = {r[0]: r[1] for r in
            conn.execute("SELECT symbol, sector FROM fo_sector_map")}
    lvl: dict = {}
    flw: dict = {}
    for sym, d, oi, chg, close in conn.execute(
            "SELECT symbol, date, oi_shares, oi_chg, close FROM fo_oi "
            "ORDER BY date"):
        sec = smap.get(sym)
        if not sec:
            continue  # names that left the F&O universe — tiny tail
        lvl.setdefault(d, {}).setdefault(sec, 0.0)
        flw.setdefault(d, {}).setdefault(sec, 0.0)
        lvl[d][sec] += oi * close / 1e7
        flw[d][sec] += chg * close / 1e7
    conn.close()
    dates = sorted(lvl)
    if not dates:
        return {"error": "fo_oi is empty - run fo_bhavcopy.py --map --load"}
    sectors = sorted({s for d in lvl.values() for s in d},
                     key=lambda s: -lvl[dates[-1]].get(s, 0))
    short = {
        "Financial Services": "Financials", "Capital Goods": "Cap Goods",
        "Information Technology": "IT", "Metals & Mining": "Metals",
        "Oil Gas & Consumable Fuels": "Oil & Gas", "Healthcare": "Health",
        "Automobile and Auto Components": "Autos",
        "Telecommunication": "Telecom",
        "Fast Moving Consumer Goods": "FMCG", "Power": "Power",
        "Consumer Services": "Cons Svcs", "Consumer Durables": "Durables",
        "Services": "Services", "Construction Materials": "Cement",
        "Realty": "Realty", "Construction": "Constr", "Chemicals": "Chems",
        "Textiles": "Textiles",
    }
    val = {
        "dates": dates,
        "total": [round(sum(lvl[d].values())) for d in dates],
        "sectors": [{
            "name": s, "short": short.get(s, s[:9]),
            "lvl": [round(lvl[d].get(s, 0)) for d in dates],
            "flw": [round(flw[d].get(s, 0)) for d in dates],
        } for s in sectors],
    }
    _BUBBLES_CACHE.update(key=key, val=val)
    return val


# deliveries_coverage() lived here for part of 2026-09-05 and was removed
# the same day at the PM's instruction ("no insights"). The deliveries
# table keeps loading; review/sector_flows.py still reads it.


def oi_movers(date: str | None, win: int = 5) -> dict:
    """Top and bottom stock-level positioning flows over `win` sessions ending
    at `date` (default: newest). Flow = sum(oi_chg x close)/1e7 — the rupee
    value of positions actually added or removed, the same measure as the
    bubbles' fill. pct = that net against the name's OI at the window start,
    so a 200cr add to a small name reads louder than to HDFC Bank."""
    win = max(1, min(int(win or 5), 60))
    conn = connect()
    dates = [r[0] for r in conn.execute(
        "SELECT DISTINCT date FROM fo_oi ORDER BY date")]
    if not dates:
        conn.close()
        return {"error": "fo_oi is empty"}
    if date not in dates:
        date = dates[-1]
    i1 = dates.index(date)
    i0 = max(0, i1 - win + 1)
    d0, d1 = dates[i0], dates[i1]
    smap = {r[0]: r[1] for r in
            conn.execute("SELECT symbol, sector FROM fo_sector_map")}
    flows: dict[str, float] = {}
    base: dict[str, float] = {}
    for sym, d, oi, chg, close in conn.execute(
            "SELECT symbol, date, oi_shares, oi_chg, close FROM fo_oi "
            "WHERE date>=? AND date<=?", (d0, d1)):
        if sym not in smap:
            continue
        flows[sym] = flows.get(sym, 0.0) + chg * close / 1e7
        if d == d0:
            base[sym] = oi * close / 1e7
    conn.close()
    rows = sorted(flows.items(), key=lambda kv: kv[1])

    def fmt(sym, v):
        b = base.get(sym)
        return {"symbol": sym, "sector": smap.get(sym, "?"),
                "flow_cr": round(v),
                "pct_of_oi": round(100 * v / b, 1) if b else None}
    return {"date_from": d0, "date_to": d1, "win": win,
            "in": [fmt(s, v) for s, v in reversed(rows[-6:])],
            "out": [fmt(s, v) for s, v in rows[:6]]}


def _mark_repeated_bullets(brief: dict, mdir, brief_date: str) -> None:
    """Mark brief bullets whose MAIL already appeared in an earlier brief.

    The sweep window is 24h and the brief runs daily, so the windows overlap:
    a note received yesterday morning is a legitimate candidate two mornings
    running, and the agent that writes the brief cannot be trusted to
    remember what it showed before (a fresh agent writes each brief). This is
    the deterministic guard — PM instruction 2026-09-08: a mail shown before
    is MARKED stale, never dropped, so the page greys it rather than hiding
    that the mail exists.

    IDENTITY IS THE MAIL, NOT THE WORDS ALONE. Bullets are rewritten each
    day, so neither the text nor the source line identifies a mail by
    itself; the match combines them. Sources ("Broker — subject") are
    normalised (case, punctuation, FW:/RE: tokens, the "(+N more in
    Outlook)" suffix) and compared by prefix either way (>=20 chars) because
    agents truncate long subjects differently between days. Text overlap is
    shared-token share against the smaller bullet (words >=3 chars) — the
    same mail re-bulleted keeps its numbers even when the sentence is
    rewritten.

    A source is ONE-OFF when it appeared on exactly one previous brief date
    — dated subjects ("week ended 04 Sep 2026") key each issue separately,
    so a weekly's new issue is one-off too. A RECURRING source ("Basic
    materials - daily news and prices") shows up every morning with new
    content and gets no benefit of the doubt. A bullet is stale when its
    source matches a previous bullet's and:

      1. received HH:MM also matches — for a recurring source the text must
         echo too (>=0.25 overlap), because consecutive dailies land minutes
         apart and can collide on HH:MM; for a one-off source the time match
         settles it.
      2. no time match, one-off source, text echoes (>=0.25) — the forwarded
         copy: yesterday's brief cited the original Nomura steel weekly at
         03:08, today's agent bulleted the FW: of the same issue at 11:23.

    Calibrated 2026-09-08 against the real 09-07/09-08 pair: marks the
    repeated Kotak items (same mail, same minute, echoed text), the FW:'d
    Nomura weekly and the re-run CLSA VRRR note; leaves the NEW day's Kotak
    daily (08:56 vs 08:53, different content) fresh.

    Writes `seen_on` (the latest earlier brief date) onto matching bullets;
    everything else is untouched. Marking must never break the page: any
    failure leaves the brief unmarked.
    """
    import re as _re
    try:
        sectors = (brief.get("mail") or {}).get("sectors") or []
        if not sectors:
            return

        def norm(s):
            s = (s or "").lower()
            s = _re.sub(r"\(\+\d+ more[^)]*\)", " ", s)
            s = _re.sub(r"\b(fw|re|fwd)\b", " ", s)
            s = _re.sub(r"[^a-z0-9]+", " ", s).strip()
            return s

        def toks(s):
            return {w for w in norm(s).split() if len(w) >= 3}

        def match(a, b):
            return len(a) >= 20 and len(b) >= 20 and (
                a.startswith(b) or b.startswith(a))

        def echo(a, b):
            if not a or not b:
                return False
            return len(a & b) / min(len(a), len(b)) >= 0.25

        # previous briefs, newest first, at most 7 — the overlap is one day
        # by construction, the rest is insurance against a skipped morning
        prev = sorted(
            (m.group(1) for p in mdir.glob("brief_*.json")
             if (m := _re.match(r"brief_(\d{4}-\d{2}-\d{2})\.json$", p.name))
             and m.group(1) < brief_date),
            reverse=True)[:7]
        seen = []            # (norm_source, received, text_tokens, brief_date)
        src_dates: dict = {}  # norm_source -> set of brief dates
        for d in prev:
            doc = _read_json(mdir / f"brief_{d}.json") or {}
            for sec in (doc.get("mail") or {}).get("sectors") or []:
                for b in sec.get("bullets") or []:
                    ns = norm(b.get("source"))
                    if not ns:
                        continue
                    seen.append((ns, (b.get("received") or "").strip(),
                                 toks(b.get("text")), d))
                    src_dates.setdefault(ns, set()).add(d)

        for sec in sectors:
            for b in sec.get("bullets") or []:
                ns = norm(b.get("source"))
                rc = (b.get("received") or "").strip()
                tk = toks(b.get("text"))
                if not ns:
                    continue
                hit = None
                for ps, pr, pt, pd in seen:
                    if not match(ns, ps):
                        continue
                    one_off = len(src_dates.get(ps, ())) == 1
                    same = ((rc and rc == pr and (one_off or echo(tk, pt)))
                            or (one_off and echo(tk, pt)))
                    if same and (hit is None or pd > hit):
                        hit = pd
                if hit:
                    b["seen_on"] = hit
    except Exception:
        pass  # a marking failure must never take the brief down with it


def morning() -> dict:
    """The morning brief: pre-market globals + broker-mail actionables.

    ASSEMBLED FROM FILES, NEVER FETCHED HERE. morning_markets.py (python,
    unattended) writes markets_YYYY-MM-DD.json; the morning-brief skill
    (agent — it needs the M365 MCP and judgment) writes brief_YYYY-MM-DD.json.
    This endpoint only reads the newest of each and says HOW OLD it is. A
    request must never trigger a network fetch — the page has to render in
    milliseconds and identically on every reload, or the first screen becomes
    the flakiest one.

    STALENESS IS THE CONTRACT. Yesterday's brief rendering as this morning's
    is the same failure the refresh light exists for, so both halves carry
    their file date and a warning whenever it is not today's. The tab must
    render the warning, not just the bullets.
    """
    import datetime as dt
    import re as _re

    today = dt.date.today().isoformat()
    out: dict = {"as_of": today, "markets": None, "brief": None, "warnings": []}
    mdir = REPO / "data" / "morning"

    def newest(prefix: str):
        # Parse the date OUT of the name rather than trusting mtime (OneDrive
        # rewrites mtimes) or lexical order of anything non-ISO.
        best, best_d = None, None
        if mdir.exists():
            for p in mdir.glob(f"{prefix}_*.json"):
                m = _re.match(rf"{prefix}_(\d{{4}}-\d{{2}}-\d{{2}})\.json$",
                              p.name)
                if m and (best_d is None or m.group(1) > best_d):
                    best, best_d = p, m.group(1)
        return best, best_d

    for prefix, key, maker in (
            ("markets", "markets", "python packages/adapters/morning_markets.py"),
            ("brief", "brief", "the morning-brief skill (agent)")):
        p, d = newest(prefix)
        if p is None:
            out["warnings"].append(f"no {prefix} file yet — run {maker}")
            continue
        doc = _read_json(p)
        if doc is None:
            out["warnings"].append(f"{p.name} exists but does not parse")
            continue
        out[key] = doc
        if key == "brief":
            # deterministic repeat-mail marking — see _mark_repeated_bullets
            _mark_repeated_bullets(doc, mdir, d)
        # PM, 2026-10-27: weekends run the MAIL only (daily-full-refresh), so
        # Saturday and Sunday write a brief but no markets file. Friday's
        # markets file is then the current one, not a failure to warn about.
        td = dt.date.today()
        fri = (td - dt.timedelta(days=td.weekday() - 4)).isoformat() if td.weekday() >= 5 else None
        if d != today and not (key == "markets" and fri and d >= fri):
            out["warnings"].append(
                f"{prefix} is from {d}, not {today} — run {maker}")
    # Results today (PM, 2026-10-28): the first line of the Broker mail
    # section, "During market: a, b / Post-market: c, d". TODAY'S FILE ONLY —
    # yesterday's list is yesterday's names, so an old file is not shown at
    # all, and its absence is a warning (it runs weekends too, unlike markets).
    rp = mdir / f"results_{today}.json"
    out["results"] = _read_json(rp) if rp.exists() else None
    if out["results"] is None:
        out["warnings"].append(
            "results-today check has not run — python packages/adapters/results_today.py")
    elif (out["results"].get("errors") or []) and not out["results"].get("rows"):
        out["warnings"].append("results-today check failed: "
                               + "; ".join(out["results"]["errors"]))
    # Sector positioning (PM, 2026-11-23: "Yes, Morning read"): the daily
    # review's one-line-per-sector OI read, on the page every morning. It
    # rides on THIS route so the vault export needs no new entry. Read-only
    # off fo_oi, no network; a failure is one warning, never a broken tab.
    out["sector_oi"] = _sector_oi()
    if out["sector_oi"] and out["sector_oi"].get("error"):
        out["warnings"].append("sector positioning: " + out["sector_oi"]["error"])
    return out


_SECTOR_OI_CACHE: dict = {}


def _sector_oi() -> dict | None:
    """sector_oi.build(), cached on fo_oi's newest date and row count (the
    build is ~0.3s and the Overview is the first screen)."""
    try:
        sys.path.insert(0, str(REPO / "packages" / "book"))
        import sector_oi as _so
        key = tuple(connect().execute(
            "SELECT MAX(date), COUNT(*) FROM fo_oi").fetchone())
        if _SECTOR_OI_CACHE.get("key") != key:
            _SECTOR_OI_CACHE["key"] = key
            _SECTOR_OI_CACHE["val"] = _so.build()
        return _SECTOR_OI_CACHE["val"]
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


def flows() -> dict:
    """F1-F4 readiness, measured against the store rather than read off a doc.

    docs/FLOWS.md is dated 2026-08-19 and its blocker table was verified once, by
    hand. Restating it in the page would go stale silently the first time one of
    those blockers was cleared — the failure mode the doc itself warns about. So
    every row below is probed live.
    """
    conn = connect()

    def scalar(sql, args=()):
        try:
            return conn.execute(sql, args).fetchone()[0]
        except Exception:
            return None

    n_prices = scalar("SELECT COUNT(*) FROM prices") or 0
    n_volume = scalar("SELECT COUNT(volume) FROM prices") or 0
    n_regime = scalar("SELECT COUNT(*) FROM sector_regime") or 0
    n_idx = scalar("SELECT COUNT(*) FROM entities WHERE kind='index'") or 0
    idx = [r[0] for r in conn.execute(
        "SELECT id FROM entities WHERE kind='index'")]
    oi_names = scalar("SELECT COUNT(DISTINCT entity_id) FROM oi") or 0
    oi_dates = scalar("SELECT COUNT(DISTINCT date) FROM oi") or 0
    oi_last = scalar("SELECT MAX(date) FROM oi")
    px_names = scalar(
        "SELECT COUNT(DISTINCT entity_id) FROM prices p JOIN entities e "
        "ON e.id=p.entity_id WHERE e.kind='company'") or 0

    inputs = [
        {"input": "dispersion", "source": "intra_sector_return_dispersion, 20d",
         "state": "ready",
         "detail": f"{px_names} names carry daily closes; nothing else needed"},
        {"input": "breadth_pct", "source": "pct_of_sector_above_50dma",
         "state": "ready" if px_names >= 8 else "thin",
         "detail": f"computable, but over {px_names} names a percentage moves in "
                   f"{100 // max(px_names, 1)}pp steps"},
        {"input": "rel_strength", "source": "sector_index_vs_nifty, 60d",
         "state": "blocked",
         "detail": (f"needs a sector benchmark and NIFTY. `prices` holds "
                    f"{n_idx} index series ({', '.join(idx) or 'none'}) and "
                    f"neither is one of them")},
        {"input": "turnover_pctile",
         "source": "sector_turnover_vs_own_history, 252d",
         "state": "blocked",
         "detail": (f"`prices.volume` is NULL on all {n_prices:,} rows. The "
                    f"column has existed since the schema was written and the "
                    f"Yahoo payload carries volume; nothing has ever inserted "
                    f"one")},
        {"input": "flow_fii", "source": "fii_sector_flow, 20d",
         "state": "blocked",
         "detail": "no source, no adapter, never probed"},
    ]

    n_mr = scalar("SELECT COUNT(*) FROM market_regime") or 0
    mr_last = scalar("SELECT MAX(as_of) FROM market_regime")

    monitors = [
        {"id": "F1", "monitor": "Risk on / risk off",
         "question": "is the market paying for risk at all today",
         "scope": "market-wide", "lands_in": "market_regime",
         "state": f"LIVE, {n_mr} sessions",
         "detail": (f"Built 2026-09-02 from the coach's framing: sign patterns "
                    f"of (equity, bond price, gold) -> 8 named states + a quiet "
                    f"overlay, a SOX-IGV rotation overlay, and a windowed "
                    f"flow-spell layer. Newest {mr_last}. specs/flows.yaml is "
                    f"the frozen method; regime.py --backtest is the evidence")},
        {"id": "F2", "monitor": "Sector activity",
         "question": "which sectors are being worked, which are ignored",
         "scope": "per sector", "lands_in": "sector_regime (read by nothing)",
         "state": f"table exists, {n_regime} rows",
         "detail": ("`out_of_flavour` (actively sold, shorts work) and `ignored` "
                    "(nobody looking, nothing expresses either way) are "
                    "different states, not degrees. Whatever computes these must "
                    "not collapse them onto one bullish/bearish axis")},
        {"id": "F3", "monitor": "Investor sentiment",
         "question": "who is doing it - FII / DII / retail, cash vs derivatives",
         "scope": "market + sector", "lands_in": "sector_regime.flow_fii",
         "state": "blocked", "detail": "same blocker as flow_fii above"},
        {"id": "F4", "monitor": "Crowding",
         "question": "is this specific name already full",
         "scope": "per entity", "lands_in": "oi",
         "state": "data present, unread",
         "detail": (f"`oi` holds {oi_dates} dates x {oi_names} names, newest "
                    f"{oi_last}. Nothing in `score/` reads it, so crowding is "
                    f"captured and unused")},
    ]

    # ---- F1: the market regime read (built 2026-09-02) --------------------
    # Read from the PERSISTED table, matrix recomputed over it in-process —
    # a few ms over ~2.5k rows, and the page must never trigger a fetch.
    # The transition percentages are EMPIRICAL BASE RATES over the classified
    # history, not a model.
    f1 = None
    try:
        import datetime as _dt

        import regime as rg
        mr = conn.execute(
            "SELECT as_of, state, loud_state, quiet, z_eq, z_bond, z_gold, "
            "rot_z, rotation, flow_intensity, flow_driver, spell_quiet, "
            "spec_version FROM market_regime ORDER BY as_of").fetchall()
        if mr:
            days = [dict(r) for r in mr]
            tr = rg.transitions(days)
            last = days[-1]
            nxt = sorted(tr["pct"].get(last["state"], {}).items(),
                         key=lambda kv: -kv[1])
            spell_run = 0
            for d in reversed(days):
                if (d["spell_quiet"] is None
                        or d["spell_quiet"] != last["spell_quiet"]):
                    break
                spell_run += 1
            # US close T-1/T-2 is normal from India; beyond ~6 calendar days
            # the read is STALE and the tab must lead with that, not with a
            # regime nobody refreshed (invariant 3: old and unchanged must be
            # distinguishable).
            stale_days = (_dt.date.today()
                          - _dt.date.fromisoformat(last["as_of"])).days
            f1 = {
                **{k: last[k] for k in
                   ("as_of", "state", "loud_state", "quiet", "z_eq", "z_bond",
                    "z_gold", "rot_z", "rotation", "flow_intensity",
                    "flow_driver", "spell_quiet", "spec_version")},
                "spell_run": spell_run,
                "stale_days": stale_days,
                "stale": stale_days > 6,
                "n_observations": sum(tr["counts"].get(last["state"], {})
                                      .values()),
                "next": [{"state": s, "pct": round(v, 1),
                          "base": round(tr["base"].get(s, 0.0), 1)}
                         for s, v in nxt],
                "base": {s: round(v, 1) for s, v in tr["base"].items()},
                "n_days": tr["n_days"],
                "first": days[0]["as_of"],
                "strip": [{k: d[k] for k in
                           ("as_of", "state", "quiet", "spell_quiet",
                            "rotation")} for d in days[-15:]],
            }
    except Exception as e:  # the readiness tables must render regardless
        f1 = {"error": str(e)}

    # ---- W1: the week-scale read the tab LEADS with. Since 2026-09-08 the
    # lead is the ROLLING past week, updated every US session (PM: "update
    # daily... show weekly trend but calculate past week on a rolling
    # basis"), with the Friday-to-Friday layer kept as the trend strip and
    # the evidence base — superseding the 2026-09-03 Friday-week lead.
    # Computed on demand from flow_series — a pure function of stored prices
    # + the spec, a few ms; persisting it would only add a staleness mode.
    # f1 stays in the payload: the spell lives there and the review layer
    # will want the daily states.
    try:
        import regime as rg2
        w1 = rg2.weekly_view()
    except Exception as e:
        w1 = {"error": str(e)}
    conn.close()

    return {
        "w1": w1,
        "f1": f1,
        "note": ("Flows never sets direction, and since 2026-08-24 it does not "
                 "enter scoring at all - the gate multiplier was removed from "
                 "conviction.py, where it had sat at a permanent 1.0 and printed "
                 "as though permission had been checked. Flows answers whether a "
                 "correct call can be expressed, for a human reading this tab. "
                 "Added as a weighted term it would start recommending whatever "
                 "is most crowded."),
        "doc": "docs/FLOWS.md",
        "sector_regime_rows": n_regime,
        "inputs": inputs,
        "monitors": monitors,
        "n_ready": sum(1 for x in inputs if x["state"] == "ready"),
        "n_inputs": len(inputs),
    }


def book_snap_dates() -> list[str]:
    """Stored book snapshot dates, ascending — the Book tab's date picker."""
    conn = connect()
    try:
        return [r[0] for r in conn.execute(
            "SELECT snap_date FROM book_snapshots ORDER BY snap_date")]
    finally:
        conn.close()


def book_view(date: str | None = None) -> dict:
    """Cached on the Book inputs stamp (see book_inputs_stamp); _book_view computes."""
    return _book_memo(("book", (date or "").strip() or None), lambda: _book_view(date))


def _book_view(date: str | None = None) -> dict:
    """The PM's ACTUAL book — /api/book. Pair-wise IMS positions from the
    daily_review skill's snapshots, P&L chained across futures rolls by
    packages/book/book_io.py. Read-only here; nothing on this path writes.

    Model context is joined per leg through specs/book.yaml's ticker_map
    (Bloomberg root -> entity_id) — EMPTY until the desk fills it at
    calibration, because a guessed mapping glues the wrong model to a real
    position. An unmapped leg shows no composite, not a wrong one.

    `date` REPLAYS the book as of a past snapshot (PM, 2026-10-05: "add a date
    setting like we have for IT sector valuations"). Nothing is saved per day
    to make this work: pair_report already recomputes the chain, the YTD
    basis and the %-since-entry anchors from the snapshots up to `as_of`, so a
    past date is the same arithmetic on a shorter history. A date with no
    snapshot resolves to the latest snapshot ON OR BEFORE it, never after (a
    view of the 24th must not show the 25th's positions). The composites and
    review verdicts are clipped to the same date. Kelly is a today-only sizing
    tool with editable inputs, so it is withheld on a replay rather than shown
    with today's edges against a past book. The pair LIST is the dictation
    IN FORCE on the replayed date (specs/book.yaml `since`/`until`,
    book_io.pair_in_force) and each leg's SIDE is that snapshot's
    (book_io.reconcile_pair), so a pair held the other way round on that
    date reads `reversed` and a split one `broken`, never as dictated.
    """
    sys.path.insert(0, str(REPO / "packages" / "book"))
    import book_io
    snaps = book_snap_dates()
    latest = snaps[-1] if snaps else None
    req = (date or "").strip() or None
    as_of = latest
    if req and snaps:
        on_or_before = [d for d in snaps if d <= req]
        as_of = on_or_before[-1] if on_or_before else snaps[0]
    rep = book_io.pair_report(as_of=as_of) if snaps else book_io.pair_report()
    rep["snap_dates"] = snaps
    rep["latest"] = latest
    rep["requested"] = req
    rep["is_latest"] = (rep.get("as_of") == latest)

    cfg_path = REPO / "specs" / "book.yaml"
    tmap, carry, names, plabels = {}, {}, {}, {}
    if cfg_path.exists():
        import yaml
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        tmap = cfg.get("ticker_map") or {}
        carry = cfg.get("carry") or {}
        names = cfg.get("names") or {}
        # THE PM'S DICTATED PAIR LIST (06-09-2026) — the display truth. The
        # IMS tags are coarser clusters and stay internal.
        spec_pairs = cfg.get("pairs") or {}

    conn = connect()
    comp = {}
    # clipped to the book's date so a replay shows the composites that stood
    # then, not today's
    book_day = rep.get("as_of") or "9999-12-31"
    as_of = conn.execute("SELECT MAX(as_of) FROM pillar_scores WHERE as_of<=?",
                         (book_day,)).fetchone()[0]
    if as_of:
        for r in conn.execute(
                "SELECT entity_id, score FROM pillar_scores "
                "WHERE as_of=? AND pillar='composite'", (as_of,)):
            comp[r["entity_id"]] = r["score"]

    last_review = {}
    for r in conn.execute(
            "SELECT pair_tag, verdict, review_date, thesis_intact FROM "
            "book_pair_reviews WHERE review_date<=? ORDER BY review_date, id",
            (book_day,)):
        last_review[r["pair_tag"]] = {
            "verdict": r["verdict"], "date": r["review_date"],
            "thesis_intact": r["thesis_intact"]}

    # The page never prints the pair tag (PM, 06-09-2026) — pairs display as
    # Long_Short built from specs/book.yaml `names` (e.g. Coforge_Persistent),
    # unless the PM dictated a label in `pair_labels`.
    def _label(longs: list, shorts: list) -> str:
        L, S = "+".join(longs), "+".join(shorts)
        if L and S:
            return f"{L}_{S}"
        return f"{S} (short)" if S else f"{L} (long)"

    def _close(eid: str, upto: str):
        r = conn.execute(
            "SELECT close FROM prices WHERE entity_id=? AND date<=? "
            "ORDER BY date DESC LIMIT 1", (eid, upto)).fetchone()
        return r["close"] if r else None

    for p in rep["pairs"]:
        for leg in p["legs"]:
            # the map keys on the ticker's first token (IMS-Spec convention);
            # full-root fallback covers any hand-added entries
            tok = (leg["root"].split() or [""])[0]
            eid = tmap.get(tok) or tmap.get(leg["root"]) or tmap.get(leg["name"])
            leg["entity_id"] = eid
            leg["composite"] = comp.get(eid) if eid else None
            leg["name"] = names.get(tok, leg["name"])
            # %-SINCE-ENTRY per leg: latest close vs the trade anchor, in
            # precedence order entry_open -> entry_cost -> first-seen close.
            # The anchor is the OPEN of the entry day (PM rule 2026-09-07:
            # "the purpose is to see if the pair has worked out in thesis" —
            # the IMS avg cost blends adds and pre-capture history, so it
            # answers a different question). book_io._entry_anchor keeps the
            # anchor date fixed through resizes and pair-tag changes; it
            # resets only on a direction flip or a day out of the book. All
            # INR against INR — no FX leg by construction.
            leg["ret_pct"] = None
            if eid:
                base = (leg.get("entry_open") or leg.get("entry_cost")
                        or _close(eid, leg["first_seen"]))
                now = _close(eid, rep["as_of"])
                if base and now:
                    leg["ret_pct"] = round((now / base - 1) * 100, 2)
        p["long"] = [x["name"] for x in p["legs"] if x["side"] == "L"]
        p["short"] = [x["name"] for x in p["legs"] if x["side"] == "S"]
        p["label"] = _label(p["long"], p["short"])
        # THE PAIR % (PM example: long +10%, short -5% -> pair +15%): average
        # of long legs' price moves MINUS average of short legs'. Averaging
        # per side generalises the 1v1 example to 3- and 4-leg pairs without
        # double-counting a side. None if any leg lacks a price.
        lr = [x["ret_pct"] for x in p["legs"] if x["side"] == "L"]
        sr = [x["ret_pct"] for x in p["legs"] if x["side"] == "S"]
        if all(r is not None for r in lr + sr) and (lr or sr):
            lm = sum(lr) / len(lr) if lr else 0.0
            sm = sum(sr) / len(sr) if sr else 0.0
            p["ret_pct"] = round(lm - sm, 2)
        else:
            p["ret_pct"] = None
        p["review"] = last_review.get(p["pair"])
        # carry: desk-stated P&L from before the first snapshot (specs/book.yaml)
        c = carry.get(p["pair"])
        if c:
            p["carry"] = c
            p["pnl_total_with_carry"] = round(
                p["pnl_total"] + (c.get("pnl") or 0), 2)
    conn.close()
    for c in rep["closed"]:
        c["long"] = [names.get(n, n) for n in c.get("long") or []]
        c["short"] = [names.get(n, n) for n in c.get("short") or []]
        c["label"] = _label(c["long"], c["short"])
    rep["scores_as_of"] = as_of
    rep["n_mapped"] = sum(1 for p in rep["pairs"] for x in p["legs"]
                          if x.get("entity_id"))
    # Closed contracts with no live leg to sit on (full-year exports only —
    # book_io.pair_report). The dictated view is built from live legs, so
    # without this their YTD would drop out of the page while still being
    # in the IMS total. Listed by name on the strip, never guessed onto a pair.
    rep["closed_unmatched"] = [
        {**u, "tag": p["pair"]} for p in rep["pairs"]
        for u in p.get("closed_unmatched") or []] + [
        {"ticker": ", ".join(c["tickers"]), "tag": c["pair"],
         "pnl_ytd": c["pnl_ytd"], "pnl_mtd": 0.0, "pnl_dtd": 0.0}
        for c in rep.get("closed_tags") or []]
    # The same closed contracts BY NAME, for the Positions table's collapsible
    # "closed" row (PM, 2026-12-14: "instead of hovering, make a collapsible
    # feature that lists the entities and the final pnl"). A name's rolled
    # contracts and options sum into one line. A closed TAG (closed_tags) has
    # one P&L for all its tickers and cannot be split by name, so it stays one
    # line named by its tag and tickers; splitting it would invent numbers.
    by: dict = {}
    for u in rep["closed_unmatched"]:
        if u.get("root"):
            tok = (u["root"].split() or [u["ticker"]])[0]
            key, nm = tok, names.get(tok, tok)
        else:
            toks = list(dict.fromkeys(t.split()[0].split("=")[0]
                                      for t in u["ticker"].split(", ") if t))
            key = nm = f"{u['tag']} ({', '.join(names.get(t, t) for t in toks)})"
        g = by.setdefault(key, {"name": nm, "pnl_ytd": 0.0, "contracts": [],
                                "tag": u.get("tag")})
        g["pnl_ytd"] += u.get("pnl_ytd") or 0
        g["contracts"].append({"ticker": u["ticker"], "pnl_ytd": round(u.get("pnl_ytd") or 0, 2)})
    rep["closed_names"] = sorted(
        ({**g, "pnl_ytd": round(g["pnl_ytd"], 2)} for g in by.values()),
        key=lambda g: g["pnl_ytd"], reverse=True)

    # ---- the display view: the PM's dictated pairs over the stored legs ----
    # A leg may serve several pairs (TCS long vs three shorts). DOLLARS are
    # apportioned across a shared leg's pairs by the gross of the OPPOSITE
    # side of each pair (the long splits pro-rata over what it hedges), so
    # book totals still sum without double counting. PRICE-%s are never
    # apportioned — a % move is size-free. Falls back to the tag grouping
    # when no pairs are dictated.
    tokens: dict = {}
    # OPTIONS ARE NOT EQUITY LEGS. `LTM IS 10/27/26 C4100 Equity` splits to
    # the token `LTM` and, keyed that way, merged into the LTM future on
    # 2026-09-29 (qty 14, side flipped, since-entry re-anchored to 0.0%).
    # An option is a hedge ON a leg; it is kept out of the token merge and
    # surfaced through `unassigned` — the tab's existing "in no dictated
    # pair" callout — so it is loud rather than netted. book_io.is_option_root
    # carries the reasoning.
    hedges: list = []
    for p in rep["pairs"]:
        for leg in p["legs"]:
            if book_io.is_option_root(leg["root"]):
                hedges.append({
                    "token": leg["root"], "name": leg["name"],
                    "entity_id": leg["entity_id"], "composite": leg["composite"],
                    "book_side": leg["side"], "qty": leg["qty"] or 0,
                    "gross_pct": abs(leg["mv_pct"] or 0),
                    "gross_usd": abs(leg["mv_usd"] or 0),
                    "pnl_dtd": leg["pnl_dtd"] or 0, "pnl_mtd": leg["pnl_mtd"] or 0,
                    "pnl_total": leg["pnl_total"] or 0, "pnl_ytd": leg["pnl_ytd"] or 0,
                    "ytd_flags": leg.get("ytd_flags") or [],
                    "ret_pct": None, "first_seen": leg["first_seen"],
                    "entry_cost": leg["entry_cost"], "entry_open": None,
                    "ticker_now": leg["ticker_now"], "rolls": 0, "gap": False,
                    "is_option": True, "tag": p["pair"]})
                continue
            tok = (leg["root"].split() or [""])[0]
            t = tokens.setdefault(tok, {
                "token": tok, "name": leg["name"],
                "entity_id": leg["entity_id"], "composite": leg["composite"],
                "book_side": leg["side"], "qty": 0.0,
                "gross_pct": 0.0, "gross_usd": 0.0, "pnl_dtd": 0.0,
                "pnl_mtd": 0.0, "pnl_total": 0.0, "pnl_ytd": 0.0,
                "pnl_booked": 0.0, "ytd_flags": [],
                "ret_pct": leg["ret_pct"], "first_seen": leg["first_seen"],
                "entry_cost": leg["entry_cost"],
                "entry_open": leg["entry_open"],
                "ticker_now": leg["ticker_now"], "rolls": 0, "gap": False})
            t["qty"] += leg["qty"] or 0
            t["gross_pct"] += abs(leg["mv_pct"] or 0)
            t["gross_usd"] += abs(leg["mv_usd"] or 0)
            t["pnl_dtd"] += leg["pnl_dtd"] or 0
            t["pnl_mtd"] += leg["pnl_mtd"] or 0
            t["pnl_total"] += leg["pnl_total"] or 0
            t["pnl_ytd"] += leg["pnl_ytd"] or 0
            t["pnl_booked"] += leg.get("pnl_booked") or 0
            t["ytd_flags"] += leg.get("ytd_flags") or []
            t["rolls"] += leg["rolls"] or 0
            t["gap"] = t["gap"] or p.get("gap_risk", False)
            t["first_seen"] = min(t["first_seen"], leg["first_seen"])

    def _px_on(eid: str, day: str):
        """(price, basis) to anchor a leg at a pair's start: that day's OPEN,
        else that day's close — the same precedence as a leg's own anchor."""
        c2 = connect()
        try:
            r = c2.execute("SELECT open, close FROM prices WHERE entity_id=? AND date=?",
                           (eid, day)).fetchone()
        finally:
            c2.close()
        if r and r["open"]:
            return r["open"], "open"
        return (r["close"], "close") if r and r["close"] else (None, None)

    def _px_now(eid: str, upto: str):
        c2 = connect()
        try:
            r = c2.execute("SELECT close FROM prices WHERE entity_id=? AND date<=? "
                           "ORDER BY date DESC LIMIT 1", (eid, upto)).fetchone()
        finally:
            c2.close()
        return r["close"] if r else None

    if spec_pairs and tokens:
        view = []
        # The HELD side decides, not the dictated one (PM 2026-11-07; the
        # rule and the reason are at book_io.reconcile_pair). `label` stays
        # the dictated name because reviews, carry, Kelly edges, grading and
        # watches all key on it; `display` is what the row prints.
        held = {k: t["book_side"] for k, t in tokens.items()}
        # The dictation PLUS a pair per IMS tag for every held leg it does not
        # cover (PM 2026-11-24: "the tag like Power 1 should be enough";
        # book_io.tag_pairs has the rule). Replaces spec_pairs for the view.
        spec_pairs = book_io.effective_pairs(spec_pairs, rep.get("as_of"))
        # Only the pairs IN FORCE on this snapshot (book_io.pair_in_force, PM
        # 2026-11-09): a re-cut pair carries `until`, its successor `since`.
        for sector, plist in book_io.pairs_in_force(spec_pairs, rep.get("as_of")).items():
            for sp in plist or []:
                rc = book_io.reconcile_pair(str(sp.get("name")), sp.get("long") or [],
                                            sp.get("short") or [], held)
                if sp.get("tag"):
                    rc["note"] = f"paired by IMS tag {sp['tag']}; not in specs/book.yaml"
                view.append({"sector": sector, "label": str(sp.get("name")),
                             "L": rc["long"], "S": rc["short"], "rc": rc,
                             "since": sp.get("since")})
        # A held leg whose pair was retired and that no pair in force names
        # (ACEM after Dalmia, APAT after JSW went short) is drawn ALONE under
        # its old group, with no pair %: never re-paired by guess, and never
        # dropped, which would take a live position off the tab silently.
        for u in book_io.unpaired_legs(spec_pairs, rep.get("as_of"), held):
            nm = names.get(u["token"], u["token"])
            word = "long" if u["side"] == "L" else "short"
            view.append({"sector": u["group"], "label": u["token"],
                         "L": [u["token"]] if u["side"] == "L" else [],
                         "S": [u["token"]] if u["side"] == "S" else [],
                         "since": None,
                         "rc": {"direction": "unpaired", "display": f"{nm} ({word})",
                                "note": f"{nm} is {word} and in no dictated pair; it was "
                                        f"in {u['was']}, now retired. Pair it in specs/book.yaml"}})
        for v in view:
            v["_lg"] = sum(tokens[t]["gross_usd"] for t in v["L"] if t in tokens)
            v["_sg"] = sum(tokens[t]["gross_usd"] for t in v["S"] if t in tokens)
        member: dict = {}
        for v in view:
            for t in v["L"]:
                member.setdefault(t, []).append((v, "L"))
            for t in v["S"]:
                member.setdefault(t, []).append((v, "S"))

        def _share(tok: str, v: dict, side: str) -> float:
            mems = member[tok]
            if len(mems) == 1:
                return 1.0
            others = [(m["_sg"] if s == "L" else m["_lg"]) for m, s in mems]
            mine = v["_sg"] if side == "L" else v["_lg"]
            tot = sum(others)
            return (mine / tot) if tot > 0 else 1.0 / len(mems)

        out, assigned = [], set()
        for v in view:
            L = [tokens[t] for t in v["L"] if t in tokens]
            S = [tokens[t] for t in v["S"] if t in tokens]
            missing = [t for t in v["L"] + v["S"] if t not in tokens]
            if not L and not S:
                continue                    # pair fully off the book today
            assigned |= {t["token"] for t in L + S}
            agg = {"gross_pct": 0.0, "gross_usd": 0.0, "pnl_dtd": 0.0,
                   "pnl_mtd": 0.0, "pnl_total": 0.0, "pnl_ytd": 0.0}
            legs = []
            for side, arr in (("L", L), ("S", S)):
                for t in arr:
                    w = _share(t["token"], v, side)
                    for k in agg:
                        agg[k] += (t[k] or 0) * w
                    legs.append({**t, "side": side, "share": round(w, 3),
                                 "side_mismatch": t["book_side"] != side})
            # A DATED pair starts at its `since` (or when its last leg went on,
            # if later), and a leg held from before that is measured from the
            # OPEN of the start day, not from its own entry (PM 2026-11-09:
            # "fix it from the date it was taken"). JINDALSTEL_JSTL would
            # otherwise read Jindal's move since 04-09 against JSW's since
            # 06-11, a spread over two different windows.
            # Undated pairs keep each leg's own anchor, as before. HCLT_WPRO
            # and SYRMA_DIXON carry the same mixed windows (and Syrma's
            # anchor reset at its 28-10 cash -> futures switch), but the PM
            # has not asked for those to move, so they are left as they were.
            inception = max([t["first_seen"] for t in L + S] + [str(v.get("since") or "")])
            for lg in legs:
                if v.get("since") and lg["first_seen"] < inception and lg.get("entity_id"):
                    px, basis = _px_on(lg["entity_id"], inception)
                    now = _px_now(lg["entity_id"], rep["as_of"])
                    lg["ret_pct"] = round((now / px - 1) * 100, 2) if px and now else None
                    lg["anchor_px"], lg["anchor_date"], lg["anchor_basis"] = px, inception, basis
            lr = [lg["ret_pct"] for lg in legs if lg["side"] == "L"]
            sr = [lg["ret_pct"] for lg in legs if lg["side"] == "S"]
            ret = None
            # a "pair" with every leg on one side has no spread, and a lone
            # leg is not a pair: both withheld
            withheld = v["rc"]["direction"] in ("broken", "unpaired")
            if not withheld and all(r is not None for r in lr + sr) and (lr or sr):
                lm = sum(lr) / len(lr) if lr else 0.0
                sm = sum(sr) / len(sr) if sr else 0.0
                ret = round(lm - sm, 2)
            c = carry.get(v["label"])
            out.append({
                "sector": v["sector"], "label": v["label"],
                "ret_pct": ret, "inception": inception,
                "days": (dt_date(rep["as_of"]) - dt_date(inception)).days,
                "gross_pct": round(agg["gross_pct"], 6),
                "gross_usd": round(agg["gross_usd"], 0),
                "pnl_dtd": round(agg["pnl_dtd"], 2),
                "pnl_mtd": round(agg["pnl_mtd"], 2),
                "pnl_total": round(agg["pnl_total"], 2),
                # the calendar-YTD ledger book_io maintains — NOT the IMS YTD
                # column, which resets at every roll (PM 2026-09-18)
                "pnl_ytd": round(agg["pnl_ytd"], 2),
                "ytd_flags": sorted({f for t in L + S
                                     for f in (t["ytd_flags"] or [])}),
                "pnl_total_with_carry": (round(agg["pnl_total"] +
                    (c.get("pnl") or 0), 2) if c else None),
                "carry": c,
                "rolls": sum(t["rolls"] for t in L + S),
                "gap_risk": any(t["gap"] for t in L + S),
                "missing": missing, "legs": legs,
                "review": last_review.get(v["label"]),
                "direction": v["rc"]["direction"],
                "display": v["rc"]["display"],
                "direction_note": v["rc"]["note"],
            })
        rep["view"] = out
        rep["sectors_order"] = list(spec_pairs.keys())
        # Options ride in `unassigned` on purpose — that list is the loud
        # callout — and are also listed on their own as `hedges`.
        rep["unassigned"] = sorted(
            [t for k, t in tokens.items() if k not in assigned] + hedges,
            key=lambda t: -t["gross_usd"])
        rep["hedges"] = hedges
        # Kelly sizing over the dictated pairs (PM, 2026-09-25). Risk from
        # `prices`, edge = the case agents' pair juice (long lean − short
        # lean, PM 2026-10-22) — packages/book/kelly.py owns the rules and
        # the selftest. A failure here must not
        # take the Book tab down with it, so it lands as an error block.
        # Forward grading of each pair's selection (PM, 2026-10-05) —
        # packages/book/grading.py owns the rules and the selftest. Replays
        # with the date picker: prices and snapshots are clipped to as_of.
        # Read-only here; grades are FROZEN by `grading.py --run` (refresh
        # step and daily review), never by a page load.
        try:
            import grading
            gconn = grading.connect()
            try:
                rep["grading"] = grading.build(gconn, as_of=rep.get("as_of"))
            finally:
                gconn.close()
        except Exception as e:                       # noqa: BLE001
            rep["grading"] = {"error": f"{type(e).__name__}: {e}"}
        # Each leg's rolling 60-day move with its sector stripped out (PM,
        # 2026-10-21: replaces the mtd column). packages/book/sector_rel.py
        # owns the split and the selftest; replays with the date picker.
        try:
            import sector_rel
            sconn = grading.connect()
            try:
                # rolling: the live view runs to the latest close, not the
                # last pasted snapshot (a paste is days old by design); a
                # replay runs to its own date
                rel = sector_rel.build(sconn, list(dict.fromkeys(
                                           [l["entity_id"] for p in out for l in p["legs"]] +
                                           [t["entity_id"] for t in tokens.values()])),
                                       as_of=None if rep.get("is_latest", True) else rep.get("as_of"))
            finally:
                sconn.close()
            for p in out:
                for l in p["legs"]:
                    l["relsec"] = rel.get(l["entity_id"]) if l.get("entity_id") else None
            rep["relsec_rules"] = {"window_days": sector_rel.WINDOW_DAYS,
                                  "beta_sessions": sector_rel.BETA_SESSIONS}
        except Exception as e:                       # noqa: BLE001
            rel = {}
            rep["relsec_rules"] = {"error": f"{type(e).__name__}: {e}"}
        # ONE ROW PER STOCK for the Positions table (PM, 2026-12-14: "the book
        # tab is not working out ... instead of pairs, do individual stocks
        # now with direction depicted as red and green for short long").
        # Built from `tokens`, i.e. the book's own legs, WHOLE: nothing is
        # apportioned, so a shared leg (Tata short behind three longs) is one
        # row with all its dollars, and the rows sum to the book exactly.
        # The side is the HELD side (book_side), never the dictation's. The
        # sector is the group of the first pair in force naming the stock
        # (dictated, else IMS tag), so the table keeps the PM's headings.
        # pos_ret_pct is the POSITION's move since its own entry anchor
        # (a short gains when the price falls); ret_pct stays the price move.
        # Pairs still drive Kelly, VaR, Analysis and grading; only the
        # Positions table reads this.
        stocks = []
        for tok, t in tokens.items():
            mems = member.get(tok) or []
            sec = mems[0][0]["sector"] if mems else "OTHER"
            r = t["ret_pct"]
            stocks.append({
                **{k: t[k] for k in ("token", "name", "entity_id", "composite",
                                     "qty", "first_seen", "entry_cost",
                                     "entry_open", "ticker_now", "rolls", "gap")},
                "sector": sec, "side": t["book_side"],
                "pairs": [m[0]["label"] for m in mems],
                "ret_pct": r,
                "pos_ret_pct": (None if r is None else
                                round(r if t["book_side"] == "L" else -r, 2)),
                "days": (dt_date(rep["as_of"]) - dt_date(t["first_seen"])).days,
                "gross_pct": round(t["gross_pct"], 6),
                "gross_usd": round(t["gross_usd"], 0),
                "pnl_dtd": round(t["pnl_dtd"], 2), "pnl_mtd": round(t["pnl_mtd"], 2),
                "pnl_total": round(t["pnl_total"], 2),
                # IN PLAY only: the YTD the lots still held have made. What
                # cuts in size booked (average cost, book_io.booked_walk)
                # moves to the closed row (PM, 2026-12-14: "put the booked
                # profit in the closed row and the active in the normal list
                # with whatever is made on the current gross").
                "pnl_ytd": round(t["pnl_ytd"] - t["pnl_booked"], 2),
                "pnl_ytd_total": round(t["pnl_ytd"], 2),
                "pnl_booked": round(t["pnl_booked"], 2),
                "ytd_flags": sorted(set(t["ytd_flags"] or [])),
                "relsec": rel.get(t["entity_id"]) if t.get("entity_id") else None,
            })
        order = {s: i for i, s in enumerate(rep["sectors_order"])}
        stocks.sort(key=lambda s: (order.get(s["sector"], 99), s["sector"],
                                   s["side"] != "L", -s["gross_usd"]))
        rep["stocks"] = stocks
        # booked P&L of LIVE names joins the closed list, one line per name
        for st in stocks:
            if abs(st["pnl_booked"]) < 0.005:
                continue
            g = by.setdefault(st["token"], {"name": st["name"], "pnl_ytd": 0.0,
                                            "contracts": [], "tag": None})
            g["pnl_ytd"] += st["pnl_booked"]
            g["contracts"].append({"ticker": f"booked on cuts in size, still held ({'long' if st['side'] == 'L' else 'short'})",
                                   "pnl_ytd": st["pnl_booked"]})
            g["live"] = True
        rep["closed_names"] = sorted(
            ({**g, "pnl_ytd": round(g["pnl_ytd"], 2)} for g in by.values()),
            key=lambda g: g["pnl_ytd"], reverse=True)
        if not rep.get("is_latest", True):
            rep["kelly"] = None          # today-only tool; see the docstring
        else:
            try:
                import kelly
                rep["kelly"] = kelly.build(out, rep.get("nav") or 0.0)
            except Exception as e:                       # noqa: BLE001
                rep["kelly"] = {"error": f"{type(e).__name__}: {e}"}
        # Value at Risk, the Risk sub-tab (PM, 2026-10-25) — packages/book/
        # var.py owns the method and the selftest. Unlike Kelly it REPLAYS:
        # a past snapshot is measured on prices up to its own date, the VaR
        # that could have been computed that day. `out` only attributes it.
        try:
            import var as book_var
            rep["var"] = book_var.build(as_of=rep.get("as_of"), view=out,
                                        live=rep.get("is_latest", True))
        except Exception as e:                       # noqa: BLE001
            rep["var"] = {"error": f"{type(e).__name__}: {e}"}
    else:
        # no dictated pairs: synthesize the view from the tag grouping
        rep["view"] = [{**p, "sector": (p["pair"].rstrip("0123456789 ") or
                                        p["pair"]).upper()}
                       for p in rep["pairs"]]
        rep["sectors_order"] = []
        rep["unassigned"] = []
    return rep


def book_save_call(pair, thesis, falsifier, conviction, exp_ret_pct=None) -> dict:
    """POST /api/book_call — the dated call log behind the pair grading
    (packages/book/grading.py). Append-only. Until 2026-10-22 an expected 13w
    spread here ALSO set the pair's Kelly edge; the edge now comes from the
    case agents' leans (kelly.agent_edges), so a call no longer touches it."""
    sys.path.insert(0, str(REPO / "packages" / "book"))
    import grading
    conn = grading.connect()
    try:
        cfg = grading.load_config(conn)
        u = next((x for x in cfg["units"]
                  if x["pair"] == str(pair or "") and x["heading"] != "RETIRED"), None)
        if not u:
            return {"error": f"{pair!r} is not a dictated pair"}
        d = grading.save_call(conn, u["pair"], u["L"], u["S"], thesis, falsifier,
                              conviction, exp_ret_pct, "page")
    finally:
        conn.close()
    return d


def results_save_view(body: dict) -> dict:
    """POST /api/analyst_view — the Results tab's analyst-view form. All the
    validation is results_io.save_view's; this only opens the store."""
    import results_io as _rio
    conn = _rio._connect()
    try:
        return _rio.save_view(conn, body or {}, via="page")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# the book's equal-weighted long and short indices — /api/book_index
# ---------------------------------------------------------------------------
#
# ONE METHOD, AND IT REPLACED TWO. Until 2026-09-17 this file carried
# `book_ohlc` (a portfolio-weighted back-cast of today's roster over a chosen
# window) and a first `book_index` (membership straight off the stored
# snapshots, so it could not begin before 2026-09-04). The PM's verdict on
# having both: "Let's rebuild the whole thing again. We get rid of both graph
# methods." Do not reintroduce either — the survivorship caveat that made two
# charts seem necessary is handled inside the one that replaced them, by
# freezing membership at a spec date instead of at today.
#
# The arithmetic lives in packages/book/basket_index.py, which owns the
# docstring, the guards and the selftest. This is a transport shim: everything
# here is a window onto a series computed there.


def book_index(rng: str = "5y") -> dict:
    """Cached on the Book inputs stamp (see book_inputs_stamp); _book_index computes."""
    return _book_memo(("index", rng), lambda: _book_index(rng))


def _book_index(rng: str = "5y") -> dict:
    """Equal-weighted long/short indices, windowed for display.

    Recomputed per request from `prices` and `book_positions` — there is no
    index table, so nothing here can be stale relative to the store. See
    basket_index.build for why that is cheap enough to prefer.
    """
    sys.path.insert(0, str(REPO / "packages" / "book"))
    import basket_index
    if rng not in basket_index.RANGES:
        return {"error": f"unknown range {rng!r}; known: "
                         + ", ".join(basket_index.RANGES)}
    conn = connect()
    try:
        payload = basket_index.build(conn, rng)
    finally:
        conn.close()
    return basket_index.window(payload, rng)


def book_factors() -> dict:
    """Cached on the Book inputs stamp (see book_inputs_stamp); _book_factors computes."""
    return _book_memo(("factors",), _book_factors)


def _book_factors() -> dict:
    """The Book's Factors sub-tab (PM, 2026-12-14: "factor modelling in the
    book tab? Momentum, value etc till date"). Transport shim -
    packages/book/factors.py owns the regression, the momentum and value
    tilts, the per-snapshot history, the attribution and the selftest. ~12s
    cold (65 snapshot replays), so it is warmed with the other Book payloads.
    The value store (data/analysis/value_multiples) sits under _BOOK_ROOTS,
    so a refetch invalidates the cache."""
    sys.path.insert(0, str(REPO / "packages" / "book"))
    import factors
    try:
        return factors.build(with_history=True)
    except Exception as e:                       # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


def book_analysis() -> dict:
    """Cached on the Book inputs stamp (see book_inputs_stamp); _book_analysis computes."""
    return _book_memo(("analysis",), _book_analysis)


def _book_analysis() -> dict:
    """The Book tab's Analysis sub-tab (PM, 2026-10-10): one checklist per
    stock for the 32 dictated legs, pairs derived as long juice minus short.
    Transport shim — packages/book/analysis.py owns the roster, the automatic
    'what's priced in' read, the append-only log and the selftest."""
    sys.path.insert(0, str(REPO / "packages" / "book"))
    import analysis
    import model_view
    try:
        d = analysis.view()
        # which stocks have an Excel model beside them (PM, 2026-11-02)
        d["models"] = model_view.models()
        # ... and the model's own target and upside, on the same latest close
        # the juice is marked at (PM, 2026-11-04). The workbook's last SAVE.
        if d["models"]:
            conn = analysis.connect()
            try:
                for ent, m in d["models"].items():
                    try:
                        m["valuation"] = model_view.valuation(ent, close=analysis._close(conn, ent))
                    except Exception as e:          # one bad workbook never blanks the tab
                        m["valuation"] = {"error": f"{type(e).__name__}: {e}"}
            finally:
                conn.close()
        return d
    except Exception as e:                      # the tab says why, never blank
        return {"error": f"{type(e).__name__}: {e}"}


def book_model(entity: str | None, sheet: str | None = None, since: str | None = None) -> dict:
    """One stock's Excel model, rendered from its last save, for the Analysis
    card (PM, 2026-11-02: "the live excel on the analysis tab beside each
    company"). `since` is the mtime the page already holds: an unchanged file
    answers {unchanged: true} without re-reading, which is what lets the page
    poll. Transport shim — packages/book/model_view.py owns the rest."""
    sys.path.insert(0, str(REPO / "packages" / "book"))
    import model_view
    try:
        s = float(since) if since not in (None, "") else None
    except ValueError:
        s = None
    try:
        return model_view.render(entity or "", sheet or None, s)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def book_model_file(entity: str | None, b64: bool = False) -> dict:
    """The model file itself, for the card's Download button (2026-11-03).
    serve.py streams `bytes`; the vault copy bakes it as base64 (`b64=True`),
    because the offline page has no server to stream from."""
    sys.path.insert(0, str(REPO / "packages" / "book"))
    import model_view
    d = model_view.file_bytes(entity or "")
    if b64 and "bytes" in d:
        import base64
        d["b64"] = base64.b64encode(d.pop("bytes")).decode("ascii")
    return d


def book_model_open(entity: str | None) -> dict:
    """Open the stock's model in desktop Excel on this machine."""
    sys.path.insert(0, str(REPO / "packages" / "book"))
    import model_view
    return model_view.open_in_excel(entity or "")


def dt_date(s: str):
    import datetime as _dt
    return _dt.date.fromisoformat(s)


# ---------------------------------------------------------------- company
# One company = one folder under data/companies/<slug>/, holding dossier.json
# plus the filed sources it was built from. Nothing here is hardcoded: the
# universe IS the set of folders, so adding a company is a directory, never a
# code change. Read-only; no adapter writes to it and no pillar reads it.
COMPANIES = REPO / "data" / "companies"


def _company_sector(doc: dict) -> tuple[str | None, str]:
    """Which sector tab a dossier renders under, and how that was decided.

    Order: the dossier's own `sector` key (the skill writes it since
    2026-09-16); else the entity spec whose `nse_symbol` matches the
    dossier's NSE ticker; else the `entities` table on the same symbol (the
    IT roster lives only there). Anything else is None — UNPLACED, surfaced
    on the nav, never guessed into a sector. Only ids in SECTORS count: a
    typo in the key must show up as unplaced, not as a tab nobody can open.
    """
    known = {x["id"] for x in SECTORS}
    sec = doc.get("sector")
    if sec in known:
        return sec, "dossier"
    nse = ((doc.get("tickers") or {}).get("nse") or "").strip().upper()
    if nse:
        try:
            entities, _u, _f = load_specs()
            for e in entities.values():
                if str(e.get("nse_symbol") or "").upper() == nse \
                        and e.get("sector") in known:
                    return e["sector"], "spec"
        except Exception:
            pass
        try:
            conn = connect()
            row = conn.execute(
                "SELECT sector FROM entities WHERE upper(nse_symbol)=? "
                "AND sector IS NOT NULL", (nse,)).fetchone()
            conn.close()
            if row and row[0] in known:
                return row[0], "entities"
        except Exception:
            pass
    return None, "unresolved"


def company_list(sector: str | None = None) -> list[dict]:
    """Every company folder holding a readable dossier.json, in folder order.

    `sector` filters to one tab's roster. Each row carries the sector it
    resolved to (None = unplaced) and `sector_via` naming the source.
    """
    if not COMPANIES.is_dir():
        return []
    out = []
    for d in sorted(COMPANIES.iterdir()):
        f = d / "dossier.json"
        if not f.is_file():
            continue
        doc = _read_json(f)
        if not doc:
            continue
        sec, via = _company_sector(doc)
        if sector is not None and sec != sector:
            continue
        out.append({"slug": doc.get("slug", d.name),
                    "company": doc.get("company", d.name),
                    "nse": (doc.get("tickers") or {}).get("nse"),
                    "sector": sec, "sector_via": via,
                    "as_of": doc.get("as_of"),
                    "quarters": len(doc.get("qoq_pnl") or [])})
    return out


def company_view(slug: str | None = None, sector: str | None = None) -> dict:
    """The dossier for one company, plus the roster so the picker can render.

    `sector` scopes the roster to one sector tab (PM 2026-09-16: company
    analysis lives inside the sectors only). An unknown slug falls back to
    the first company IN THAT SECTOR rather than erroring: the tab must never
    render empty because a remembered slug was deleted or belongs elsewhere.
    Dossiers with no resolvable sector ride along as `unplaced` so the page
    can say they exist.
    """
    roster = company_list(sector)
    if not roster:
        return {"error": ("no company dossier for sector %r" % sector
                          if sector else
                          "no company dossiers under data/companies/"),
                "companies": [], "sector_tab": sector,
                "unplaced": [c for c in company_list() if c["sector"] is None]}
    slugs = [c["slug"] for c in roster]
    pick = slug if slug in slugs else slugs[0]
    doc = _read_json(COMPANIES / pick / "dossier.json") or {}
    # Documents are listed FROM DISK, not from the dossier — a filed source the
    # dossier forgot to claim still has to be visible, per the archive rule.
    src = COMPANIES / pick / "sources"
    docs = []
    if src.is_dir():
        for f in sorted(src.glob("*.pdf")):
            note = src / "summaries" / (f.name + ".md")
            docs.append({"file": f.name,
                         "size_kb": round(f.stat().st_size / 1024),
                         "note": note.name if note.is_file() else None})
    doc["documents"] = docs
    doc["companies"] = roster
    doc["selected"] = pick
    doc["sector_tab"] = sector
    doc["unplaced"] = [c for c in company_list() if c["sector"] is None]
    return doc


# ---------------------------------------------------------------------------
# The Results tab — 2026-09-22. Sector -> company -> quarter; sell-side
# estimates against the reported print, and the calendar of prints to come.
#
# Transport shim over packages/results/results_io.py, which owns the
# consensus/surprise arithmetic, the loader and the selftest — the same split
# as book_index over basket_index. Nothing here writes; nothing here reaches
# `prices` or `pillar_scores`.
# ---------------------------------------------------------------------------
sys.path.insert(0, str(REPO / "packages" / "results"))


def _results_roster() -> dict[str, dict]:
    """Every covered name, keyed by entity id, with the sector TAB it sits
    under — or None when nothing can place it.

    The roster is the UNION of three places a name can be known from,
    because no single one covers the book: the entity specs (the five scored
    sectors; a reporting unit such as Novelis takes its PARENT's sector), the
    `entities` table (IT lives only there), and the company dossiers (the
    dossier's `sector` key, joined on the NSE symbol via
    yahoo_prices.CANDIDATES). Nothing is guessed: a name none of the three
    places lands in `other`, listed rather than dropped.
    """
    from yahoo_prices import CANDIDATES as _CANDS  # adapters path is on sys.path
    known = {s["id"] for s in SECTORS}
    # A scored name's PEER GROUP names its tab. The spec `sector` key is the
    # coverage bucket and does not always match a tab id — aluminium.yaml says
    # `sector: aluminium` for six names whose tab is `non_ferrous` (and for
    # the two zinc names, whose peer group is `zinc`). Resolving through the
    # peer group first is what SECTORS itself does for scoring.
    pg2sec = {pg: s["id"] for s in SECTORS for pg in s["peer_groups"]}

    def place(peer_group, sector):
        return pg2sec.get(peer_group) or (sector if sector in known else None)

    rows: dict[str, dict] = {}
    entities, _u, _f = load_specs()
    for e in entities.values():
        if e.get("kind") not in ("company", "reporting_unit"):
            continue
        sec = place(e.get("peer_group"), e.get("sector"))
        par = e.get("parent_id")
        if e.get("kind") == "reporting_unit" and par in entities:
            p = entities[par]
            sec = place(p.get("peer_group"), p.get("sector")) or sec
        rows[e["id"]] = {"id": e["id"], "name": e.get("name") or e["id"],
                         "sector": sec,
                         "nse": e.get("nse_symbol"),
                         "unit_of": par if e.get("kind") == "reporting_unit" else None,
                         "scored": bool(e.get("peer_group"))}
    conn = connect()
    for r in conn.execute(
            "SELECT id, name, sector, nse_symbol, kind, parent_id, peer_group "
            "FROM entities WHERE kind IN ('company','reporting_unit') AND active=1"):
        if r["id"] in rows:
            if rows[r["id"]]["sector"] is None:
                rows[r["id"]]["sector"] = place(r["peer_group"], r["sector"])
            continue
        rows[r["id"]] = {"id": r["id"], "name": r["name"] or r["id"],
                         "sector": place(r["peer_group"], r["sector"]),
                         "nse": r["nse_symbol"],
                         "unit_of": r["parent_id"] if r["kind"] == "reporting_unit" else None,
                         "scored": bool(r["peer_group"])}
    conn.close()
    sym2eid = {}
    for eid, cands in _CANDS.items():
        for sym, _pat in cands or []:
            sym2eid.setdefault(sym.split(".")[0].upper(), eid)
    for c in company_list():
        eid = sym2eid.get(str(c.get("nse") or "").upper())
        if eid in rows:
            if not rows[eid]["nse"]:
                rows[eid]["nse"] = c.get("nse")
            if rows[eid]["sector"] is None and c["sector"] in known:
                rows[eid]["sector"] = c["sector"]
    return rows


# Results tab "Concall notes" sub-tab (PM, 2026-10-08: "a subtab in the results
# tab that just copies the concall frontend from the earlier dashboard"). The
# old vault dashboard's Human tab rendered `AI Insights/<TICKER>_Concall/` notes
# in a "Latest concall" drawer; this serves the same files, READ-ONLY, as text.
# The notes are DATA (the per-quarter /concall analyses), the same files
# vault_concall.py already reads for P4 — nothing here scores or writes.
#
# The roster's `nse` field resolves 36 of 45 folders on its own. IT names carry
# no NSE symbol in `entities`, and VAML's spec still says NEEDS_CONFIRMATION, so
# these nine are named by hand — matched against the folder list, not guessed.
# LTIMindtree trades as LTM.NS now; the vault folder kept the old LTIM.
CONCALL_DIRS = {
    "tcs": "TCS", "infosys": "INFY", "wipro": "WIPRO", "hcl_tech": "HCLTECH",
    "tech_mahindra": "TECHM", "ltimindtree": "LTIM", "persistent": "PERSISTENT",
    "tata_elxsi": "TATAELXSI", "vaml": "VEDANTALUM",
}


def _concall_dir(entity: str, nse: str | None):
    from vault_concall import VAULT as _ai
    for t in (CONCALL_DIRS.get(entity), nse):
        if t and (_ai / f"{t}_Concall").is_dir():
            return t, _ai / f"{t}_Concall"
    return None, None


def _n_concalls(r: dict) -> int:
    _t, folder = _concall_dir(r["id"], r.get("nse"))
    return len(list(folder.glob("Concall*.md"))) if folder else 0


def concall_notes(entity: str | None) -> dict:
    """Every vault concall note for one roster name, newest quarter first.

    Ordering is (FY, quarter) parsed from the FILENAME, never mtime — OneDrive
    rewrites mtimes, and the old dashboard's build-data.js made the same call.
    The call date comes from the note's own "**Call:**" / "Call Date:" line.
    A name with no folder returns notes=[] and says so, rather than an error:
    the picker offers every covered name and most IT names have two notes.
    """
    import re as _re
    roster = _results_roster()
    r = roster.get(entity or "")
    if not r:
        return {"entity": entity, "ticker": None, "notes": [],
                "error": None if entity is None else f"unknown entity {entity!r}"}
    ticker, folder = _concall_dir(r["id"], r.get("nse"))
    notes = []
    if folder:
        for p in folder.glob("Concall*.md"):
            m = _re.search(r"Q(\d)\s*FY\s*(\d{2})", p.name, _re.I)
            text = p.read_text(encoding="utf-8", errors="replace")
            cm = (_re.search(r"\*\*Call:\*\*\s*([^·\n]+)", text, _re.I)
                  or _re.search(r"Call Date\s*:\s*([^\n]+)", text, _re.I))
            notes.append({
                "quarter": f"Q{m.group(1)} FY{m.group(2)}" if m else None,
                "key": int(m.group(2)) * 10 + int(m.group(1)) if m else -1,
                "call_date": cm.group(1).strip().strip("*").strip() if cm else None,
                "file": f"AI Insights/{folder.name}/{p.name}",
                "body": text})
        notes.sort(key=lambda n: n["key"], reverse=True)
    return {"entity": r["id"], "name": r["name"], "ticker": ticker,
            "folder": f"AI Insights/{folder.name}/" if folder else None,
            "notes": notes}


def results_view(sector: str | None = None, entity: str | None = None) -> dict:
    """Payload for the Results tab.

    Always returns EVERY sector chip (a sector with nothing stored reads
    "0 of N names" rather than vanishing) and the full roster of the chosen
    sector (a name with no estimates yet is still offered, flagged, so the
    picker is the coverage list and not a list of what happens to be loaded).
    An unknown sector or entity falls back — first to the one holding data,
    then to the first — so a remembered selection can never render empty.
    """
    import datetime as _dt
    import results_io as _rio

    roster = _results_roster()
    conn = connect()
    conn.executescript(_rio.VIEWS_DDL)   # analyst views (2026-10-06) own their DDL
    sm = _rio.summary(conn, list(roster))

    def _row(r):
        s = sm[r["id"]]
        return {**r, "has_data": s["has_data"],
                "n_estimates": s["n_estimates"], "n_actuals": s["n_actuals"],
                "n_views": s["n_views"],
                "latest_period": s["latest_period"],
                "next_event": s["next_event"], "brokers": s["brokers"],
                "n_concalls": _n_concalls(r)}

    def _ordered(rs):
        return [_row(r) for r in sorted(rs, key=lambda x: (bool(x["unit_of"]), x["name"].lower()))]

    # Every sector carries its own company list (PM, 2026-10-08: "each sector
    # has a dropdown and its own companies within") so the page can open any
    # sector's menu without a second fetch. `companies` below stays the
    # selected sector's list — export_static enumerates from it.
    secs = []
    for s in SECTORS:
        mine = [r for r in roster.values() if r["sector"] == s["id"]]
        secs.append({"id": s["id"], "label": s["label"], "n_names": len(mine),
                     "n_with_data": sum(1 for r in mine if sm[r["id"]]["has_data"]),
                     "companies": _ordered(mine)})
    other = [r for r in roster.values() if r["sector"] is None]
    if other:
        secs.append({"id": "other", "label": "Unplaced", "n_names": len(other),
                     "n_with_data": sum(1 for r in other if sm[r["id"]]["has_data"]),
                     "companies": _ordered(other)})
    ids = [s["id"] for s in secs]
    if sector not in ids:
        sector = next((s["id"] for s in secs if s["n_with_data"]), ids[0])
    mine = [r for r in roster.values()
            if (r["sector"] == sector) or (sector == "other" and r["sector"] is None)]
    companies = next(x["companies"] for x in secs if x["id"] == sector)
    cids = [c["id"] for c in companies]
    if entity not in cids:
        entity = next((c["id"] for c in companies if c["has_data"]),
                      cids[0] if cids else None)
    periods = _rio.periods_for(conn, entity) if entity else []
    scorecard = _rio.analyst_scorecard(conn)
    # firm suggestions for the view form: every house already in the store,
    # so "Kotak" is offered before anyone types "KIE" (firm_key matches both
    # anyway; the datalist just keeps the page tidy)
    firms = sorted({r[0] for r in conn.execute(
        "SELECT DISTINCT broker FROM estimates WHERE broker NOT IN "
        "('consensus_yahoo','bloomberg') UNION SELECT DISTINCT firm FROM "
        "results_analyst_views")}, key=str.lower)
    units = sorted({r[0] for r in conn.execute(
        "SELECT DISTINCT unit FROM estimates WHERE broker NOT IN "
        "('consensus_yahoo','bloomberg') AND unit IS NOT NULL UNION SELECT "
        "DISTINCT unit FROM observations WHERE factor='actual' AND unit IS NOT NULL")}
        | {"INR cr", "INR/t", "%", "t", "USD mn", "INR/sh"}, key=str.lower)
    conn.close()
    sel = next((c for c in companies if c["id"] == entity), None)
    season = _rio.season_periods(_dt.date.today())
    period_opts = list(dict.fromkeys(season + [p["period"] for p in periods]))
    return {
        "as_of": _dt.date.today().isoformat(),
        "sectors": secs, "sector": sector,
        "companies": companies, "selected": entity, "company": sel,
        "periods": periods,
        "metrics": {m: {"label": lab, "better": bet}
                    for m, (lab, bet) in _rio.METRICS.items()},
        "totals": {"n_names": len(roster),
                   "n_with_data": sum(1 for v in sm.values() if v["has_data"])},
        "scorecard": scorecard,
        "view_form": {"firms": firms, "units": units, "periods": period_opts,
                      "stances": list(_rio.STANCES)},
        "bands": {"inline_pct": _rio.INLINE_PCT, "inline_pp": _rio.INLINE_PP,
                  "follow_pct": _rio.FOLLOW_PCT, "follow_pp": _rio.FOLLOW_PP},
        "loader": "python packages/results/results_io.py --load "
                  "data/results/staging/<file>.json",
    }


def results_board(sector: str | None = None, period: str | None = None) -> dict:
    """The Results tab's sector preview board (2026-10-10): one quarter, every
    house's estimate for every name in the sector side by side. Transport
    shim — the arithmetic is results_io.sector_board's. A separate route from
    /api/results on purpose: that payload is baked once per (sector, name)
    by export_static, and a ~50KB board inside each would be baked 13 times
    for IT alone."""
    import results_io as _rio
    roster = _results_roster()
    ids = {s["id"] for s in SECTORS}
    if sector not in ids:
        sector = SECTORS[0]["id"]
    names = sorted((r for r in roster.values() if r["sector"] == sector),
                   key=lambda r: r["name"].lower())
    conn = connect()
    try:
        b = _rio.sector_board(conn, names, period)
    finally:
        conn.close()
    b["sector"] = sector
    b["n_names"] = len(names)
    b["bands"] = {"inline_pct": _rio.INLINE_PCT, "inline_pp": _rio.INLINE_PP}
    return b


def fo_basis_view(date: str | None = None) -> dict:
    """The Overview's "Futures vs cash" sub-tab (PM, 2026-10-25): every F&O
    name in coverage, this month / next / far futures close against the cash
    close. Transport shim — the arithmetic, the thin/untraded rules and the
    selftest are fo_basis.py's. Coverage is grading's sector + NSE-symbol map
    (the same "the sector's names" the Book uses), ordered by SECTORS."""
    sys.path.insert(0, str(REPO / "packages" / "book"))
    import fo_basis
    import grading
    conn = connect()
    try:
        cfg = grading.load_config(conn)
        try:
            entities, _u, _f = load_specs()
        except Exception:
            entities = {}
        db_ent = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM entities")}
        order = {s["id"]: i for i, s in enumerate(SECTORS)}
        roster = [{"id": eid, "symbol": sym, "sector": cfg["sector_of"].get(eid, "other"),
                   "name": (entities.get(eid) or {}).get("name") or db_ent.get(eid) or eid}
                  for eid, sym in cfg["symbol_of"].items()]
        roster.sort(key=lambda r: (order.get(r["sector"], 99), r["symbol"]))
        v = fo_basis.view(conn, roster, date)
    finally:
        conn.close()
    v["sector_labels"] = {s["id"]: s["label"] for s in SECTORS}
    return v

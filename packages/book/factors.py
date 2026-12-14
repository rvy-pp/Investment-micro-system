"""Factor exposures of the PM's book - the factor check (2026-10-30).

PM, after the gross conversation ("how do these Millennium PMs run 70-80%
gross consistently? We have trouble at 40s itself"): *"do the factor check
for our portfolio"*. A pod runs high gross because its residual risk per
unit of gross is small: beta, sector and style are hedged by rule and only
the stock-specific part is left. This module measures what is left HERE.

WHAT IS MEASURED. The latest snapshot's book held constant in DOLLARS (the
var.py exposure: IMS MV% x NAV per leg, options and unmapped tickers out and
named), run through the legs' own daily returns over the last LOOKBACK
common sessions - the same series var.py's VaR is built on. That P&L series
is regressed on four factor returns, all from flow_series (never prices):

    market   Nifty 50
    it       Nifty IT      minus Nifty 50     (the sector, net of market)
    metal    Nifty Metal   minus Nifty 50
    size     Nifty Midcap 150 minus Nifty 50  (loaded 2026-10-30, evidence only)

Coefficients are USD per 1% factor move, with OLS t-stats. The split that
matters is sd(P&L) against sd(residual): the share of the book's daily
variance the factors explain is the part a pod would have hedged away.

Two readings that a single regression cannot give are computed beside it:

- SECTOR NETS on the book's OWN sectors (grading's sector map, the same
  "sector" as the Book tab's 60d column and pair grading): long, short and
  net USD per sector, and the net scaled by each leg's beta to its own
  equal-weighted F&O basket (sector_rel's basket rule, quorum half). A
  pair that is long one cement name and short another at equal dollars can
  still be net long cement if the long's beta is higher.
- MOMENTUM TILT: each leg's 12-1 month return (sessions t-252 .. t-21, the
  academic definition) weighted by its dollars, longs against shorts,
  against the median of every company series in `prices`. There is no
  external momentum index with daily history on Yahoo (NIFTY200MOMENTM30.NS
  answers one row), and a factor built from the store's ~45 names would be
  mostly the book's own legs, so the tilt is reported as a tilt, not
  regressed.

VALUE (added 2026-12-14, PM: "factor modelling in the book tab? Momentum,
value etc till date"): each leg's trailing multiple from screener (P/E for
IT and EMS, EV/EBITDA elsewhere; `multiple_sigma.py`'s fetch into its own
VALUE_STORE) as a z against the leg's OWN last two years of weekly prints.
Own history because a cross-section across sectors would be a sector bet
under another name. Like momentum it is a TILT (longs vs shorts, dollar
weighted), not a regressed factor: there is no value index with daily
history to regress on. `--fetch-value` refreshes the store.

HISTORY: `build(with_history=True)` re-measures every stored snapshot on
prices up to its own date, and attributes each session's modelled P&L since
the first snapshot to the four factors and a specific residual.

Per-leg univariate betas to each factor are also returned: the book's
univariate beta to a factor is EXACTLY the dollar-weighted sum of the legs'
betas (linearity), so the "who carries this exposure" table adds up to the
headline by construction, and the selftest checks that it does.

Read-only, no table, basket_index's reason: it recomputes in about a second
and a stored copy would be a second thing that can be stale.

    python packages/book/factors.py              # report on the latest snapshot
    python packages/book/factors.py --selftest
"""
from __future__ import annotations

import math
import pathlib
import sqlite3
import statistics
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "packages" / "core"))
sys.path.insert(0, str(REPO / "packages" / "book"))
sys.path.insert(0, str(REPO / "packages" / "adapters"))

LOOKBACK = 250        # sessions; the Nifty beta convention (sector_rel, grading)
RECENT = 60           # a second, noisier fit on the current regime
MOM_LONG, MOM_SKIP = 252, 21
BASKET_QUORUM = 0.5

FACTORS = [
    # key, label, flow_series id, net of nifty?
    ("market", "Nifty 50", "nifty", False),
    ("it", "Nifty IT - Nifty", "nifty_it", True),
    ("metal", "Nifty Metal - Nifty", "nifty_metal", True),
    ("size", "Midcap 150 - Nifty", "nifty_midcap150", True),
]


# ---------------------------------------------------------------- algebra --

def _solve(A: list[list[float]], b: list[float]) -> list[float]:
    """Gauss-Jordan with partial pivoting; A is square and small."""
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-14:
            raise ValueError("singular design matrix")
        M[c], M[p] = M[p], M[c]
        pv = M[c][c]
        M[c] = [v / pv for v in M[c]]
        for r in range(n):
            if r != c and M[r][c]:
                f = M[r][c]
                M[r] = [rv - f * cv for rv, cv in zip(M[r], M[c])]
    return [M[i][n] for i in range(n)]


def _inverse(A: list[list[float]]) -> list[list[float]]:
    n = len(A)
    cols = [_solve(A, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def ols(y: list[float], X: list[list[float]]) -> dict:
    """y on X with an intercept. Returns coef (intercept first), se, t, r2,
    sd of y and of the residual. Plain OLS standard errors."""
    n, k = len(y), len(X[0]) + 1
    Z = [[1.0] + row for row in X]
    XtX = [[sum(Z[t][i] * Z[t][j] for t in range(n)) for j in range(k)] for i in range(k)]
    Xty = [sum(Z[t][i] * y[t] for t in range(n)) for i in range(k)]
    beta = _solve(XtX, Xty)
    fit = [sum(b * z for b, z in zip(beta, row)) for row in Z]
    res = [yi - fi for yi, fi in zip(y, fit)]
    ssr = sum(r * r for r in res)
    my = sum(y) / n
    sst = sum((yi - my) ** 2 for yi in y)
    dof = max(n - k, 1)
    s2 = ssr / dof
    inv = _inverse(XtX)
    se = [math.sqrt(max(s2 * inv[i][i], 0.0)) for i in range(k)]
    return {"coef": beta, "se": se,
            "t": [b / s if s else 0.0 for b, s in zip(beta, se)],
            "r2": 1 - ssr / sst if sst else 0.0, "n": n,
            "sd_y": math.sqrt(sst / n) if n else 0.0,
            "sd_res": math.sqrt(ssr / n) if n else 0.0}


def beta1(y: list[float], x: list[float]) -> float | None:
    n = len(x)
    if n < 2:
        return None
    mx, my = sum(x) / n, sum(y) / n
    vx = sum((a - mx) ** 2 for a in x)
    if not vx:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / vx


# ------------------------------------------------------------------- data --

def factor_returns(conn, dates: list[str]) -> tuple[dict, list[str], list[str]]:
    """{factor_key: [return % per interval]} on the book's common intervals.
    An interval a factor cannot price (no close at either end) is dropped
    from EVERY factor so the design matrix stays rectangular; the dropped
    dates are returned."""
    closes = {}
    for key, _, sid, _ in FACTORS:
        closes[sid] = dict(conn.execute(
            "SELECT date, close FROM flow_series WHERE series_id=? ORDER BY date", (sid,)).fetchall())
    raw = {key: [] for key, *_ in FACTORS}
    keep, dropped = [], []
    for a, b in zip(dates, dates[1:]):
        row = {}
        ok = True
        for key, _, sid, net in FACTORS:
            c = closes[sid]
            if a not in c or b not in c or not c[a]:
                ok = False
                break
            row[key] = (c[b] / c[a] - 1) * 100
        if not ok:
            dropped.append(b)
            continue
        for key, _, sid, net in FACTORS:
            raw[key].append(row[key] - row["market"] if net else row[key])
        keep.append(b)
    return raw, keep, dropped


def momentum(bars: dict, grid: list[str], eid: str) -> float | None:
    """12-1 month return: close at session t-21 over close at t-252."""
    s = [d for d in grid if d in bars.get(eid, {})]
    if len(s) <= MOM_LONG:
        return None
    a, b = s[-MOM_LONG - 1], s[-MOM_SKIP - 1]
    return bars[eid][b][3] / bars[eid][a][3] - 1


def basket_returns(bars: dict, members: list[str], dates: list[str]) -> dict:
    """Equal-weighted return of whichever members printed both ends, quorum
    half - sector_rel._basket on the book's own interval grid."""
    need = max(1, math.ceil(len(members) * BASKET_QUORUM))
    out = {}
    for a, b in zip(dates, dates[1:]):
        xs = [bars[m][b][3] / bars[m][a][3] - 1 for m in members
              if a in bars.get(m, {}) and b in bars.get(m, {}) and bars[m][a][3]]
        if len(xs) >= need:
            out[b] = sum(xs) / len(xs)
    return out


# ------------------------------------------------------------------ value --

VALUE_WINDOW = 104    # weekly prints: the leg's own two years
VALUE_MIN = 52        # under a year of history the z is withheld
VALUE_STALE_DAYS = 14 # the latest print must be this close to the date read


def value_kind(sector: str) -> str:
    """P/E where earnings are the unit (IT, EMS), EV/EBITDA everywhere else
    (metals, steel, mining, cement, power: cyclical or levered, where a P/E
    goes negative or is mostly the interest line)."""
    return "pe" if sector in ("it", "ems") else "ev_ebitda"


def load_value_docs(eids) -> dict:
    import json
    import multiple_sigma
    out = {}
    for e in eids:
        f = multiple_sigma.VALUE_STORE / f"{e}.json"
        if f.exists():
            out[e] = json.loads(f.read_text(encoding="utf-8"))
    return out


def value_z(doc: dict | None, as_of: str, actions: dict | None = None,
            share_step=None) -> dict:
    """The leg's multiple against its OWN trailing two years, as of a date.

    Own history, never cross-section: a 15x EV/EBITDA cement name and a 3x
    Coal India are not comparable, and ranking them would be a sector bet
    called value. z = (ln today - mean ln window) / sd ln window, so negative
    is CHEAP against its own past. Withheld (z None, `why` set) when there is
    no history, under VALUE_MIN prints, the latest print is stale, or the
    window steps across a confirmed demerger (VEDL: the history before
    2026-04-30 is a different company, so only prints after it count, which
    leaves it under a year)."""
    if not doc:
        return {"z": None, "why": "no multiple history"}
    w = [(d, v) for d, v in doc["weekly"] if d <= as_of]
    cut = max((d for d in (actions or {})), default=None)
    if cut:
        w = [(d, v) for d, v in w if d > cut]
    w = w[-VALUE_WINDOW:]
    if len(w) < VALUE_MIN:
        return {"z": None, "why": f"{len(w)} weekly prints{' since the demerger' if cut else ''}, needs {VALUE_MIN}"}
    import datetime as _dt
    age = (_dt.date.fromisoformat(as_of) - _dt.date.fromisoformat(w[-1][0])).days
    if age > VALUE_STALE_DAYS:
        return {"z": None, "why": f"latest print {w[-1][0]} is {age}d old"}
    if share_step:
        step = share_step(w)
        if step:
            return {"z": None, "why": step}
    lg = [math.log(v) for _, v in w]
    mu, sd = sum(lg) / len(lg), statistics.pstdev(lg)
    if sd <= 0:
        return {"z": None, "why": "flat multiple history"}
    cur = w[-1][1]
    return {"z": (lg[-1] - mu) / sd, "multiple": cur, "kind": doc["kind"],
            "median": math.exp(statistics.median(lg)),
            "pct": sum(1 for x in lg[:-1] if x < lg[-1]) / (len(lg) - 1),
            "n": len(w), "asof_print": w[-1][0]}


def dollar_tilt(x: dict, vals: dict) -> tuple[float | None, float | None]:
    """Dollar-weighted mean of `vals` over the longs, and over the shorts."""
    def side(sign):
        xs = [(abs(x[e]), vals[e]) for e in x if vals.get(e) is not None and (x[e] > 0) == sign]
        w = sum(a for a, _ in xs)
        return sum(a * m for a, m in xs) / w if w else None
    return side(True), side(False)


# ------------------------------------------------------------------ build --

def _context(conn) -> dict:
    """Everything that does not depend on the snapshot, loaded once: the
    history replays 65+ snapshots off one load."""
    import var
    import grading
    import multiple_sigma
    from corporate_actions import CONFIRMED_ACTIONS
    tmap, _, _ = var._spec()
    cfg = grading.load_config(conn)
    snaps = [r[0] for r in conn.execute("SELECT snap_date FROM book_snapshots ORDER BY snap_date")]
    ex = {s: var.exposures(conn, s, tmap) for s in snaps}
    legs_all = sorted({e for s in snaps for e in ex[s]["legs"]})
    latest = conn.execute("SELECT MAX(date) FROM prices WHERE entity_id IN (%s)"
                          % ",".join("?" * len(legs_all)), legs_all).fetchone()[0]
    members: dict[str, list[str]] = {}
    for sec in sorted({cfg["sector_of"].get(e, "other") for e in legs_all}):
        if sec != "other":
            members[sec] = grading.fno_names(conn, cfg, sec, latest)
    universe = sorted(set(legs_all) | {m for v in members.values() for m in v})
    bars, vols = var.load_bars(conn, universe, None)
    flows = {}
    for _, _, sid, _ in FACTORS:
        flows[sid] = dict(conn.execute(
            "SELECT date, close FROM flow_series WHERE series_id=? ORDER BY date", (sid,)).fetchall())
    companies = {r[0] for r in conn.execute("SELECT id FROM entities WHERE kind='company'")}
    ims = {r[0]: r[1:] for r in conn.execute(
        "SELECT snap_date, total_pnl_ytd, total_pnl_dtd FROM book_snapshots")}

    def step(ent):
        return lambda w: multiple_sigma.share_step(ent, w)
    return {"tmap": tmap, "cfg": cfg, "snaps": snaps, "ex": ex, "legs_all": legs_all,
            "members": members, "bars": bars, "vols": vols, "flows": flows,
            "companies": companies, "actions": CONFIRMED_ACTIONS, "latest": latest,
            "value": load_value_docs(legs_all), "share_step": step, "ims": ims}


def _grid(ctx, eids, upto):
    """The legs' real sessions up to `upto` - nothing after it is visible, so a
    past snapshot is measured as it could have been on its own day.

    Computed ONCE per distinct leg set over the whole history and then cut at
    `upto` (2026-12-14, the Book tab was slow: 132 grid builds were 9s of the
    pane's 23s). The cut is exact, not an approximation: basket_index's two
    filters (phantom session, listed-member quorum) each judge a date from
    that date's prints alone, so no later date can add or remove an earlier
    session."""
    import var
    key = frozenset(eids)
    memo = ctx.setdefault("_grid", {})
    if key not in memo:
        memo[key] = var.session_grid({e: ctx["bars"][e] for e in eids},
                                     {e: ctx["vols"][e] for e in eids})
    g = memo[key]
    import bisect
    return g[:bisect.bisect_right(g, upto)]


def _date(s):
    import datetime as _dt
    return _dt.date.fromisoformat(s)


def _td(n):
    import datetime as _dt
    return _dt.timedelta(days=n)


def _fr(ctx, dates):
    """factor_returns off the preloaded closes (same arithmetic, no query)."""
    raw = {key: [] for key, *_ in FACTORS}
    keep, dropped = [], []
    for a, b in zip(dates, dates[1:]):
        row = {}
        ok = True
        for key, _, sid, net in FACTORS:
            c = ctx["flows"][sid]
            if a not in c or b not in c or not c[a]:
                ok = False
                break
            row[key] = (c[b] / c[a] - 1) * 100
        if not ok:
            dropped.append(b)
            continue
        for key, _, sid, net in FACTORS:
            raw[key].append(row[key] - row["market"] if net else row[key])
        keep.append(b)
    return raw, keep, dropped


def measure(ctx, snap: str, upto: str, full: bool = True) -> dict:
    if not full:
        # history() and attribution() both need every snapshot's headline read
        memo = ctx.setdefault("_measure", {})
        if (snap, upto) not in memo:
            memo[(snap, upto)] = _measure(ctx, snap, upto, False)
        return memo[(snap, upto)]
    return _measure(ctx, snap, upto, True)


def _measure(ctx, snap: str, upto: str, full: bool = True) -> dict:
    """The factor read of one snapshot's book on prices up to `upto`.
    full=False skips the per-leg and per-sector tables (the history needs
    only the headline numbers)."""
    import var
    bars, cfg = ctx["bars"], ctx["cfg"]
    ex = ctx["ex"][snap]
    eids = sorted(ex["legs"])
    nav = ex["nav"]
    x = {e: ex["legs"][e]["usd"] for e in eids}
    tok = {e: ex["legs"][e]["tokens"][0] for e in eids}
    sector_of = {e: cfg["sector_of"].get(e, "other") for e in eids}
    grid = _grid(ctx, eids, upto)
    dates, R, zeroed = var.common_returns({e: bars[e] for e in eids}, grid, eids,
                                          LOOKBACK, ctx["actions"])
    if len(R) < RECENT:
        return {"error": f"only {len(R)} common sessions", "snapshot": snap}
    pnl = [sum(x[e] * r[i] for i, e in enumerate(eids)) for r in R]
    leg_r = {e: [r[i] * 100 for r in R] for i, e in enumerate(eids)}   # in %
    anchor = [d for d in grid if d < dates[0] and all(d in bars[e] for e in eids)][-1]
    fdates = [anchor] + dates
    fr, keep, dropped = _fr(ctx, fdates)
    kept = set(keep)
    idx = [i for i, d in enumerate(dates) if d in kept]
    y = [pnl[i] for i in idx]
    X = [[fr[k][j] for k, *_ in FACTORS] for j in range(len(keep))]
    leg_y = {e: [leg_r[e][i] for i in idx] for e in eids}

    def fit(n):
        res = ols(y[-n:], X[-n:])
        return {"n": res["n"], "start": keep[-n], "end": keep[-1],
                "r2": round(res["r2"], 3),
                "sd_pnl": round(res["sd_y"], 0), "sd_resid": round(res["sd_res"], 0),
                "vol_pnl_pct": round(res["sd_y"] * math.sqrt(250) / nav * 100, 2),
                "vol_resid_pct": round(res["sd_res"] * math.sqrt(250) / nav * 100, 2),
                "factors": [{"key": k, "label": lab,
                             "usd_per_pct": round(res["coef"][i + 1], 0),
                             "se": round(res["se"][i + 1], 0),
                             "t": round(res["t"][i + 1], 2),
                             "hedge_notional_usd": round(-res["coef"][i + 1] * 100, 0)}
                            for i, (k, lab, *_) in enumerate(FACTORS)]}
    joint = fit(len(y))
    recent = fit(RECENT)

    # momentum, 12-1, on the grid up to `upto`
    mom = {e: momentum(bars, grid, e) for e in eids}
    mL, mS = dollar_tilt(x, mom)
    # value, own two years, as of `upto`
    val = {e: value_z(ctx["value"].get(e), upto, ctx["actions"].get(e),
                      ctx["share_step"](e)) for e in eids}
    vL, vS = dollar_tilt(x, {e: v["z"] for e, v in val.items()})
    gross = sum(abs(v) for v in x.values())
    net = sum(x.values())
    out = {"snapshot": snap, "nav": nav, "as_of": dates[-1],
           "gross_usd": round(gross, 0), "net_usd": round(net, 0),
           "gross_pct": round(gross / nav * 100, 2), "net_pct": round(net / nav * 100, 2),
           "ims_beta_net_usd": round(sum(ex["legs"][e]["beta_usd"] for e in eids), 0),
           "n_legs": len(eids), "joint": joint, "recent": recent}
    r2 = lambda v: round(v, 2) if v is not None else None   # noqa: E731
    out["momentum_tilt"] = {"long_12_1_pct": r2(mL * 100) if mL is not None else None,
                            "short_12_1_pct": r2(mS * 100) if mS is not None else None}
    out["value_tilt"] = {"long_z": r2(vL), "short_z": r2(vS),
                         "covered_usd": round(sum(abs(x[e]) for e in eids if val[e]["z"] is not None), 0)}
    if not full:
        return out

    uni = []
    for k, lab, *_ in FACTORS:
        f = fr[k]
        b_book = beta1(y, f)
        legs = []
        for e in eids:
            b = beta1(leg_y[e], f)
            legs.append({"entity_id": e, "token": tok[e],
                         "beta": round(b, 3) if b is not None else None,
                         "usd_per_pct": round(x[e] * b / 100, 0) if b is not None else None})
        legs.sort(key=lambda r: -abs(r["usd_per_pct"] or 0))
        uni.append({"key": k, "label": lab,
                    "usd_per_pct": round(b_book, 0) if b_book is not None else None,
                    "sd_factor_pct": round(statistics.pstdev(f), 3),
                    "legs": legs})

    members = ctx["members"]
    sectors = []
    for sec in sorted(set(sector_of.values())):
        legs_in = [e for e in eids if sector_of[e] == sec]
        rows, net_b, withheld = [], 0.0, []
        for e in legs_in:
            own_b = None
            if sec in members:
                bk_ex = basket_returns(bars, [m for m in members[sec] if m != e], fdates)
                pairs = [(bk_ex[d], leg_r[e][i]) for i, d in enumerate(dates) if d in bk_ex]
                if len(pairs) >= 60:
                    own_b = beta1([p[1] for p in pairs], [p[0] * 100 for p in pairs])
            if own_b is None:
                withheld.append(tok[e])
            net_b += x[e] * (own_b if own_b is not None else 1.0)
            rows.append({"token": tok[e], "usd": round(x[e], 0),
                         "basket_beta": round(own_b, 2) if own_b is not None else None})
        L = sum(x[e] for e in legs_in if x[e] > 0)
        S = sum(x[e] for e in legs_in if x[e] < 0)
        sectors.append({"sector": sec, "n_basket": len(members.get(sec, [])),
                        "long_usd": round(L, 0), "short_usd": round(S, 0),
                        "net_usd": round(L + S, 0), "gross_usd": round(L - S, 0),
                        "net_beta_usd": round(net_b, 0),
                        "beta_withheld": withheld, "legs": rows})

    uni_mom = [m for m in (momentum(bars, grid, e) for e in bars if e in ctx["companies"])
               if m is not None]
    tilt = {"long_12_1_pct": out["momentum_tilt"]["long_12_1_pct"],
            "short_12_1_pct": out["momentum_tilt"]["short_12_1_pct"],
            "universe_median_pct": round(statistics.median(uni_mom) * 100, 1) if uni_mom else None,
            "universe_n": len(uni_mom),
            "withheld": [tok[e] for e in eids if mom[e] is None],
            "legs": sorted([{"token": tok[e], "entity_id": e, "usd": round(x[e], 0),
                             "mom_12_1_pct": round(mom[e] * 100, 1)}
                            for e in eids if mom[e] is not None],
                           key=lambda r: -r["mom_12_1_pct"])}
    vlegs = []
    for e in eids:
        v = val[e]
        vlegs.append({"token": tok[e], "entity_id": e, "usd": round(x[e], 0),
                      "z": round(v["z"], 2) if v.get("z") is not None else None,
                      "multiple": v.get("multiple"), "median": round(v["median"], 1) if v.get("median") else None,
                      "pct": round(v["pct"] * 100) if v.get("pct") is not None else None,
                      "kind": v.get("kind") or (ctx["value"].get(e) or {}).get("kind"),
                      "why": v.get("why")})
    vlegs.sort(key=lambda r: (r["z"] is None, r["z"] if r["z"] is not None else 0))
    out.update({"excluded": {"options": ex["options"], "unmapped": ex["unmapped"]},
                "sessions": len(dates), "factor_sessions": len(keep), "dropped_dates": dropped,
                "zeroed": zeroed, "univariate": uni, "sectors": sectors, "momentum": tilt,
                "value": {**out["value_tilt"], "window_weeks": VALUE_WINDOW, "min_weeks": VALUE_MIN,
                          "withheld": [r["token"] for r in vlegs if r["z"] is None],
                          "legs": vlegs},
                "not_measured": []})
    return out


def attribution(ctx) -> dict:
    """Daily P&L since the first snapshot, split by factor.

    Each session is held at the latest snapshot BEFORE it (a snapshot is that
    day's closing book), in dollars, through each leg's close-to-close return;
    a leg with no print either side contributes zero that day and is counted.
    Each factor's slice is that snapshot's JOINT 250-session loading ($ per 1%)
    times the factor's move that day; `specific` is the rest. The intercept is
    left in `specific`. This is the MODELLED book (held constant between
    pastes, no intraday trading, no carry); the IMS's own YTD change across
    snapshots rides beside it as the check."""
    snaps = ctx["snaps"]
    if not snaps:
        return {"rows": []}
    loads = {}
    for s in snaps:
        m = measure(ctx, s, s, full=False)
        loads[s] = None if "error" in m else {f["key"]: f["usd_per_pct"] for f in m["joint"]["factors"]}
    grid = _grid(ctx, ctx["legs_all"], ctx["latest"])
    days = [d for d in grid if d > snaps[0]]
    bars = ctx["bars"]
    cum = {k: 0.0 for k, *_ in FACTORS}
    cum.update({"specific": 0.0, "total": 0.0})
    rows, missing = [], 0
    prev_of = {d: p for p, d in zip(grid, grid[1:])}
    for d in days:
        a = prev_of[d]
        held = [s for s in snaps if s < d][-1]
        ex = ctx["ex"][held]["legs"]
        pnl = 0.0
        for e, v in ex.items():
            b = bars.get(e, {})
            if a in b and d in b and b[a][3] and d not in (ctx["actions"].get(e) or {}):
                pnl += v["usd"] * (b[d][3] / b[a][3] - 1)
            else:
                missing += 1
        fac = {}
        L = loads.get(held)
        for k, _, sid, net in FACTORS:
            c = ctx["flows"][sid]
            cm = ctx["flows"]["nifty"]
            if L is None or a not in c or d not in c or a not in cm or d not in cm:
                fac[k] = 0.0
                continue
            r = (c[d] / c[a] - 1) * 100
            if net:
                r -= (cm[d] / cm[a] - 1) * 100
            fac[k] = L[k] * r
        spec = pnl - sum(fac.values())
        for k in fac:
            cum[k] += fac[k]
        cum["specific"] += spec
        cum["total"] += pnl
        ims = ctx["ims"].get(d)
        rows.append({"date": d, "held": held, "pnl": round(pnl, 0),
                     **{k: round(v, 0) for k, v in fac.items()}, "specific_day": round(spec, 0),
                     "cum": {k: round(v, 0) for k, v in cum.items()}})
    # The IMS check: the reported YTD total's change, laid on the modelled line
    # from the first snapshot that CARRIES a YTD total (the early September
    # pastes have none), so both start at the same point. It includes what the
    # model leaves out: intraday trading, closed positions, carry and costs.
    cum_on = {r["date"]: r["cum"]["total"] for r in rows}
    withy = [s for s in snaps if ctx["ims"][s][0] is not None]
    ims_pts, base = [], None
    if withy:
        base = withy[0]
        y0, m0 = ctx["ims"][base][0], cum_on.get(base, 0.0)
        ims_pts = [{"date": s, "cum": round(m0 + ctx["ims"][s][0] - y0, 0)}
                   for s in withy if _date(s).year == _date(base).year]
    return {"start": snaps[0], "rows": rows, "ims": ims_pts, "ims_base": base, "missing_leg_days": missing,
            "keys": [k for k, *_ in FACTORS] + ["specific"]}


def history(ctx) -> list[dict]:
    """The headline read at every stored snapshot, each on prices up to its
    own date: what the factor check WOULD have said that day."""
    out = []
    for s in ctx["snaps"]:
        m = measure(ctx, s, s, full=False)
        if "error" in m:
            out.append({"snapshot": s, "error": m["error"]})
            continue
        out.append({"snapshot": s, "gross_pct": m["gross_pct"], "net_pct": m["net_pct"],
                    "r2": m["joint"]["r2"], "vol_pnl_pct": m["joint"]["vol_pnl_pct"],
                    "vol_resid_pct": m["joint"]["vol_resid_pct"],
                    "loadings": {f["key"]: {"usd_per_pct": f["usd_per_pct"], "t": f["t"]}
                                 for f in m["joint"]["factors"]},
                    "momentum": m["momentum_tilt"], "value": m["value_tilt"]})
    return out


def build(conn: sqlite3.Connection | None = None, as_of: str | None = None,
          with_history: bool = False) -> dict:
    """Today's factor read; with_history adds the per-snapshot history and the
    daily attribution since the first snapshot (the Book tab's Factors pane).

    Corrected 2026-12-14: an `as_of` replay used to load every price to TODAY
    (load_bars(..., None)) and so measured a past snapshot on future returns.
    It now truncates the session grid at the date read."""
    own = conn is None
    if own:
        import book_io
        conn = book_io.connect()
    try:
        ctx = _context(conn)
        snaps = [s for s in ctx["snaps"] if s <= (as_of or "9999-12-31")]
        if not snaps:
            return {"error": "no snapshot"}
        upto = as_of or ctx["latest"]
        p = measure(ctx, snaps[-1], upto)
        p["factors"] = [{"key": k, "label": lab, "series": sid} for k, lab, sid, _ in FACTORS]
        if with_history and "error" not in p:
            p["history"] = history(ctx)
            p["attribution"] = attribution(ctx)
        return p
    finally:
        if own:
            conn.close()


# ----------------------------------------------------------------- report --

def report(p: dict) -> None:
    if "error" in p:
        print("factors:", p["error"])
        return
    nav = p["nav"]

    def pc(v):
        return f"{v / nav * 100:+.2f}%"
    print(f"FACTOR CHECK  snapshot {p['snapshot']}  prices to {p['as_of']}  NAV ${nav:,.0f}")
    print(f"  gross ${p['gross_usd']:,.0f} ({p['gross_pct']}% NAV)   net ${p['net_usd']:,.0f} "
          f"({p['net_pct']}% NAV)   IMS beta-net ${p['ims_beta_net_usd']:,.0f}   legs {p['n_legs']}")
    if p["excluded"]["options"] or p["excluded"]["unmapped"]:
        print("  excluded:", ", ".join(o["root"] for o in p["excluded"]["options"] + p["excluded"]["unmapped"]))
    for key, title in (("joint", "JOINT REGRESSION"), ("recent", "RECENT")):
        j = p[key]
        print(f"\n{title}  {j['n']} sessions {j['start']} .. {j['end']}   R2 {j['r2']}")
        print(f"  book daily sd ${j['sd_pnl']:,.0f} -> residual ${j['sd_resid']:,.0f}   "
              f"annualised {j['vol_pnl_pct']}% -> {j['vol_resid_pct']}% of NAV")
        for f in j["factors"]:
            print(f"  {f['label']:22s} ${f['usd_per_pct']:>8,.0f} per 1%   t {f['t']:+5.2f}   "
                  f"hedge ${f['hedge_notional_usd']:>+10,.0f} ({pc(f['hedge_notional_usd'])} NAV)")
    print("\nUNIVARIATE - who carries it (USD per 1% of the factor; legs sum to the book)")
    for u in p["univariate"]:
        top = ", ".join(f"{l['token']} {l['usd_per_pct']:+,.0f}" for l in u["legs"][:5]
                        if l["usd_per_pct"] is not None)
        print(f"  {u['label']:22s} book ${u['usd_per_pct']:>+8,.0f}  (factor sd {u['sd_factor_pct']}%/day)   {top}")
    print("\nSECTOR NETS  (net_beta = dollars x each leg's beta to its own F&O basket)")
    for s in p["sectors"]:
        w = f"   beta=1 for {', '.join(s['beta_withheld'])}" if s["beta_withheld"] else ""
        print(f"  {s['sector']:12s} long ${s['long_usd']:>9,.0f}  short ${s['short_usd']:>10,.0f}  "
              f"net ${s['net_usd']:>+9,.0f} ({pc(s['net_usd'])})  net_beta ${s['net_beta_usd']:>+9,.0f}"
              f"  basket n={s['n_basket']}{w}")
    m = p["momentum"]
    print(f"\nMOMENTUM TILT  12-1 month return, dollar-weighted: longs {m['long_12_1_pct']:+.1f}%  "
          f"shorts {m['short_12_1_pct']:+.1f}%  universe median {m['universe_median_pct']:+.1f}% (n={m['universe_n']})")
    if m["withheld"]:
        print("  withheld (under 253 sessions):", ", ".join(m["withheld"]))
    print("  top:", ", ".join(f"{l['token']} {l['mom_12_1_pct']:+.0f}" for l in m["legs"][:4]),
          "  bottom:", ", ".join(f"{l['token']} {l['mom_12_1_pct']:+.0f}" for l in m["legs"][-4:]))
    v = p.get("value") or {}
    f2 = lambda z: f"{z:+.2f}" if z is not None else "n/a"   # noqa: E731
    print(f"\nVALUE TILT  multiple vs own {v.get('window_weeks')}w, z (negative = cheap): "
          f"longs {f2(v.get('long_z'))}  shorts {f2(v.get('short_z'))}")
    if v.get("withheld"):
        print("  withheld:", ", ".join(v["withheld"]))
    if p.get("not_measured"):
        print("\nNOT MEASURED:", "; ".join(p["not_measured"]))
    if p.get("history"):
        print("\nHISTORY  snapshot  R2  mkt$/1%  size$/1%  mom L-S  value L-S")
        for h in p["history"]:
            if "error" in h:
                print(f"  {h['snapshot']}  {h['error']}")
                continue
            m, vv = h["momentum"], h["value"]
            ms = (m["long_12_1_pct"] - m["short_12_1_pct"]) if None not in m.values() else None
            vs = (vv["long_z"] - vv["short_z"]) if vv["long_z"] is not None and vv["short_z"] is not None else None
            print(f"  {h['snapshot']}  {h['r2']:.2f}  {h['loadings']['market']['usd_per_pct']:>+6,.0f}  "
                  f"{h['loadings']['size']['usd_per_pct']:>+6,.0f}  {ms if ms is None else round(ms,1)!s:>6}  "
                  f"{vs if vs is None else round(vs,2)!s:>6}")
        at = p["attribution"]
        last = at["rows"][-1]["cum"] if at["rows"] else {}
        print(f"\nATTRIBUTION since {at['start']} (modelled, $):", ", ".join(f"{k} {v:+,.0f}" for k, v in last.items()))
        if at["ims"]:
            print(f"  IMS YTD change over the same span: {at['ims'][-1]['cum']:+,.0f} to {at['ims'][-1]['date']}")
    if p["dropped_dates"]:
        print(f"  {len(p['dropped_dates'])} intervals dropped (factor close missing):",
              ", ".join(p["dropped_dates"][:5]))


# --------------------------------------------------------------- selftest --

def _selftest() -> None:
    import random
    rnd = random.Random(11)
    fails = 0

    def check(cond, msg):
        nonlocal fails
        print(("  ok   " if cond else "  FAIL ") + msg)
        fails += 0 if cond else 1

    # 1. OLS recovers known loadings on a synthetic book
    n = 400
    f1 = [rnd.gauss(0, 1.0) for _ in range(n)]
    f2 = [rnd.gauss(0, 0.8) for _ in range(n)]
    y = [3.0 + 500 * a - 200 * b + rnd.gauss(0, 50) for a, b in zip(f1, f2)]
    r = ols(y, [[a, b] for a, b in zip(f1, f2)])
    check(abs(r["coef"][1] - 500) < 15 and abs(r["coef"][2] + 200) < 15,
          f"ols recovers 500 / -200 ({r['coef'][1]:.1f} / {r['coef'][2]:.1f})")
    check(r["r2"] > 0.95 and r["sd_res"] < r["sd_y"], "ols r2 and residual sd")
    check(abs(r["t"][1]) > 20, "ols t-stat on a real loading")
    # 2. a zero-loading factor reads ~0 with |t| small
    f3 = [rnd.gauss(0, 1.0) for _ in range(n)]
    r3 = ols(y, [[a, b, c] for a, b, c in zip(f1, f2, f3)])
    check(abs(r3["t"][3]) < 2.5, f"zero loading reads ~0 (t {r3['t'][3]:+.2f})")
    # 3. singular design refuses
    try:
        ols(y, [[a, a] for a in f1])
        check(False, "singular design refused")
    except ValueError:
        check(True, "singular design refused")
    # 4. linearity: dollar-weighted leg betas sum to the book beta exactly
    legs = {e: [rnd.gauss(0, 1) + k * 0.3 * a for a in f1] for k, e in enumerate("abc")}
    xs = {"a": 1000.0, "b": -700.0, "c": 300.0}
    book = [sum(xs[e] * legs[e][t] / 100 for e in xs) for t in range(n)]
    b_book = beta1(book, f1)
    b_sum = sum(xs[e] * beta1(legs[e], f1) / 100 for e in xs)
    check(abs(b_book - b_sum) < 1e-9, "leg betas x dollars sum to the book beta")
    # 5. beta1 on a constant factor withholds
    check(beta1(book, [1.0] * n) is None, "beta on a flat factor withholds")
    # 6. momentum: 12-1 skips the last 21 sessions
    grid = [f"d{i:04d}" for i in range(300)]
    bars = {"z": {d: (0, 0, 0, 100.0 * (1.01 ** i)) for i, d in enumerate(grid)}}
    m = momentum(bars, grid, "z")
    exp = (1.01 ** (299 - 21)) / (1.01 ** (299 - 252)) - 1
    check(abs(m - exp) < 1e-9, "momentum is close[t-21]/close[t-252]-1")
    check(momentum(bars, grid[:200], "z") is None, "momentum withheld under 253 sessions")
    # 7. basket quorum: a day under half the members is absent
    d = ["a", "b", "c"]
    bars = {"p": {"a": (0, 0, 0, 10.0), "b": (0, 0, 0, 11.0), "c": (0, 0, 0, 11.0)},
            "q": {"a": (0, 0, 0, 10.0), "b": (0, 0, 0, 9.0)},
            "r": {"a": (0, 0, 0, 10.0)}}
    bk = basket_returns(bars, ["p", "q", "r"], d)
    check(abs(bk["b"] - 0.0) < 1e-12 and "c" not in bk, "basket: 2 of 3 counts, 1 of 3 does not")
    # 8. factor_returns drops an interval every factor cannot price, together
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE flow_series (series_id TEXT, date TEXT, close REAL)")
    days = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]
    for key, _, sid, _ in FACTORS:
        for i, dd in enumerate(days):
            if sid == "nifty_midcap150" and dd == "2026-01-03":
                continue
            conn.execute("INSERT INTO flow_series VALUES (?,?,?)",
                         (sid, dd, 100.0 + i * (2 if sid == "nifty" else 1)))
    fr, keep, dropped = factor_returns(conn, days)
    check(keep == ["2026-01-02"] and dropped == ["2026-01-03", "2026-01-04"],
          "a missing factor close drops the interval for every factor")
    check(abs(fr["it"][0] - (1.0 - 2.0)) < 1e-9, "sector factor is net of nifty")
    check(len({len(v) for v in fr.values()}) == 1, "design matrix stays rectangular")
    # 9. value: own-history z, acceptance beside every rejection
    import datetime as _dt
    d0 = _dt.date(2025, 1, 3)
    wk = [((d0 + _dt.timedelta(weeks=i)).isoformat(), 20.0 + (i % 5)) for i in range(110)]
    wk[-1] = (wk[-1][0], 15.0)                        # today well under its range
    asof = wk[-1][0]
    v = value_z({"weekly": wk, "kind": "pe"}, asof)
    check(v["z"] is not None and v["z"] < -2 and v["pct"] == 0.0, f"a multiple under its own range reads cheap (z {v['z']:+.2f})")
    check(v["n"] == VALUE_WINDOW, "value window is the last 104 prints")
    check(value_z({"weekly": wk[:40], "kind": "pe"}, wk[39][0])["z"] is None, "value withheld under 52 prints")
    late = (_dt.date.fromisoformat(asof) + _dt.timedelta(days=30)).isoformat()
    check(value_z({"weekly": wk, "kind": "pe"}, late)["z"] is None, "value withheld on a stale print")
    check(value_z({"weekly": wk, "kind": "pe"}, asof, {wk[70][0]: "demerger"})["z"] is None,
          "value counts only prints after a confirmed demerger")
    early = value_z({"weekly": wk, "kind": "pe"}, wk[80][0])
    check(early["z"] is not None and early["asof_print"] == wk[80][0], "value as of a past date ignores later prints")
    check(value_z(None, asof)["z"] is None, "value withheld with no history")
    L, S = dollar_tilt({"a": 300.0, "b": 100.0, "c": -200.0, "d": -50.0},
                       {"a": -1.0, "b": 1.0, "c": 2.0, "d": None})
    check(abs(L - (-0.5)) < 1e-12 and abs(S - 2.0) < 1e-12, "dollar tilt weights by |usd|, skips a withheld leg")
    print(f"\n{'ALL OK' if not fails else f'{fails} FAILED'}")
    if fails:
        sys.exit(1)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--as-of")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--history", action="store_true", help="add the per-snapshot history and attribution")
    ap.add_argument("--fetch-value", action="store_true",
                    help="refetch every book leg's multiple history into the value store")
    a = ap.parse_args()
    if a.selftest:
        _selftest()
    elif a.fetch_value:
        import time
        import book_io
        import multiple_sigma
        conn = book_io.connect()
        ctx = _context(conn)
        for e in ctx["legs_all"]:
            if e not in multiple_sigma.SYMBOLS:
                print(f"  skip {e}: no screener symbol")
                continue
            kind = value_kind(ctx["cfg"]["sector_of"].get(e, "other"))
            try:
                d = multiple_sigma.fetch(e, kind, store=multiple_sigma.VALUE_STORE)
                print(f"  {e} {kind} {len(d['weekly'])} weekly prints")
            except Exception as x:                    # noqa: BLE001
                print(f"  FAIL {e}: {x}")
            time.sleep(8)                              # screener answers 429 at ~1/s
    else:
        p = build(as_of=a.as_of, with_history=a.history)
        if a.json:
            import json
            print(json.dumps(p, indent=1, default=str))
        else:
            report(p)

"""/trade - turn "TCS +1% of NAV" into AlphaLab score changes.

AlphaLab's portfolio page builds positions from saved scores (its guide,
reference/shared/construction.md, v1.27.0). Nothing returns built positions,
so this file REBUILDS them with the same rules and solves the inverse:
which factor values and which sector score make the page show the trade.

The PM's rules for a trade (2026-12-04):
  * units are ABSOLUTE % of NAV: "TCS +1" adds 1% of NAV to TCS;
  * every other position keeps its % of NAV, so the sector's gross grows
    by the trade and the PM sets that gross by hand on the page;
  * the stock levers are FLOW_PM_SENTIMENT and EXP_CONSENSUS_GAP only;
  * the sector net moves automatically through the sector factors;
  * a sector's net is only 0 / +-10 / +-20 % of its capital, so a trade
    that holds everything else exactly can only land on the sizes those
    steps allow. The PM chose ROUND TO THE NEAREST STEP (TCS +1 at a net-0
    sector rounds to +1.59, and anything under ~+0.8 rounds to nothing).

Why only RATIOS are solved: inside one side every weight is
(side total) x base / (sum of bases), so only the ratios of the bases fix
the sizes. TCS already sits at 5 on both levers on 2026-12-04; the same
sizes are reached by LOWERING its siblings. The solver therefore picks the
common scale that moves the side's final scores the least.

The script never calls AlphaLab (the MCP is agent-only). The agent saves the
raw get_scores responses into a folder and this file reads them, then prints
the plan and the exact cells to save. Selftest: --selftest.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
CAPITAL_FILE = os.path.join(REPO, "data", "alphalab", "trade", "capital.json")
# {sector: the snapshot its page was last verified against}; --book skips a sector with no trades since
SYNCED_FILE = os.path.join(REPO, "data", "alphalab", "trade", "synced.json")
GUIDE_STORE = os.path.join(REPO, "data", "alphalab", "guide_accepted.json")

GUIDE_VERSION = "1.41.0"          # the rules below were written/checked against this; later versions: --check-guide
# 1.27.0 -> 1.34.0 (checked 2026-12-10): lines, funding gap, base weights, net bands, gate and
# the 10% cap are unchanged; the additions (Max borrow, Max per stock, SCHEDULE shares, Rank /
# Top-bottom weights) are run settings whose defaults change nothing on the page
# 1.34.0 -> 1.35.0 (diffed 2026-12-16, PM accepted): construction.md unchanged; the only addition is
# admin "factor choice" rules on WEIGHT saves, which this script never makes
# 1.35.0 -> 1.41.0 (2026-12-17, the nightly sync stopped on it on 16-Dec and the PM said "Update
# trade.py"). Two rules changed and both are re-coded here:
#   * FUND_GAP was 0.8, is 0.7 (longs above the funding short's score + 0.7; shorts below the
#     funding long's - 0.7). Nothing but the guide diff showed it: the guide's own funding and
#     flat examples build the same under either gap, so the selftest carries one that does not.
#   * the portfolio net cap was "scale the same-leaning sectors' NETS by k" (gross unchanged) and
#     is "heavy side down": only the heavy side of those sectors is cut, the cut stays in cash.
#     See portfolio_cap. Country neutral (off by default), the per-sector borrow cap and the
#     bounds on run-set score lines are settings this script does not model; defaults unchanged.
LONG_LINE, SHORT_LINE, FUND_GAP = 3.3, 2.8, 0.7
NETS = (-20, -10, 0, 10, 20)
NET_CAP = 0.10                    # portfolio |net| / gross
MIN_TRADE = 0.05
CONSENSUS = "EXP_CONSENSUS_GAP"


def lever_codes(weights):
    """The PM's levers in THIS sector: the consensus gap and its sentiment
    factor. The sentiment code differs by sector (FLOW_PM_SENTIMENT,
    FLOW_CEM_SENTIMENT on cement) and Non-ferrous carries none, so it is
    found by shape, weighted above 0 only (2026-12-04)."""
    return [f for f, w in weights.items() if w and w > 0 and
            (f == CONSENSUS or (f.startswith("FLOW_") and f.endswith("SENTIMENT")))]
# Moved only when the two levers cannot take a leg where the book has it,
# and only for that leg (PM, 2026-12-04: "why cant you short tata? Change
# other factors"). Tata on 4-Dec had sentiment 1 and gap 4, so the levers
# bottomed at 3.14 against the 2.8 short line; events (weight 20, Tata at 5)
# is the third typed factor every layout carries.
EXTRA_LEVERS = ("CAT_EVENT_DRIVEN",)
# sectors whose side RATIOS (not only a leg's side) may move EXTRA_LEVERS too: PM
# 2026-12-10, after NON_FERROUS (consensus gap its only lever) refused every book fit
RATIO_EVENTS = {"NON_FERROUS"}


def extra_codes(weights):
    return [f for f in EXTRA_LEVERS if weights.get(f)]


VAL = "SECTOR_VALUATION"
VMIN, VMAX = 1.0, 5.0
EPS_LINE = 1e-4                   # stay this far inside a pool line
BAND_PAD = 0.01                   # land the sector score this far inside a band


# ---------------------------------------------------------------- the rules
def net_from(sector_score, valuation):
    """3a step 7, with the valuation gate."""
    if sector_score is None or valuation is None:
        return 0
    s = sector_score
    if s <= 1.5:
        n = -20
    elif s <= 2.5:
        n = -10
    elif s < 3.5:
        n = 0
    elif s < 4.5:
        n = 10
    else:
        n = 20
    if not (2.5 < valuation < 3.5):
        if n > 0 and not valuation > 2.5:
            return 0
        if n < 0 and not valuation < 3.5:
            return 0
    return n


def band_target(n, current):
    """The sector score nearest `current` that gives net n (before the gate)."""
    # every edge gets a pad, inclusive or not: the page rounds to 4 decimals
    p = BAND_PAD
    lo, hi = {-20: (-9, 1.5 - p), -10: (1.5 + p, 2.5 - p), 0: (2.5 + p, 3.5 - p),
              10: (3.5 + p, 4.5 - p), 20: (4.5 + p, 9)}[n]
    return min(max(current, lo), hi)


def base_long(s):
    return math.log(s - LONG_LINE + 1)


def base_short(s):
    return math.log(SHORT_LINE - s + 1)


def build_sector(stocks, net):
    """3a. stocks: [{t, s, bl, bs}]. Returns {weights: {t: signed % of sector
    capital}, case: two_sided|funding|flat, why: {t: text}}."""
    sc = [x for x in stocks if x.get("s") is not None]
    longs = [x for x in sc if x["s"] > LONG_LINE and not x.get("bl")]
    shorts = [x for x in sc if x["s"] < SHORT_LINE and not x.get("bs")]
    neutral = [x for x in sc if SHORT_LINE <= x["s"] <= LONG_LINE]
    w = {x["t"]: 0.0 for x in stocks}
    fund_long = fund_short = []
    case = "two_sided"
    if longs and not shorts:
        cand = [x for x in neutral if not x.get("bs")]
        if not cand:
            return {"weights": w, "case": "flat", "net": net}
        f = min(x["s"] for x in cand)
        fund_short = [x for x in cand if x["s"] == f]
        longs = [x for x in longs if x["s"] > f + FUND_GAP]
        case = "funding"
        if not longs:
            return {"weights": w, "case": "flat", "net": net}
    elif shorts and not longs:
        cand = [x for x in neutral if not x.get("bl")]
        if not cand:
            return {"weights": w, "case": "flat", "net": net}
        f = max(x["s"] for x in cand)
        fund_long = [x for x in cand if x["s"] == f]
        shorts = [x for x in shorts if x["s"] < f - FUND_GAP]
        case = "funding"
        if not shorts:
            return {"weights": w, "case": "flat", "net": net}
    elif not longs and not shorts:
        return {"weights": w, "case": "flat", "net": net}
    lt, st = (100 + net) / 2, (100 - net) / 2
    if fund_long:
        for x in fund_long:
            w[x["t"]] = lt / len(fund_long)
    else:
        b = {x["t"]: base_long(x["s"]) for x in longs}
        tot = sum(b.values())
        for t, v in b.items():
            w[t] = lt * v / tot
    if fund_short:
        for x in fund_short:
            w[x["t"]] = -st / len(fund_short)
    else:
        b = {x["t"]: base_short(x["s"]) for x in shorts}
        tot = sum(b.values())
        for t, v in b.items():
            w[t] = -st * v / tot
    return {"weights": w, "case": case, "net": net}


def portfolio_cap(caps, nets):
    """Step 4, guide 1.41.0 "heavy side down" (SCALE_HEAVY_SIDE_DOWN). caps:
    {code: sector gross, % NAV}; nets: {code: net, % of the sector's gross}.
    When |N| / G is over the limit L, x = (|N| - L*G) / (1 - L) comes off the
    heavy side (longs when the book is net long) of the sectors leaning with
    the book, pro rata by their nets; nothing grows and x stays in cash.
    Returns ({code: factor on that sector's heavy side, 1.0 = untouched},
    x in % NAV or None, net/gross before, +1 / -1 / 0 = the heavy side).

    Until 1.41.0 this scaled those sectors' NETS by one k and kept the gross
    (three equal sectors +20/+10/+10: nets 15/7.5/7.5). The same case now
    cuts 3.70 off the longs and ends at gross 96.3, so a caller must scale
    the heavy side's WEIGHTS, never rebuild the sector at a smaller net."""
    G = sum(caps.values())
    tot = sum(caps[c] * nets[c] / 100 for c in caps)
    ratio = abs(tot) / G if G else 0.0
    one = {c: 1.0 for c in caps}
    if ratio <= NET_CAP + 1e-12 or tot == 0:
        return one, None, ratio, 0
    sign = 1 if tot > 0 else -1
    x = (abs(tot) - NET_CAP * G) / (1 - NET_CAP)
    H = sum(caps[c] * nets[c] / 100 for c in caps if nets[c] * sign > 0)
    for c in caps:
        if nets[c] * sign > 0:
            heavy = caps[c] * (100 + sign * nets[c]) / 200      # that side's % NAV
            one[c] = max(0.0, 1 - x * (caps[c] * nets[c] / 100 / H) / heavy)
    return one, x, ratio, sign


# ---------------------------------------------------------------- reading state
def load_state(folder, capitals=None):
    """Folder of raw alphalab_get_scores responses: <anything>__company.json
    (factors = the levers, include cells+totals) and <anything>__sector.json
    (basis SECTOR). The sector code is read from the payload, not the name."""
    sectors = {}
    for p in sorted(glob.glob(os.path.join(folder, "*.json"))):
        d = json.load(open(p, encoding="utf-8"))
        if "error" in d:
            raise SystemExit(f"{p}: alphalab error {d['error']}")
        d = d["data"]
        code = d["sector"]
        date = d["dates"][-1] if d["dates"] else None
        sec = sectors.setdefault(code, {"code": code, "date": date})
        fw = d["factor_weights"].get(date, {}) if date else {}
        if d["basis"] == "SECTOR":
            tot = [t for t in d["totals"] if t["date"] == date]
            sec["sector_score"] = tot[0]["score"] if tot else None
            sec["sector_weights"] = fw
            sec["sector_values"] = {c["factor"]: c["value"] for c in d["cells"] if c["date"] == date}
        else:
            sec["weights"] = fw
            stocks = {}
            for t in d["totals"]:
                if t["date"] != date:
                    continue
                stocks[t["ticker"]] = {"t": t["ticker"], "s": t["score"],
                                       "bl": bool(t["blocked_long"]), "bs": bool(t["blocked_short"]),
                                       "lev": {}}
            levs = lever_codes(fw) + extra_codes(fw)
            for c in d["cells"]:
                if c["date"] != date or c["ticker"] not in stocks or c["factor"] not in levs:
                    continue
                if c["value"] is None or c["score"] is None or abs(c["value"] - c["score"]) > 1e-9:
                    raise SystemExit(f"{code} {c['ticker']} {c['factor']}: not a DIRECT value "
                                     f"(value {c['value']}, score {c['score']}) - the solver needs score == value")
                stocks[c["ticker"]]["lev"][c["factor"]] = c["value"]
            sec["stocks"] = list(stocks.values())
    caps = capitals or {}
    n = len(sectors)
    for code, sec in sectors.items():
        for k in ("stocks", "sector_score"):
            if k not in sec:
                raise SystemExit(f"{code}: missing the {'company' if k == 'stocks' else 'SECTOR'} response")
        sec["valuation"] = sec["sector_values"].get(VAL)
        sec["capital"] = caps.get(code, 100.0 / n)
        sec["net"] = net_from(sec["sector_score"], sec["valuation"])
    return sectors


def load_capitals():
    if os.path.exists(CAPITAL_FILE):
        return json.load(open(CAPITAL_FILE, encoding="utf-8"))
    return {}


# ---------------------------------------------------------------- the solver
def positions(sectors):
    """% of NAV per ticker, after the portfolio cap. Returns (pos, info)."""
    caps = {c: s["capital"] for c, s in sectors.items()}
    nets = {}
    for c, s in sectors.items():
        b = build_sector(s["stocks"], s["net"])
        nets[c] = s["net"] if b["case"] != "flat" else 0
    fac, cut, ratio, sign = portfolio_cap(caps, nets)
    pos = {}
    for c, s in sectors.items():
        b = build_sector(s["stocks"], s["net"])
        for t, w in b["weights"].items():
            if w * sign > 0:                  # the heavy side of a same-leaning sector
                w *= fac[c]
            pos[t] = (c, w * s["capital"] / 100)
    return pos, {"cut": cut, "ratio": ratio, "nets": nets, "factors": fac}


# IMS tokens that are not the first word of AlphaLab's Bloomberg ticker (book 2026-12-03)
ALIASES = {"JINDA": "JINDALST", "KPITT": "KPITTECH", "COFOR": "COFORGE", "KAYNE": "KAYNES"}


def find_ticker(sectors, name):
    name = name.strip().upper()
    name = ALIASES.get(name, name)
    hits = []
    for c, s in sectors.items():
        for x in s["stocks"]:
            tok = x["t"].split()[0].upper()
            if x["t"].upper() == name or tok == name:
                hits.append((c, x["t"]))
    if len(hits) != 1:
        raise SystemExit(f"'{name}': {'no match' if not hits else 'ambiguous ' + str(hits)} "
                         "- give the IMS token (TCS, PWGR) or the full Bloomberg ticker")
    return hits[0]


def lever_room(sec, x, extra=False):
    """(lowest, highest) final score reachable by moving only the levers
    (plus EXTRA_LEVERS when extra)."""
    lo = hi = x["s"]
    for f in lever_codes(sec["weights"]) + (extra_codes(sec["weights"]) if extra else []):
        wf = sec["weights"].get(f, 0)
        v = x["lev"].get(f)
        if not wf or v is None:
            continue
        lo += wf * (VMIN - v) / 100
        hi += wf * (VMAX - v) / 100
    return lo, hi


def lever_cells(sec, x, new_score, extra=False):
    """Move both levers by the same points; clip at 1..5, rest to the other.
    With extra, whatever the two levers cannot reach goes to EXTRA_LEVERS."""
    need = new_score - x["s"]
    prim = [f for f in lever_codes(sec["weights"]) if x["lev"].get(f) is not None]
    ext = [f for f in extra_codes(sec["weights"]) if x["lev"].get(f) is not None] if extra else []
    fs = prim + ext
    vals = {f: x["lev"][f] for f in fs}
    for group in (prim, ext):
        for _ in range(3):
            if abs(need) < 1e-9:
                break
            free = [f for f in group if (need > 0 and vals[f] < VMAX - 1e-9) or (need < 0 and vals[f] > VMIN + 1e-9)]
            if not free:
                break
            wsum = sum(sec["weights"][f] for f in free)
            dv = need * 100 / wsum
            for f in free:
                nv = min(VMAX, max(VMIN, vals[f] + dv))
                need -= sec["weights"][f] * (nv - vals[f]) / 100
                vals[f] = nv
    vals = {f: round(v, 4) for f, v in vals.items()}
    achieved = round(x["s"] + sum(sec["weights"][f] * (vals[f] - x["lev"][f]) / 100 for f in fs), 4)
    return {f: v for f, v in vals.items() if abs(v - x["lev"][f]) > 1e-9}, achieved


def sector_cells(sec, n):
    """Sector factor values that put the net at n. Valuation moves only when
    the gate blocks; the other factors move by equal points."""
    vals = dict(sec["sector_values"])
    wts = sec["sector_weights"]
    W = sum(wts.values())
    score = lambda: sum(wts[f] * vals[f] for f in wts) / W
    v = vals.get(VAL)
    if n != 0 and v is not None and not (2.5 < v < 3.5):
        if n > 0 and not v > 2.5:
            vals[VAL] = 2.55
        if n < 0 and not v < 3.5:
            vals[VAL] = 3.45
    target = band_target(n, score())
    others = [f for f in wts if f != VAL]
    for pool in (others, list(wts)):
        for _ in range(4):
            need = target - score()
            if abs(need) < 1e-9:
                break
            free = [f for f in pool if (need > 0 and vals[f] < VMAX - 1e-9) or (need < 0 and vals[f] > VMIN + 1e-9)]
            if not free:
                break
            dv = need * W / sum(wts[f] for f in free)
            for f in free:
                vals[f] = min(VMAX, max(VMIN, vals[f] + dv))
        if abs(target - score()) < 1e-9:
            break
    vals = {f: round(x, 4) for f, x in vals.items()}
    new_score = round(sum(wts[f] * vals[f] for f in wts) / W, 4)
    if net_from(new_score, vals.get(VAL)) != n:
        raise SystemExit(f"{sec['code']}: the sector factors cannot reach a net of {n:+d} "
                         f"(best sector score {new_score}, valuation {vals.get(VAL)})")
    changed = {f: x for f, x in vals.items() if abs(x - sec["sector_values"][f]) > 1e-9}
    return changed, new_score


def solve(sectors, name, delta):
    code, tkr = find_ticker(sectors, name)
    sec = sectors[code]
    before, binfo = positions(sectors)
    b = build_sector(sec["stocks"], sec["net"])
    if b["case"] != "two_sided":
        raise SystemExit(f"{code} is {b['case']} today; /trade only moves a two-sided sector")
    C = sec["capital"]
    nav = {t: w * C / 100 for t, w in b["weights"].items()}
    L = sum(v for v in nav.values() if v > 0)
    S = -sum(v for v in nav.values() if v < 0)
    w0 = nav[tkr]
    side = 1 if w0 > 0 else -1 if w0 < 0 else (1 if delta > 0 else -1)
    cands = []
    for n in NETS:
        if side > 0:
            Lp, Sp = S * (100 + n) / (100 - n), S
            e = Lp - L
            new = w0 + e
            ok = new > 1e-9
        else:
            Lp, Sp = L, L * (100 - n) / (100 + n)
            e = -(Sp - S)
            new = w0 + e
            ok = new < -1e-9
        if ok:
            cands.append({"net": n, "change": e, "new": new, "L": Lp, "S": Sp, "C": Lp + Sp})
    if not cands:
        raise SystemExit(f"{tkr}: no net step leaves it on its side")
    pick = min(cands, key=lambda c: (abs(c["change"] - delta), abs(c["change"])))
    plan = {"sector": code, "ticker": tkr, "asked": delta, "before_nav": w0, "pick": pick,
            "steps": cands, "capital_before": C, "net_before": sec["net"], "stock_cells": {},
            "sector_cells": {}, "new_scores": {}}
    if abs(pick["change"]) < 1e-9:
        plan["note"] = "rounds to no change: the nearest net step is the current one"
        return plan, before, before, binfo, binfo
    # target NAVs on the traded side; the other side is untouched
    side_nav = {t: v for t, v in nav.items() if v * side > 0 or t == tkr}
    side_nav[tkr] = pick["new"]
    tot = sum(abs(v) for v in side_nav.values())
    p = {t: abs(v) / tot for t, v in side_nav.items()}
    stocks = {x["t"]: x for x in sec["stocks"]}
    base = base_long if side > 0 else base_short
    inv = (lambda b_: LONG_LINE - 1 + math.exp(b_)) if side > 0 else (lambda b_: SHORT_LINE + 1 - math.exp(b_))
    lam_lo, lam_hi = 0.0, float("inf")
    for t in p:
        lo, hi = lever_room(sec, stocks[t])
        if side > 0:
            lo = max(lo, LONG_LINE + EPS_LINE)
            if hi <= lo:
                raise SystemExit(f"{t}: its levers cannot lift it above {LONG_LINE}")
            blo, bhi = base(lo), base(hi)
        else:
            hi = min(hi, SHORT_LINE - EPS_LINE)
            if hi <= lo:
                raise SystemExit(f"{t}: its levers cannot take it below {SHORT_LINE}")
            blo, bhi = base(hi), base(lo)
        lam_lo, lam_hi = max(lam_lo, blo / p[t]), min(lam_hi, bhi / p[t])
    if lam_lo > lam_hi:
        raise SystemExit(f"{code}: no set of sentiment / consensus values on its side gives those sizes "
                         f"(the levers are at their limits)")
    cost = lambda lam: sum(abs(inv(lam * p[t]) - stocks[t]["s"]) for t in p)
    grid = [lam_lo + (lam_hi - lam_lo) * i / 4000 for i in range(4001)]
    lam = min(grid, key=cost)
    after_stocks = []
    for x in sec["stocks"]:
        y = dict(x)
        if x["t"] in p:
            target = round(inv(lam * p[x["t"]]), 4)
            cells, ach = lever_cells(sec, x, target)
            if cells:
                plan["stock_cells"][x["t"]] = cells
            y["s"] = ach
            plan["new_scores"][x["t"]] = (x["s"], ach)
        after_stocks.append(y)
    new_sec = dict(sec, stocks=after_stocks, capital=pick["C"], net=pick["net"])
    if pick["net"] != sec["net"]:
        cells, ss = sector_cells(sec, pick["net"])
        plan["sector_cells"] = cells
        plan["sector_score"] = (sec["sector_score"], ss)
    after_sectors = dict(sectors)
    after_sectors[code] = new_sec
    after, ainfo = positions(after_sectors)
    plan["capitals_after"] = {c: s["capital"] for c, s in after_sectors.items()}
    return plan, before, after, binfo, ainfo


# ---------------------------------------------------------------- whole-sector fit
NEUTRAL_PAD = 0.001               # a name sized to 0 lands this far inside the neutral zone


def fit_sector(sec, targets):
    """Every name in one sector at once. targets: {ticker: signed % of NAV};
    a name not in it is sized to 0. The sector net is the nearest step to
    the targets' own net, the capital is their gross, and inside each side
    the scores are solved for the targets' ratios (the same common-scale
    rule as solve). Refuses rather than approximating a side the levers
    cannot reach. Added 2026-12-04: chaining single trades over the 3-Dec
    book missed by 0.49% of NAV on average (each trade has ~5 possible
    sizes and the next trade in the sector undoes the last); fitting the
    sector at once leaves only the net's rounding."""
    code = sec["code"]
    stocks = {x["t"]: x for x in sec["stocks"]}
    tg = {t: targets.get(t, 0.0) for t in stocks}
    L = sum(v for v in tg.values() if v > 0)
    S = -sum(v for v in tg.values() if v < 0)
    plan = {"sector": code, "targets": tg, "stock_cells": {}, "sector_cells": {},
            "new_scores": {}, "net_before": sec["net"], "capital_before": sec["capital"], "extra": []}

    def room(t, need_lo=None, need_hi=None):
        """Lever room; falls back to EXTRA_LEVERS when the two levers cannot
        reach [need_lo, need_hi] (either end may be None)."""
        lo, hi = lever_room(sec, stocks[t])
        ok = (need_lo is None or hi >= need_lo - 1e-12) and (need_hi is None or lo <= need_hi + 1e-12)
        if not ok and extra_codes(sec["weights"]):
            lo2, hi2 = lever_room(sec, stocks[t], extra=True)
            if (lo2, hi2) != (lo, hi):
                plan["extra"].append(t)
                return lo2, hi2
        return lo, hi

    if L == 0 and S == 0:
        sides = {}
        plan.update(net=0, raw_net=0.0, capital=0.0)
    else:
        if L == 0 or S == 0:
            raise SystemExit(f"{code}: the targets are one-sided; the page would build a funding case, "
                             "which a fit does not solve - size it by hand")
        raw = 100 * (L - S) / (L + S)
        # a tie (CEMENT's book sat at +5.0% on 2026-12-03) keeps the page's current net
        n = min(NETS, key=lambda s_: (round(abs(s_ - raw), 9), s_ != sec["net"], abs(s_)))
        plan.update(net=n, raw_net=raw, capital=L + S)
        sides = {1: {t: v / L for t, v in tg.items() if v > 0},
                 -1: {t: -v / S for t, v in tg.items() if v < 0}}
    targets_s = {}
    for side, p in sides.items():
        base = base_long if side > 0 else base_short
        if side > 0:
            inv = lambda b_: LONG_LINE - 1 + math.exp(b_)
        else:
            inv = lambda b_: SHORT_LINE + 1 - math.exp(b_)
        def lam_range(ratio_extra):
          lam_lo, lam_hi = 0.0, float("inf")
          for t in p:
            x = stocks[t]
            if (side > 0 and x.get("bl")) or (side < 0 and x.get("bs")):
                raise SystemExit(f"{t}: AlphaLab blocks it on that side today - it cannot be sized there")
            if side > 0:
                lo, hi = (lever_room(sec, x, extra=True) if ratio_extra
                          else room(t, need_lo=LONG_LINE + EPS_LINE))
                lo = max(lo, LONG_LINE + EPS_LINE)
                if hi < lo - 1e-12:     # equal is fine: a name with no lever room keeps its score
                    raise SystemExit(f"{t}: its levers cannot lift it above {LONG_LINE} (best {hi:.4f})")
                blo, bhi = base(lo), base(hi)
            else:
                lo, hi = (lever_room(sec, x, extra=True) if ratio_extra
                          else room(t, need_hi=SHORT_LINE - EPS_LINE))
                hi = min(hi, SHORT_LINE - EPS_LINE)
                if hi < lo - 1e-12:
                    raise SystemExit(f"{t}: its levers cannot take it below {SHORT_LINE} (best {lo:.4f})")
                blo, bhi = base(hi), base(lo)
            lam_lo, lam_hi = max(lam_lo, blo / p[t]), min(lam_hi, bhi / p[t])
          return lam_lo, lam_hi
        lam_lo, lam_hi = lam_range(False)
        if lam_lo > lam_hi * (1 + 1e-9) and code in RATIO_EVENTS and extra_codes(sec["weights"]):
            # PM 2026-12-10 ("Yes, allow it"): NON_FERROUS has no sentiment factor, so its
            # side ratios may also move CAT_EVENT_DRIVEN. lever_cells still spends the
            # consensus gap first; a leg whose events cell moves gets a NOTE.
            lam_lo, lam_hi = lam_range(True)
            plan["extra"] += [t for t in p if t not in plan["extra"]]
        if lam_lo > lam_hi * (1 + 1e-9):
            raise SystemExit(f"{code}: no sentiment / consensus values give the {'long' if side > 0 else 'short'} "
                             "side those ratios (the levers are at their limits)")
        cost = lambda lam: sum(abs(inv(lam * p[t]) - stocks[t]["s"]) for t in p)
        lam_hi = max(lam_hi, lam_lo)
        lam = min([lam_lo + (lam_hi - lam_lo) * i / 4000 for i in range(4001)], key=cost)
        for t in p:
            targets_s[t] = round(inv(lam * p[t]), 4)
    # sized to 0: into the neutral zone (the pools are strict: > 3.3 long, < 2.8 short)
    for t, x in stocks.items():
        if tg[t] != 0 or x["s"] is None:
            continue
        blocked = (x["s"] > LONG_LINE and x.get("bl")) or (x["s"] < SHORT_LINE and x.get("bs"))
        if blocked or SHORT_LINE <= x["s"] <= LONG_LINE:
            continue
        want = LONG_LINE - NEUTRAL_PAD if x["s"] > LONG_LINE else SHORT_LINE + NEUTRAL_PAD
        lo, hi = room(t, need_lo=want, need_hi=want)
        if not lo <= want <= hi:
            raise SystemExit(f"{t}: its levers cannot bring it into the neutral zone to size it at 0")
        targets_s[t] = want
    after = []
    for t, x in stocks.items():
        y = dict(x)
        if t in targets_s and abs(targets_s[t] - x["s"]) > 1e-9:
            cells, ach = lever_cells(sec, x, targets_s[t], extra=t in plan["extra"])
            if cells:
                plan["stock_cells"][t] = cells
                y["lev"] = dict(x["lev"], **cells)
            y["s"] = ach
            plan["new_scores"][t] = (x["s"], ach)
        after.append(y)
    # a NOTE only where an events cell actually moved (a RATIO_EVENTS side marks every leg)
    plan["extra"] = [t for t in plan["extra"] if any(f in EXTRA_LEVERS for f in plan["stock_cells"].get(t, {}))]
    new_sec = dict(sec, stocks=after, capital=plan["capital"], net=plan["net"])
    if plan["net"] != sec["net"] and plan["capital"] > 0:
        cells, ss = sector_cells(sec, plan["net"])
        plan["sector_cells"] = cells
        plan["sector_score"] = (sec["sector_score"], ss)
        new_sec["sector_values"] = dict(sec["sector_values"], **cells)
        new_sec["sector_score"] = ss
        new_sec["valuation"] = new_sec["sector_values"].get(VAL)
    # the definitive check: rebuild the sector from the new scores
    b = build_sector(after, plan["net"])
    if plan["capital"] > 0 and b["case"] != "two_sided":
        raise SystemExit(f"{code}: the solved scores build a {b['case']} sector, not two-sided")
    plan["case"] = b["case"]
    return plan, new_sec


def fit_book(sectors, targets, hold=()):
    """targets: {ticker: signed % NAV} across the portfolio. Every sector is
    fitted; capitals become the targets' sector gross in the SAME units, so
    the fit is scale-free: scores set ratios and nets, the PM sets gross.
    hold: sectors with no trades since their last sync. Their scores are left
    exactly as they are, and they are sized at the book's gross so the report
    and the shares still cover them."""
    plans, after_sec = {}, {}
    for code, sec in sectors.items():
        names = {x["t"] for x in sec["stocks"]}
        mine = {t: v for t, v in targets.items() if t in names}
        if code in hold:
            cap = sum(abs(v) for v in mine.values())
            plans[code] = {"sector": code, "held": True, "targets": {t: mine.get(t, 0.0) for t in names},
                           "stock_cells": {}, "sector_cells": {}, "capital": cap, "net": sec["net"]}
            after_sec[code] = dict(sec, capital=cap)
            continue
        try:
            plans[code], after_sec[code] = fit_sector(sec, mine)
        except SystemExit as e:        # one sector's refusal must not hide the other six
            plans[code] = {"sector": code, "error": str(e), "targets": {x["t"]: mine.get(x["t"], 0.0)
                                                                       for x in sec["stocks"]},
                           "stock_cells": {}, "sector_cells": {}, "capital": sec["capital"]}
            after_sec[code] = sec
    before, binfo = positions(sectors)
    after, ainfo = positions(after_sec)
    return plans, before, after, binfo, ainfo, after_sec


def book_targets(sectors, snap_date, db=None):
    """The IMS snapshot's legs as {AlphaLab ticker: % NAV}. Options are left
    out (their MV is premium, not exposure) and listed; a token the page
    does not carry refuses the whole fit."""
    import sqlite3
    db = db or os.path.join(REPO, "data", "ims.db")
    con = sqlite3.connect(db)
    rows = con.execute("SELECT root, mv_pct FROM book_positions WHERE snap_date = ?", (snap_date,)).fetchall()
    if not rows:
        raise SystemExit(f"no book snapshot stored for {snap_date}")
    out, opts, missing = {}, [], []
    for root, mv in rows:
        if "/" in root:
            opts.append((root, round(mv * 100, 3)))
            continue
        tok = root.split()[0]
        try:
            _, t = find_ticker(sectors, tok)
        except SystemExit:
            missing.append(tok)
            continue
        out[t] = out.get(t, 0.0) + mv * 100
    if missing:
        raise SystemExit(f"book legs not on the AlphaLab page: {missing} - add an ALIASES entry or the member")
    return out, opts


# the guide files trade.py's arithmetic and the save step rest on; a change anywhere else
# (weights, checks, sector admin) cannot alter how scores become positions
GUIDE_FILES = ("reference/shared/construction.md", "reference/shared/total-score.md",
               "reference/shared/dated-values.md", "reference/scores.md")


def guide_diff(old, new):
    """Unified diff lines of GUIDE_FILES between two guides' {path: text}. A
    file missing on either side counts as a change, never as 'same'."""
    import difflib
    out = []
    for f in GUIDE_FILES:
        a, b = old.get(f), new.get(f)
        if a is None or b is None:
            out.append(f"{f}: missing from the {'accepted' if a is None else 'new'} guide")
        elif a != b:
            out += list(difflib.unified_diff(a.splitlines(), b.splitlines(), f, f, n=1, lineterm=""))
    return out


def check_guide(path, accept=False, store=None):
    """PM 2026-12-16: "if they update the guide again, just accept it unless it
    drastically changes the process". The same rules are accepted here; changed
    ones are printed for the agent to judge, and --accept-guide records its yes.
    The read-back after a save CANNOT catch a missed rule change: it rebuilds
    the page with these same rules. Returns True when the version may be used."""
    store = store or GUIDE_STORE
    d = json.load(open(path, encoding="utf-8"))["data"]
    ver, files = d["version"], d["files"]
    old = json.load(open(store, encoding="utf-8")) if os.path.exists(store) else None
    diff = guide_diff(old["files"], files) if old else ["no accepted guide stored to compare with"]
    was = old["version"] if old else None
    if diff and not accept:
        print(f"GUIDE {was} -> {ver}: RULES TEXT CHANGED, not accepted yet")
        print("\n".join(diff))
        return False
    os.makedirs(os.path.dirname(store), exist_ok=True)
    json.dump({"version": ver, "files": {f: files[f] for f in GUIDE_FILES if f in files}},
              open(store, "w", encoding="utf-8"), indent=1)
    print(f"GUIDE {ver}: " + ("unchanged" if was == ver and not diff else
                              f"accepted (was {was}), " + ("rules text changed, judged compatible" if diff
                                                           else "rules text identical")))
    return True


def load_synced(path=None):
    path = path or SYNCED_FILE
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}


def book_lots(sectors, snap_date, db=None):
    """{AlphaLab ticker: signed lots} on one snapshot, options left out. MAX over
    a name's contracts, never the sum (book_io.booked_walk's rule): mid-roll the
    IMS can list the old and the new contract together (MPHL 20-Nov-2026: X6 2 +
    Z6 2), and a sum would read the roll as a trade, twice. A token the page does
    not carry keeps its own name; None when the snapshot is not stored."""
    import sqlite3
    con = sqlite3.connect(db or os.path.join(REPO, "data", "ims.db"))
    rows = con.execute("SELECT root, contract, side, qty FROM book_positions WHERE snap_date = ?",
                       (snap_date,)).fetchall()
    con.close()
    if not rows:
        return None
    by = {}
    for root, contract, side, qty in rows:
        if "/" in root:
            continue
        try:
            _, t = find_ticker(sectors, root.split()[0])
        except SystemExit:
            t = root.split()[0]
        c = by.setdefault(t, {})
        c[contract] = c.get(contract, 0.0) + (qty if side == "L" else -qty)
    return {t: max(c.values(), key=abs) for t, c in by.items()}


def sector_trades(sectors, snap_date, synced, db=None):
    """{sector: [(ticker, lots then, lots now)]} since each sector's last
    verified sync, or None where there is no baseline (so it is fitted).
    PM 2026-12-16: "you dont change scores if that sector has no trades". LOTS,
    not mv_pct: a price move or a rollover is not a trade. The baseline is the
    last SYNC, not yesterday, so a night the sync missed or a sector it refused
    still gets its trades the next time."""
    now, out = book_lots(sectors, snap_date, db), {}
    for code, sec in sectors.items():
        base = synced.get(code)
        then = book_lots(sectors, base, db) if base and base <= snap_date else None
        if then is None or now is None:
            out[code] = None
            continue
        out[code] = [(x["t"], then.get(x["t"], 0.0), now.get(x["t"], 0.0)) for x in sec["stocks"]
                     if then.get(x["t"], 0.0) != now.get(x["t"], 0.0)]
    return out


def book_report(plans, before, after, binfo, ainfo, targets, opts, date, snap):
    out = [f"/trade --book {snap}: fit every sector to the IMS snapshot "
           f"(scores dated {date}, guide {GUIDE_VERSION})"]
    if opts:
        out.append("  options left out (premium, not exposure): " + ", ".join(f"{r} {v:+.3f}%" for r, v in opts))
    gross = sum(abs(v) for v in targets.values())
    k = 100 / gross
    out.append(f"  book gross {gross:.2f}% of NAV; the % columns are at 100% gross (x{k:.3f})")
    miss, hmiss = [], []
    for code, pl in plans.items():
        out.append("")
        if pl.get("error"):
            out.append(f"  {code}: REFUSED - {pl['error']}. Nothing saved here; the page keeps today's sizes:")
            for t in sorted(pl["targets"], key=lambda t: -pl["targets"][t]):
                out.append(f"    {t:20s} book {pl['targets'][t] * k:+6.2f}  page (unchanged, not comparable) "
                           f"{before.get(t, (code, 0.0))[1]:+6.2f} % NAV at today's gross")
            continue
        if pl.get("held"):
            out.append(f"  {code}: NO TRADES since the last sync - scores left as they are "
                       f"(net {pl['net']:+d}, book gross {pl['capital']:.2f}% NAV)")
            for t in sorted(pl["targets"], key=lambda t: -pl["targets"][t]):
                tg, a = pl["targets"][t] * k, after.get(t, (code, 0.0))[1] * k
                hmiss.append(abs(a - tg))
                out.append(f"    {t:20s} book {tg:+6.2f}  page {a:+6.2f}  miss {a - tg:+5.2f}")
            continue
        out.append(f"  {code}: book net {pl['raw_net']:+.1f}% -> step {pl['net']:+d} (was {pl['net_before']:+d}), "
                   f"gross {pl['capital']:.2f}% NAV")
        if pl["sector_cells"]:
            s0, s1 = pl["sector_score"]
            out.append(f"    sector score {s0} -> {s1}: " +
                       ", ".join(f"{f} -> {v:g}" for f, v in pl["sector_cells"].items()))
        for t in pl.get("extra", []):
            out.append(f"    NOTE {t}: sentiment and consensus could not reach the book's side; "
                       f"{', '.join(EXTRA_LEVERS)} moves too")
        for t in sorted(pl["targets"], key=lambda t: -pl["targets"][t]):
            tg = pl["targets"][t] * k
            a = after[t][1] * k
            miss.append(abs(a - tg))
            sc = pl["new_scores"].get(t)
            cells = pl["stock_cells"].get(t, {})
            cs = (f"final {sc[0]:.4f} -> {sc[1]:.4f}  " + ", ".join(f"{f} -> {v:g}" for f, v in cells.items())
                  if sc else "no change")
            out.append(f"    {t:20s} book {tg:+6.2f}  page {a:+6.2f}  miss {a - tg:+5.2f}  {cs}")
    G, exact, whole = fixed_shares({c: pl["capital"] for c, pl in plans.items() if not pl.get("error")})
    out.append("")
    out.append("  sector shares to set (FIXED, % of gross): " + ", ".join(f"{c} {exact[c]:.2f}" for c in exact))
    out.append(f"    whole numbers: {whole}")
    bad = [c for c, pl in plans.items() if pl.get("error")]
    if bad:
        out.append(f"  WARNING: {len(bad)} sector(s) refused and left as they are: {bad}. The shares above leave "
                   "them out; the portfolio net below mixes the fit with their current scores.")
    if miss:
        out.append(f"  miss vs book at 100% gross (fitted sectors): mean {sum(miss) / len(miss):.3f}, worst {max(miss):.3f} "
                   "(from rounding each sector's net to a step, and the 4-decimal scores)")
    if hmiss:
        out.append(f"  miss vs book at 100% gross (sectors with no trades, left alone): mean {sum(hmiss) / len(hmiss):.3f}, "
                   f"worst {max(hmiss):.3f} (adds price drift since the last sync)")
    out.append(f"  portfolio |net|/gross: {binfo['ratio'] * 100:.2f}% -> {ainfo['ratio'] * 100:.2f}% "
               f"(cap {NET_CAP * 100:.0f}%)")
    if ainfo["cut"] is not None:
        out.append(f"  WARNING: over the cap - AlphaLab cuts {ainfo['cut']:.2f}% of NAV off the heavy side "
                   "of the same-leaning sectors and leaves it in cash")
    return "\n".join(out)


VERIFY_TOL = 0.05                 # % of NAV at 100% gross, page vs what the fit expected


def verify_book(sectors, targets, payload=None, expect=None):
    """After a save: rebuild the page from the RE-READ scores, each sector at
    the book's gross (as fit_book sizes it), and check (1) every saved cell
    reads back, (2) every leg lands where the fit said it would (`expect`,
    written by --book, % NAV at 100% gross) within VERIFY_TOL. Without
    `expect`, (2) is only "every book leg is on its book side". The miss
    against the BOOK is printed, never gated: it is the sector net's
    rounding to a step, which the fit chose knowingly (a first draft gated
    it at 0.5 and failed its own fixture on that rounding alone). Added
    2026-12-10 for the unattended nightly sync (book-to-alphalab): a save
    nobody is watching needs a check that can fail. Returns (ok, lines)."""
    out, bad = [], []
    secs = {}
    for code, sec in sectors.items():
        names = {x["t"] for x in sec["stocks"]}
        cap = sum(abs(v) for t, v in targets.items() if t in names)
        secs[code] = dict(sec, capital=cap)
    for blk in payload or []:
        sec = secs.get(blk["sector"])
        if sec is None:
            bad.append(f"{blk['sector']}: in the plan but not re-read")
            continue
        lev = {x["t"]: x["lev"] for x in sec["stocks"]}
        for c in blk["company_cells"]:
            got = lev.get(c["ticker"], {}).get(c["factor"])
            if got is None or abs(got - c["value"]) > 1e-3:
                bad.append(f"{blk['sector']} {c['ticker']} {c['factor']}: saved {c['value']}, reads {got}")
        for c in blk["sector_cells"]:
            got = sec["sector_values"].get(c["factor"])
            if got is None or abs(got - c["value"]) > 1e-3:
                bad.append(f"{blk['sector']} SECTOR {c['factor']}: saved {c['value']}, reads {got}")
    pos, info = positions(secs)
    gross = sum(abs(v) for v in targets.values()) or 1.0
    k = 100 / gross
    miss = []
    names = sorted(set(targets) | set(expect or {}) | {t for t, (c, v) in pos.items() if v},
                   key=lambda t: -targets.get(t, 0.0))
    for t in names:
        tg = targets.get(t, 0.0) * k
        a = pos.get(t, (None, 0.0))[1] * k
        miss.append(abs(a - tg))
        flag = ""
        if expect is not None and t not in expect:
            flag = "  (refused sector: not checked)"
        elif expect is not None:
            e = expect[t]
            if abs(a - e) > VERIFY_TOL:
                flag = f"  NOT AS PLANNED (expected {e:+.2f})"
                bad.append(f"{t}: page {a:+.2f}, the fit expected {e:+.2f}")
        elif tg != 0 and (a == 0 or (a > 0) != (tg > 0)):
            flag = "  WRONG SIDE"
            bad.append(f"{t}: book {tg:+.2f}, page {a:+.2f} (wrong side)")
        out.append(f"  {t:22s} book {tg:+6.2f}  page {a:+6.2f}  miss {a - tg:+5.2f}{flag}")
    out.append(f"  miss vs book: mean {sum(miss) / max(len(miss), 1):.3f}, worst {max(miss or [0]):.3f} "
               f"(% NAV at 100% gross); portfolio |net|/gross {info['ratio'] * 100:.2f}%")
    out.append("VERIFY OK" if not bad else "VERIFY FAILED:\n  " + "\n  ".join(bad))
    return not bad, out


def book_expect(after, targets, plans):
    """The page the fit expects, % NAV at 100% gross, for verify_book: every
    name of every FITTED sector, zeros included. A refused sector is left
    out: its sizes are today's, at today's gross, not the book's."""
    k = 100 / (sum(abs(v) for v in targets.values()) or 1.0)
    ok = {c for c, pl in plans.items() if not pl.get("error")}
    return {t: round(v * k, 6) for t, (c, v) in after.items() if c in ok}


def book_payload(plans, date, reason):
    return [{"sector": code,
             "company_cells": [{"ticker": t, "factor": f, "date": date, "value": v, "reason": reason}
                               for t, cells in pl["stock_cells"].items() for f, v in cells.items()],
             "sector_cells": [{"factor": f, "date": date, "value": v, "reason": reason}
                              for f, v in pl["sector_cells"].items()],
             "capital": pl["capital"]}
            for code, pl in plans.items() if not pl.get("error") and (pl["stock_cells"] or pl["sector_cells"])]


# ---------------------------------------------------------------- report
def fixed_shares(caps):
    G = sum(caps.values())
    exact = {c: 100 * v / G for c, v in caps.items()}
    floor = {c: int(math.floor(v)) for c, v in exact.items()}
    left = 100 - sum(floor.values())
    for c in sorted(exact, key=lambda c: exact[c] - floor[c], reverse=True)[:left]:
        floor[c] += 1
    return G, exact, floor


def report(plan, before, after, binfo, ainfo, date):
    out = []
    pk = plan["pick"]
    out.append(f"/trade {plan['ticker']} {plan['asked']:+.2f}% NAV  ({plan['sector']}, scores dated {date}, "
               f"rules = AlphaLab guide {GUIDE_VERSION})")
    out.append("  steps the sector net allows, everything else held: " + ", ".join(
        f"net {c['net']:+d} -> {c['change']:+.2f}%" for c in plan["steps"]))
    out.append(f"  ROUNDED TO: {pk['change']:+.2f}% (net {plan['net_before']:+d} -> {pk['net']:+d})"
               + ("" if abs(pk["change"] - plan["asked"]) < 0.005 else
                  f"  [asked {plan['asked']:+.2f}, off by {pk['change'] - plan['asked']:+.2f}]"))
    if plan.get("note"):
        out.append("  " + plan["note"] + ". Nothing to save.")
        return "\n".join(out)
    if abs(plan["before_nav"]) > 1e-9 and abs(pk["change"]) < MIN_TRADE * abs(plan["before_nav"]):
        out.append(f"  WARNING: below AlphaLab's 5% min trade on a {plan['before_nav']:.2f}% position - the page will not trade it")
    out.append("")
    out.append("  sector gross to set by hand (% of NAV):")
    caps_b = {c: v for c, v in plan["capitals_after"].items()}
    caps_b[plan["sector"]] = plan["capital_before"]
    for c, v in plan["capitals_after"].items():
        mark = "  <- changed" if abs(v - caps_b[c]) > 1e-9 else ""
        out.append(f"    {c:16s} {caps_b[c]:7.3f} -> {v:7.3f}{mark}")
    G, exact, whole = fixed_shares(plan["capitals_after"])
    out.append(f"    Pf Gross {G:.2f}%;  FIXED shares exact: " +
               ", ".join(f"{c} {exact[c]:.3f}" for c in exact))
    worst = max(abs(whole[c] - exact[c]) * G / 100 for c in exact)
    out.append(f"    (whole-number shares would be {whole}; worst sector off by {worst:.2f}% of NAV)")
    out.append("")
    out.append("  stock factor changes (sentiment / consensus gap):")
    for t, (s0, s1) in plan["new_scores"].items():
        cells = plan["stock_cells"].get(t, {})
        cs = ", ".join(f"{f} -> {v:g}" for f, v in cells.items()) or "no change"
        out.append(f"    {t:18s} final {s0:.4f} -> {s1:.4f}   {cs}")
    if plan["sector_cells"]:
        s0, s1 = plan["sector_score"]
        out.append(f"  sector factor changes: sector score {s0} -> {s1}: " +
                   ", ".join(f"{f} -> {v:g}" for f, v in plan["sector_cells"].items()))
    out.append("")
    out.append("  positions, % of NAV (only rows that move, plus the traded sector):")
    worst_other = 0.0
    for t in sorted(after, key=lambda t: (after[t][0], -after[t][1])):
        c, a = after[t]
        bb = before.get(t, (c, 0.0))[1]
        if c == plan["sector"] or abs(a - bb) > 0.005:
            out.append(f"    {c:14s} {t:18s} {bb:+7.2f} -> {a:+7.2f}  ({a - bb:+.2f})")
        if t != plan["ticker"]:
            worst_other = max(worst_other, abs(a - bb))
    out.append(f"  largest move on any OTHER name: {worst_other:.3f}% of NAV")
    out.append(f"  portfolio |net|/gross: {binfo['ratio'] * 100:.2f}% -> {ainfo['ratio'] * 100:.2f}% (cap {NET_CAP * 100:.0f}%)")
    if ainfo["cut"] is not None:
        out.append(f"  WARNING: over the cap - AlphaLab cuts {ainfo['cut']:.2f}% of NAV off the heavy side of the "
                   "same-leaning sectors (it stays in cash); other sectors' positions move. "
                   "Do not save without the PM's word.")
    return "\n".join(out)


def save_payload(plan, date, reason):
    comp = [{"ticker": t, "factor": f, "date": date, "value": v, "reason": reason}
            for t, cells in plan["stock_cells"].items() for f, v in cells.items()]
    sect = [{"factor": f, "date": date, "value": v, "reason": reason}
            for f, v in plan["sector_cells"].items()]
    return {"sector": plan["sector"], "company_cells": comp, "sector_cells": sect,
            "capital": plan.get("capitals_after", {})}


# ---------------------------------------------------------------- selftest
def selftest():
    ok = [0, 0]

    def check(name, cond):
        ok[0 if cond else 1] += 1
        print(("PASS " if cond else "FAIL ") + name)

    st = lambda *ss: [{"t": f"S{i}", "s": s} for i, s in enumerate(ss)]
    # the guide's three worked examples
    b = build_sector(st(3.8, 3.5, 3.4, 3.1, 2.9, 2.6, 2.4), net_from(3.5, 3))
    # the guide prints 32.7 / 14.7 / 7.7 (they sum to 55.1, so it rounds loosely);
    # the formula gives 32.65 and matched the live page on 2026-12-03 to the screen
    w = [b["weights"][f"S{i}"] for i in range(7)]
    check("guide two-sided example", all(abs(x - y) < 0.06 for x, y in
                                         zip(w, [32.7, 14.7, 7.7, 0, 0, -15.8, -29.2])))
    b = build_sector(st(4.2, 3.8, 3.5, 3.1, 2.9), 0)
    w = [round(b["weights"][f"S{i}"], 1) for i in range(5)]
    check("guide funding-short example", w == [30.6, 19.4, 0, 0, -50.0])
    b = build_sector(st(3.27, 3.14, 3.12, 3.02, 2.89, 2.64), 0)
    check("guide flat example", b["case"] == "flat")
    # the guide's examples build the same at a 0.8 gap, so these two carry the 0.7 (1.41.0):
    # funding short at 2.9, cut-off 3.6. 3.65 is in (out at 0.8); 3.55 is out
    b = build_sector(st(4.2, 3.65, 3.1, 2.9), 0)
    check("funding gap 0.7: a long at 3.65 over a 2.9 funding short is held", b["weights"]["S1"] > 0)
    b = build_sector(st(4.2, 3.55, 3.1, 2.9), 0)
    check("funding gap 0.7: a long at 3.55 is still cut", b["weights"]["S1"] == 0 and abs(b["weights"]["S0"] - 50) < 1e-9)
    b = build_sector(st(3.27, 3.0, 2.55), 0)
    check("funding gap 0.7: a short at 2.55 under a 3.27 funding long is held (flat at 0.8)",
          b["case"] == "funding" and b["weights"]["S2"] == -50)
    # net bands and the gate
    check("net bands", [net_from(x, 3) for x in (1.5, 1.6, 2.5, 2.51, 3.5, 4.49, 4.5)] == [-20, -10, -10, 0, 10, 10, 20])
    check("gate blocks a long lean on cheap-for-shorts valuation", net_from(3.7, 2.4) == 0)
    check("gate allows a long lean when valuation agrees", net_from(3.7, 4.0) == 10)
    check("no valuation -> 0", net_from(4.0, None) == 0)
    # the guide's cap example (1.41.0, heavy side down): three equal sectors +20, +10, +10.
    # x = 3.70 off the longs: 20 -> 18.15 and 18.33 -> 17.41; net 9.63 of gross 96.3
    c3 = {"a": 100 / 3, "b": 100 / 3, "c": 100 / 3}
    n3 = {"a": 20, "b": 10, "c": 10}
    f, x, r, sg = portfolio_cap(c3, n3)
    la, lb = c3["a"] * 0.6 * f["a"], c3["b"] * 0.55 * f["b"]
    check("portfolio cap: x = 3.70 off the longs", abs(x - 3.7037) < 1e-3 and sg == 1)
    check("portfolio cap: longs 20 -> 18.15 and 18.33 -> 17.41", abs(la - 18.148) < 5e-3 and abs(lb - 17.407) < 5e-3)
    lng = la + 2 * lb
    sht = c3["a"] * 0.4 + 2 * c3["b"] * 0.45
    check("portfolio cap: the book lands on 10% with gross 96.3",
          abs((lng - sht) / (lng + sht) - 0.10) < 1e-9 and abs(lng + sht - 96.296) < 5e-3)
    f, x, r, sg = portfolio_cap({"a": 50, "b": 50}, {"a": -20, "b": -10})
    check("portfolio cap, net short: the SHORTS are cut", sg == -1 and f["a"] < 1 and f["b"] < 1)
    f, x, r, sg = portfolio_cap({"a": 40, "b": 40, "c": 20}, {"a": 20, "b": 20, "c": -10})
    check("portfolio cap: a sector leaning the other way is untouched", f["c"] == 1.0 and f["a"] < 1)
    f, x, r, sg = portfolio_cap({"a": 1, "b": 1}, {"a": 10, "b": 0})
    check("under the cap is untouched (rejection of a needless cut)", x is None and f["a"] == 1.0)
    # positions(): the cut reaches only the heavy side's names; the old rule (rebuild at a
    # smaller net) would have GROWN the shorts
    two = lambda tag: [{"t": tag + "L", "s": 4.0}, {"t": tag + "S", "s": 2.0}]
    secs = {k_: {"stocks": two(k_), "net": n3[k_], "capital": c3[k_]} for k_ in c3}
    ps, inf = positions(secs)
    check("positions: longs cut, shorts as built",
          abs(ps["aL"][1] - 18.148) < 5e-3 and abs(ps["aS"][1] + c3["a"] * 0.4) < 1e-9
          and abs(ps["bL"][1] - 17.407) < 5e-3 and abs(inf["cut"] - 3.7037) < 1e-3)
    # band targets land inside their band
    for n in NETS:
        for cur in (1.0, 2.0, 2.75, 3.6, 4.8):
            check(f"band_target net {n:+d} from {cur}", net_from(band_target(n, cur), 3.0) == n)

    # a solver fixture shaped like IT LARGECAP on 2026-12-04
    def fixture(tcs_lev=(5, 5)):
        lev = lambda a, c: {"FLOW_PM_SENTIMENT": a, "EXP_CONSENSUS_GAP": c}
        stocks = [
            {"t": "TCS IN Equity", "s": 3.8072, "lev": lev(*tcs_lev)},
            {"t": "LTM IN Equity", "s": 3.4108, "lev": lev(5, 5)},
            {"t": "TECHM IN Equity", "s": 3.3332, "lev": lev(5, 5)},
            {"t": "WPRO IN Equity", "s": 2.7, "lev": lev(1, 1)},
            {"t": "HCLT IN Equity", "s": 2.1888, "lev": lev(1, 1)},
            {"t": "INFO IN Equity", "s": 2.0936, "lev": lev(1, 1)},
        ]
        it = {"code": "IT", "stocks": stocks, "capital": 100 / 7,
              "weights": {"FLOW_PM_SENTIMENT": 6.66, "EXP_CONSENSUS_GAP": 15},
              "sector_score": 2.75, "valuation": 4,
              "sector_weights": {"SECTOR_REVENUE_TREND": 25, "SECTOR_MARGIN_TREND": 25,
                                 "SECTOR_COMPETITION": 25, VAL: 25},
              "sector_values": {"SECTOR_REVENUE_TREND": 3, "SECTOR_MARGIN_TREND": 2,
                                "SECTOR_COMPETITION": 2, VAL: 4}}
        it["net"] = net_from(it["sector_score"], it["valuation"])
        pw = {"code": "PW", "capital": 100 / 7, "net": 10, "sector_score": 3.6, "valuation": 3,
              "stocks": [{"t": "NTPC IN Equity", "s": 3.61, "lev": {}}, {"t": "PWGR IN Equity", "s": 2.40, "lev": {}}],
              "weights": {}, "sector_weights": {}, "sector_values": {}}
        return {"IT": it, "PW": pw}

    sx = fixture()
    plan, bef, aft, bi, ai = solve(sx, "TCS", 1.0)
    check("TCS +1 rounds to the +10 step (+1.59)", plan["pick"]["net"] == 10 and abs(plan["pick"]["change"] - 1.5873) < 1e-3)
    check("TCS gets exactly the step", abs(aft["TCS IN Equity"][1] - bef["TCS IN Equity"][1] - plan["pick"]["change"]) < 0.005)
    others = max(abs(aft[t][1] - bef[t][1]) for t in aft if t != "TCS IN Equity")
    check(f"every other name held (worst {others:.4f}% NAV)", others < 0.005)
    check("TCS maxed on both levers is not touched", "TCS IN Equity" not in plan["stock_cells"])
    check("siblings move DOWN to make room", all(plan["new_scores"][t][1] < plan["new_scores"][t][0]
                                                    for t in ("LTM IN Equity", "TECHM IN Equity")))
    check("sector reaches net +10", net_from(plan["sector_score"][1], 4) == 10)
    check("only non-valuation sector factors move", VAL not in plan["sector_cells"])
    check("capital grows by the trade", abs(plan["capitals_after"]["IT"] - 100 / 7 - plan["pick"]["change"]) < 1e-9)
    check("lever values stay in 1..5", all(VMIN <= v <= VMAX for c in plan["stock_cells"].values() for v in c.values()))
    plan, *_ = solve(fixture(), "TCS", 0.5)
    check("TCS +0.5 rounds to nothing (nearest step is the current net)", abs(plan["pick"]["change"]) < 1e-9 and plan.get("note"))
    plan, bef, aft, *_ = solve(fixture(), "INFO", -2.0)
    check("INFO -2 (bigger short) steps the net down", plan["pick"]["net"] < 0 and plan["pick"]["change"] < 0)
    others = max(abs(aft[t][1] - bef[t][1]) for t in aft if t != "INFO IN Equity")
    check(f"INFO short: other names held (worst {others:.4f})", others < 0.005)
    try:
        solve(fixture(), "XYZ", 1)
        check("unknown ticker refused", False)
    except SystemExit:
        check("unknown ticker refused", True)
    # rejection: siblings already at the floor of their levers cannot make room
    fx = fixture()
    for x in fx["IT"]["stocks"]:
        if x["t"] in ("LTM IN Equity", "TECHM IN Equity"):
            x["lev"] = {"FLOW_PM_SENTIMENT": 1, "EXP_CONSENSUS_GAP": 1}
    try:
        solve(fx, "TCS", 1.0)
        check("levers at their limits refuse", False)
    except SystemExit:
        check("levers at their limits refuse", True)
    # whole-sector fit: a book with a near-neutral IT side and a flipped name
    fx = fixture()
    for x in fx["IT"]["stocks"]:          # give every name room on its levers
        x["lev"] = {"FLOW_PM_SENTIMENT": 3, "EXP_CONSENSUS_GAP": 3}
    fx["IT"]["weights"] = {"FLOW_PM_SENTIMENT": 25, "EXP_CONSENSUS_GAP": 35}
    book = {"TCS IN Equity": 1.0, "LTM IN Equity": 0.9, "TECHM IN Equity": 1.2,
            "WPRO IN Equity": -1.0, "HCLT IN Equity": -1.0, "INFO IN Equity": -1.1,
            "NTPC IN Equity": 1.0, "PWGR IN Equity": -0.82}
    plans, bef, aft, bi, ai, after = fit_book(fx, book)
    sc = 100 / sum(abs(v) for v in book.values())
    worst = max(abs(aft[t][1] - v) * sc for t, v in book.items())
    check(f"book fit: IT net rounds to 0 and every leg lands on the book (worst {worst:.3f} at 100% gross)",
          plans["IT"]["net"] == 0 and worst < 0.2)
    pit = {t: w for t, (c, w) in aft.items() if c == "IT"}
    li = sum(v for v in pit.values() if v > 0)
    lb = sum(v for v in book.values() if v > 0) - 1.0
    check("book fit: ratios inside the long side are exact",
          all(abs(pit[t] / li - book[t] / lb) < 2e-3 for t in ("TCS IN Equity", "LTM IN Equity", "TECHM IN Equity")))
    check("book fit: capital is the sector's book gross", abs(plans["IT"]["capital"] - 6.2) < 1e-9)
    check("book fit: levers stay in 1..5", all(VMIN <= v <= VMAX for pl in plans.values()
                                                for c in pl["stock_cells"].values() for v in c.values()))
    # a name sized to 0 goes neutral; a name the book shorts while the page longs it flips
    b2 = dict(book)
    b2.pop("LTM IN Equity")
    b2["TCS IN Equity"] = -0.5
    b2["INFO IN Equity"] = -0.6
    b2["TECHM IN Equity"] = 2.0
    plans, bef, aft, *_ = fit_book(fx, b2)
    ltm = dict((x["t"], x["s"]) for x in fit_book(fx, b2)[5]["IT"]["stocks"])["LTM IN Equity"]
    check(f"book fit: a leg not in the book is sized 0 (LTM score {ltm})",
          abs(aft["LTM IN Equity"][1]) < 1e-12 and SHORT_LINE <= ltm <= LONG_LINE)
    check("book fit: TCS flips to a short", aft["TCS IN Equity"][1] < 0)
    # rejections: one-sided targets, a leg the levers cannot reach, a blocked side.
    # fit_book reports a refused sector and leaves it as it is; the others still fit.
    pl = fit_book(fixture(), {"TCS IN Equity": 1.0, "NTPC IN Equity": 1.0, "PWGR IN Equity": -0.82})[0]
    check("one-sided sector refused, the other sector still fitted",
          "one-sided" in pl["IT"].get("error", "") and not pl["PW"].get("error"))
    # TCS at 5/5 on 6.66 + 15 of weight bottoms out at 2.94: it cannot reach the short pool
    pl = fit_book(fixture(), dict(book, **{"TCS IN Equity": -1.0}))[0]
    check("unreachable leg refused", "cannot take it below" in pl["IT"].get("error", ""))
    check("a refused sector writes nothing", not book_payload(pl, "2026-12-04", "x") or
          all(p_["sector"] != "IT" for p_ in book_payload(pl, "2026-12-04", "x")))
    # ... and with an events factor in the sector, that same leg gets there through it (Tata, 4-Dec)
    fx4 = fixture()
    fx4["IT"]["weights"]["CAT_EVENT_DRIVEN"] = 20
    for x in fx4["IT"]["stocks"]:
        x["lev"]["CAT_EVENT_DRIVEN"] = 5 if x["t"] == "TCS IN Equity" else 3
    pl, bef, aft, *_ = fit_book(fx4, dict(book, **{"TCS IN Equity": -1.0}))
    check("an unreachable leg is reached through CAT_EVENT_DRIVEN", not pl["IT"].get("error") and aft["TCS IN Equity"][1] < 0)
    check("... the extra lever moves on that leg only",
          pl["IT"]["extra"] == ["TCS IN Equity"] and
          all("CAT_EVENT_DRIVEN" not in c for t, c in pl["IT"]["stock_cells"].items() if t != "TCS IN Equity"))
    check("... and only after both levers are at their floor",
          pl["IT"]["stock_cells"]["TCS IN Equity"].get("FLOW_PM_SENTIMENT") == 1 and
          pl["IT"]["stock_cells"]["TCS IN Equity"].get("EXP_CONSENSUS_GAP") == 1)
    fx2 = fixture()
    for x in fx2["IT"]["stocks"]:
        x["lev"] = {"FLOW_PM_SENTIMENT": 3, "EXP_CONSENSUS_GAP": 3}
        if x["t"] == "TCS IN Equity":
            x["bl"] = True
    fx2["IT"]["weights"] = {"FLOW_PM_SENTIMENT": 25, "EXP_CONSENSUS_GAP": 35}
    pl = fit_book(fx2, book)[0]
    check("a leg blocked on its side refused", "blocks it" in pl["IT"].get("error", ""))
    fx3 = fixture()
    fx3["PW"]["net"] = 0
    pl = fit_book(fx3, {**book, "NTPC IN Equity": 1.05, "PWGR IN Equity": -0.95})[0]
    check("a tie in the net (+5.0%) keeps a current net of 0", pl["PW"]["net"] == 0 and abs(pl["PW"]["raw_net"] - 5) < 1e-9)
    fx3["PW"]["net"] = 10
    pl = fit_book(fx3, {**book, "NTPC IN Equity": 1.05, "PWGR IN Equity": -0.95})[0]
    check("... and a current net of +10", pl["PW"]["net"] == 10)
    check("JINDA resolves through ALIASES",
          find_ticker({"F": {"stocks": [{"t": "JINDALST IN Equity"}]}}, "JINDA") == ("F", "JINDALST IN Equity"))
    # verify_book: acceptance on a fitted sector, rejection of a lost save and a wrong expectation
    fx5 = {"IT": fixture()["IT"]}
    tg5 = {"TCS IN Equity": 2.0, "LTM IN Equity": 1.0, "TECHM IN Equity": 0.6,
           "WPRO IN Equity": -0.5, "HCLT IN Equity": -1.4, "INFO IN Equity": -1.5}
    pl5, _, aft5, _, _, after5 = fit_book(fx5, tg5)
    pay5 = book_payload(pl5, "2026-12-10", "")
    ex5 = book_expect(aft5, tg5, pl5)
    check("verify_book passes the sector it just fitted", verify_book(after5, tg5, pay5, ex5)[0])
    check("... and fails it against the UNSAVED scores", not verify_book(fx5, tg5, None, ex5)[0])
    bad5 = json.loads(json.dumps(pay5))
    bad5[0]["company_cells"][0]["value"] += 0.5
    check("... fails a saved cell that does not read back", not verify_book(after5, tg5, bad5, ex5)[0])
    okv, lines = verify_book(after5, dict(tg5, **{"TCS IN Equity": -2.0}))
    check("... without an expectation, fails a leg on the wrong side", not okv and any("WRONG SIDE" in x for x in lines))
    # RATIO_EVENTS: a NON_FERROUS long side whose ratios the consensus gap cannot reach
    nf = {"code": "NON_FERROUS", "capital": 100.0, "net": -10, "sector_score": 2.3625, "valuation": 3.45,
          "weights": {"EXP_CONSENSUS_GAP": 14.424, "CAT_EVENT_DRIVEN": 5.667},
          "sector_weights": {}, "sector_values": {},
          "stocks": [{"t": "HNDL IN Equity", "s": 3.4005, "lev": {"EXP_CONSENSUS_GAP": 1, "CAT_EVENT_DRIVEN": 4}},
                     {"t": "HZ IN Equity", "s": 3.3449, "lev": {"EXP_CONSENSUS_GAP": 5, "CAT_EVENT_DRIVEN": 5}},
                     {"t": "NACL IN Equity", "s": 2.6959, "lev": {"EXP_CONSENSUS_GAP": 2.7027, "CAT_EVENT_DRIVEN": 2}},
                     {"t": "VEDL IN Equity", "s": 2.6216, "lev": {"EXP_CONSENSUS_GAP": 1, "CAT_EVENT_DRIVEN": 2}}]}
    nft = {"HNDL IN Equity": 3.83, "HZ IN Equity": 2.97, "NACL IN Equity": -3.42, "VEDL IN Equity": -4.12}
    pl, _, aft, *_ = fit_book({"NON_FERROUS": nf}, nft)
    p_ = pl["NON_FERROUS"]
    # the RATIOS inside each side, not the sizes: the net's rounding (-5.1% -> -10) moves
    # every size in a one-sector fixture (a first draft tested sizes and failed on it)
    r_ = lambda d, a_, b_: d[a_] / d[b_]
    pg = {t: v[1] for t, v in aft.items()}
    check("NON_FERROUS ratios are reached through CAT_EVENT_DRIVEN", not p_.get("error") and
          abs(r_(pg, "HNDL IN Equity", "HZ IN Equity") / r_(nft, "HNDL IN Equity", "HZ IN Equity") - 1) < 1e-3 and
          abs(r_(pg, "VEDL IN Equity", "NACL IN Equity") / r_(nft, "VEDL IN Equity", "NACL IN Equity") - 1) < 1e-3)
    check("... the consensus gap is spent before events on every leg",
          all(c.get("EXP_CONSENSUS_GAP", nf_l["lev"]["EXP_CONSENSUS_GAP"]) in (VMIN, VMAX) or "CAT_EVENT_DRIVEN" not in c
              for nf_l in nf["stocks"] for c in [p_["stock_cells"].get(nf_l["t"], {})]))
    check("... and a NOTE names only legs whose events cell moved",
          all("CAT_EVENT_DRIVEN" in p_["stock_cells"][t] for t in p_["extra"]))
    nf2 = dict(nf, code="OTHER")
    check("... a sector not in RATIO_EVENTS still refuses", fit_book({"OTHER": nf2}, nft)[0]["OTHER"].get("error"))
    # no trades -> scores untouched (PM 2026-12-16)
    import sqlite3
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        db = os.path.join(td, "t.db")
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE book_positions (snap_date, root, contract, side, qty, mv_pct)")
        con.executemany("INSERT INTO book_positions VALUES (?,?,?,?,?,?)", [
            ("2026-12-01", "TCS IS Equity", "X6", "L", 5, .010), ("2026-12-01", "INFO IS Equity", "X6", "S", 7, -.012),
            # a price move on TCS, and INFO mid-roll with both contracts listed: neither is a trade
            ("2026-12-02", "TCS IS Equity", "Z6", "L", 5, .013), ("2026-12-02", "INFO IS Equity", "X6", "S", 7, -.011),
            ("2026-12-02", "INFO IS Equity", "Z6", "S", 7, -.011), ("2026-12-02", "TCS IS 12/29/26 C1 Equity", None, "L", 1, 0),
            ("2026-12-03", "TCS IS Equity", "Z6", "S", 5, -.013), ("2026-12-03", "INFO IS Equity", "Z6", "S", 7, -.011),
            ("2026-12-04", "TCS IS Equity", "Z6", "L", 5, .013)])
        con.commit()
        con.close()
        s1 = {"IT": fixture()["IT"]}
        tr = lambda snap, syn: sector_trades(s1, snap, syn, db)["IT"]
        check("price move + rollover + option = no trades", tr("2026-12-02", {"IT": "2026-12-01"}) == [])
        check("a flip at the same lots IS a trade",
              tr("2026-12-03", {"IT": "2026-12-02"}) == [("TCS IN Equity", 5.0, -5.0)])
        check("a closed leg IS a trade", tr("2026-12-04", {"IT": "2026-12-01"}) == [("INFO IN Equity", -7.0, 0.0)])
        check("no baseline, or one not stored: fitted", tr("2026-12-02", {}) is None and
              tr("2026-12-02", {"IT": "2026-11-01"}) is None)
    with tempfile.TemporaryDirectory() as td:
        st, gp = os.path.join(td, "acc.json"), os.path.join(td, "g.json")

        def guide(ver, **chg):
            files = {f: "line 3.3\n" for f in GUIDE_FILES}
            files["reference/weights.md"] = "w"
            files.update(chg)
            json.dump({"data": {"version": ver, "files": files}}, open(gp, "w", encoding="utf-8"))
            return gp
        check("a guide with no accepted baseline is not waved through", not check_guide(guide("1"), store=st))
        check("... --accept-guide stores it", check_guide(guide("1"), True, st))
        check("a new version with the same rules is accepted", check_guide(guide("2", **{"reference/weights.md": "x"}), store=st)
              and json.load(open(st))["version"] == "2")
        check("a changed construction rule is NOT accepted",
              not check_guide(guide("3", **{GUIDE_FILES[0]: "line 3.5\n"}), store=st) and json.load(open(st))["version"] == "2")
    plh, _, afth, bih, aih, sech = fit_book(fx5, tg5, hold={"IT"})
    check("a held sector plans no cells and saves nothing", plh["IT"]["held"] and book_payload(plh, "2026-12-10", "") == [])
    check("... its scores are untouched and it verifies", sech["IT"]["stocks"] == fx5["IT"]["stocks"] and
          verify_book(fx5, tg5, [], book_expect(afth, tg5, plh))[0])
    check("... and the report says so", "NO TRADES" in book_report(plh, {}, afth, bih, aih, tg5, [], "d", "s"))
    print(f"\n{ok[0]} passed, {ok[1]} failed")
    return ok[1] == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--state", help="folder of raw get_scores responses")
    ap.add_argument("--trade", nargs=2, metavar=("NAME", "PCT_NAV"))
    ap.add_argument("--reason", default=None, help="the PM's own words; otherwise the reason is saved blank")
    ap.add_argument("--positions", action="store_true", help="print today's positions from the state")
    ap.add_argument("--set-capital", help="'IT LARGECAP=15.873,POWER=14.286' after the PM set the page")
    ap.add_argument("--book", metavar="SNAP_DATE",
                    help="fit every sector to that stored IMS snapshot (e.g. 2026-12-03)")
    ap.add_argument("--all", action="store_true",
                    help="with --book: fit every sector, including those with no trades since the last sync")
    ap.add_argument("--refit", metavar="CODES",
                    help="with --book: fit these sectors even with no trades, e.g. CEMENT (the PM's word only)")
    ap.add_argument("--verify-book", metavar="SNAP_DATE",
                    help="after saving: check the re-read --state against that snapshot")
    ap.add_argument("--plan", help="with --verify-book: the plan_BOOK file that was saved "
                                   "(its expect_BOOK twin, written by --book, is read beside it)")
    ap.add_argument("--check-guide", metavar="FILE", help="the saved alphalab_guide response: exit 0 = usable, 2 = read the diff")
    ap.add_argument("--accept-guide", metavar="FILE", help="accept it after reading the diff --check-guide printed")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if a.check_guide or a.accept_guide:
        sys.exit(0 if check_guide(a.accept_guide or a.check_guide, bool(a.accept_guide)) else 2)
    if a.set_capital:
        caps = load_capitals()
        for part in a.set_capital.split(","):
            c, v = part.rsplit("=", 1)
            caps[c.strip()] = float(v)
        os.makedirs(os.path.dirname(CAPITAL_FILE), exist_ok=True)
        json.dump(caps, open(CAPITAL_FILE, "w", encoding="utf-8"), indent=1)
        print(f"capital saved: {caps}")
        return
    if not a.state:
        ap.error("--state is required")
    sectors = load_state(a.state, load_capitals())
    date = next(iter(sectors.values()))["date"]
    if a.positions:
        pos, info = positions(sectors)
        for t in sorted(pos, key=lambda t: (pos[t][0], -pos[t][1])):
            print(f"{pos[t][0]:16s} {t:22s} {pos[t][1]:+7.2f}")
        print(f"net/gross {info['ratio'] * 100:.2f}%  nets {info['nets']}")
        return
    if a.verify_book:
        targets, _ = book_targets(sectors, a.verify_book)
        pay = json.load(open(a.plan, encoding="utf-8")) if a.plan else None
        exp = None
        if a.plan:
            ep = a.plan.replace("plan_BOOK_", "expect_BOOK_")
            exp = json.load(open(ep, encoding="utf-8")) if os.path.exists(ep) else None
        ok, lines = verify_book(sectors, targets, pay, exp)
        print(f"/trade --verify-book {a.verify_book} (scores dated {date})")
        print("\n".join(lines))
        if ok and exp is not None:      # a refused sector is not in exp: its old baseline stays, so it is retried
            synced = load_synced()
            for code, sec in sectors.items():
                if any(x["t"] in exp for x in sec["stocks"]):
                    synced[code] = a.verify_book
            json.dump(synced, open(SYNCED_FILE, "w", encoding="utf-8"), indent=1)
            print(f"synced: {synced}")
        sys.exit(0 if ok else 1)
    if a.book:
        targets, opts = book_targets(sectors, a.book)
        synced = load_synced()
        trades = sector_trades(sectors, a.book, synced)
        hold = set() if a.all else {c for c, tr in trades.items() if tr == []}
        refit = {c.strip() for c in (a.refit or "").split(",") if c.strip()}
        if refit - set(sectors):
            ap.error(f"--refit: no such sector {sorted(refit - set(sectors))}; have {sorted(sectors)}")
        hold -= refit
        for c, tr in trades.items():
            print(f"  {c}: " + ("no baseline, fitted" if tr is None else f"no trades since {synced[c]}" if not tr else
                  f"trades since {synced[c]}: " + ", ".join(f"{t.split()[0]} {x:+g} -> {y:+g} lots" for t, x, y in tr)))
        plans, bef, aft, bi, ai, _ = fit_book(sectors, targets, hold)
        print(book_report(plans, bef, aft, bi, ai, targets, opts, date, a.book))
        # blank unless the PM gives one (PM 2026-12-04: "leave the reason blank"); an empty
        # string CLEARS the old reason on save, while leaving the key out keeps it
        reason = a.reason or ""
        path = os.path.join(a.state, "..", f"plan_BOOK_{a.book}.json")
        json.dump(book_payload(plans, date, reason), open(path, "w", encoding="utf-8"), indent=1)
        json.dump(book_expect(aft, targets, plans), open(path.replace("plan_BOOK_", "expect_BOOK_"), "w",
                                                  encoding="utf-8"), indent=1)
        print(f"\nsave payload: {os.path.normpath(path)}")
        return
    if a.trade:
        plan, bef, aft, bi, ai = solve(sectors, a.trade[0], float(a.trade[1]))
        print(report(plan, bef, aft, bi, ai, date))
        # blank unless the PM gives one (PM 2026-12-04: "leave the reason blank"); an empty
        # string CLEARS the old reason on save, while leaving the key out keeps it
        reason = a.reason or ""
        pay = save_payload(plan, date, reason)
        path = os.path.join(a.state, "..", f"plan_{plan['ticker'].split()[0]}.json")
        json.dump(pay, open(path, "w", encoding="utf-8"), indent=1)
        print(f"\nsave payload: {os.path.normpath(path)}")


if __name__ == "__main__":
    main()

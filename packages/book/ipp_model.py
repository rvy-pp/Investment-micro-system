"""A quarterly IPP model in Excel: capacity -> generation -> EBITDA per unit -> P&L -> cash -> EV/EBITDA.

PM, 2026-11-25: *"jsw energy agent: valuation table, model. Search downloads
for models."* `genco_model.py` drives a REGULATED generator off its regulated
equity, with fuel passed through. JSW Energy is mostly contracted, part
merchant and growing by commissioning: ~15GW operating and ~15GW under
construction at September 2026. What moves its earnings is how many MW are
running, how hard they run (PLF, which for hydro and wind is half the story
and wholly seasonal) and what each unit earns. So this builder has its own
driver, and any other IPP (Tata Power's generation book, Adani Power, NHPC
outside its regulated tariff) can reuse it.

THE DRIVER, PER BUCKET (thermal, hydro, renewables; a config may name more):

- Capacity. Operating MW are typed for reported quarters. Each fiscal year's
  ADDITION plan (yellow, on Inputs) is spread over its forecast quarters by
  the quarter weights, net of what is already reported, so a plan line never
  double-counts a commissioned MW. Average MW = (opening + closing) / 2.
- Generation = average MW x hours in the quarter x PLF. A reported quarter
  measures its PLF; a forecast takes the SAME QUARTER A YEAR EARLIER plus a
  drift (pp, yellow). Hydro runs at ~90% in Q2 and ~14% in Q4; wind at ~46%
  and ~16%. A trailing average would put the monsoon into the winter.
- EBITDA per unit (Rs/kWh, incl. the entity-level other income the company's
  segment table carries) and revenue per unit, on a basis the config names
  per bucket: `yoy` (the year-ago quarter: hydro, whose capacity charges make
  the per-unit figure seasonal) or `trailing4` (thermal and renewables, where
  the year-ago quarter carries a structure that has since changed - Utkal's
  move to long-term PPAs, an O2 one-off in Q4FY26). Plus a drift, yellow.
- Others (transmission, storage, green hydrogen, unallocated, eliminations)
  is the PLUG on reported quarters - reported revenue and EBITDA + other income
  less the three buckets - so the buckets always add back to the P&L. A
  forecast takes its trailing four quarters.

THERMAL, PLANT BY PLANT (a config's `plants`; PM, 2026-12-03: "Do both, but
show a final total"). A coal plant's PPA pays a capacity charge on
AVAILABILITY and passes fuel through; a regulated plant earns a return on its
equity. Neither moves with generation, so EBITDA per unit (the bucket rule)
made thermal EBITDA swing with any PLF it was given. Each plant now earns:

- contracted EBITDA = average MW x a contracted EBITDA per MW, measured as
  (reported EBITDA - merchant MU x merchant margin) / average MW. It can only
  be measured on a quarter whose merchant price is disclosed, or where the
  plant sold nothing merchant (Barmer, all long-term);
- merchant EBITDA = merchant MU x (merchant price - fuel cost per unit).
  Merchant MU = the plant's total less its long-term generation, both
  reported. The fuel cost per unit is the fleet's (consolidated fuel / thermal
  generation), carried; a plant's own is not reported.

Every base (PLF, merchant share, contracted per MW, revenue per unit) is the
mean of the reported quarters from the quarter the plant's current structure
starts (`plf_from`, `share_from`, `cpm_from`, typed on Inputs), at most the
last four. JSW: KSK's UP tariff cut from Q2FY27, Utkal's long-term PPAs from
Q1FY27. A plant under construction can `copy_from` a reported plant's bases.

RENEWABLES ADDED, BY TECHNOLOGY (a bucket's `additions`). The operating fleet
keeps its year-ago rules but is HELD at its last reported MW. Each fiscal
year's plan, net of the MW already reported, goes to the technology lines by
mix. Each line earns generation x its CONTRACT tariff x the fleet's margin
over the last four reported quarters. Its PLF is the company's reported PLF
for that technology a year earlier; hybrid is the mean of wind and solar. On
the old rule every new MW earned the fleet's EBITDA per unit (Rs3.10 in Q3),
legacy Rs4.25 group-captive contracts included, against new tariffs of
Rs2.79-3.96.

THE SEGMENT SHEET HAS THREE LAYERS (PM, 2026-12-03: "The capacity sheet is
too messy. Get the summary at the top, keep the PM view and each plant specs
lower"):
1. The SUMMARY. It lists every line's EBITDA (each plant, thermal, hydro, the
   renewables fleet, each technology added, the businesses, Others), the
   total the P&L reads, and a check row: the total less the P&L's EBITDA plus
   other income, zero in every quarter. Then capacity, generation and PLF by
   group, and the merchant price and margin.
2. The PM VIEW. Every override row on the sheet, in one block.
3. The DETAIL. One block per plant and line, each outlined so it can be
   collapsed with the +/- in the margin.
The summary rows are reserved first and filled once the blocks they read
exist. Every reader finds a row by its label, so moving rows changes nothing
for them; the selftest checks the order.

Consolidated: EBITDA = the buckets' EBITDA incl. other income, less
consolidated other income (trailing four quarters). Depreciation = average
operating MW x a rate per MW (the latest reported quarter's, carried, plus a
drift). Interest = opening gross debt x a rate (the P&L rate, after interest
capitalised on the construction book). Tax and the minority share are
constants measured on the latest half-year. EPS on the basic share count.

Cash: CFO = PAT + minority + depreciation (no working capital). Capex follows
the fiscal-year plan. GROSS DEBT IS THE PLUG: it rises by capex + dividends
- CFO - equity raised; cash holds at the last reported balance. For a
developer spending Rs20,000cr+ a year against Rs7,000cr of CFO that is the
honest shape: the funding gap shows up as debt, and so as interest. A cash
plug with a fixed debt share would let cash go negative and understate
interest. Debt, cash and net worth are typed at balance-sheet dates and the
roll resets to them.

Valuation is EV/EBITDA ONLY, in column B (PM, 2026-11-25: "remove the PE
column"; it was genco_model's P/E-in-B, EV/EBITDA-in-C layout for its first
day). The target multiple is the median of the houses' targets as EV/EBITDA
on the STREET EBITDA they valued (build.json consensus, case_brief's
denominator) and the case build's net debt, applied to the MODEL's EBITDA:
the house multiple, our earnings. `--rewrite-valuation <entity>` rewrites
that sheet in a LIVE workbook through Excel after a re-strike, and takes an
old workbook's Target_pe row off Inputs.

    python packages/book/ipp_model.py --config data/analysis/cases/jsw_energy/model_config.json \\
        --out data/analysis/cases/jsw_energy/JSW_Energy_model.xlsx --recalc
    python packages/book/ipp_model.py --selftest

BUSINESSES WITHOUT A PLANT (PM, 2026-12-03, Tata Power: "Instead of segments
like thermal, renewables ... get the plant wise plfs, margins, capacity etc,
then a net sum"). Half of Tata Power's EBITDA is not generation: Mumbai
transmission and distribution, the Delhi and Odisha discoms, solar EPC and
rooftop, the cell and module plant, and the eliminations between them. A
config may list them under `businesses`, each with its typed revenue and
EBITDA incl. other income, and one of three kinds:
- `regulated`: EBITDA = average regulated equity (typed; forecast grows at
  RE_growth a year) x a yield per quarter.
- `margin`: EBITDA = revenue x a margin.
- `flat`: EBITDA carried on its base (eliminations, small lines).
The ratio's base is `yoy` (the year-ago quarter), `trailing4` (the last four
quarters' EBITDA over their driver) or `fixed` (a typed constant, for a line
whose history carries one-offs: Delhi's FY26 regulatory true-ups). Revenue
takes its base (`rev_basis`) x (1 + Rev_growth). Every line has yellow
override rows. They join the plants and buckets in the FINAL TOTAL, so the
check row still reads zero. A config without `businesses` builds exactly as
before (selftested). `ebitda_basis: "incl_other_income"` adds a P&L row for
EBITDA incl. other income and values on it: the company's reported EBITDA,
which is what its entity table and the houses' forecasts add up to.

The workbook is built ONCE; after that it is the working surface (type the
new quarter into the blue rows, flip its status on Inputs). A rebuild
overwrites the PM's yellow cells, so `--out` refuses an existing file without
`--force`. Edits from chat go through `model_view.py --set`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import tempfile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import Outline

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from steel_model import (BLACK, BLUE, FIRST_COL, FMT, FONT, GREEN, HEAD, YELLOW,  # noqa: E402
                         Sheet, col, errors, fy_of, name, quarter_dates, quarters, recalc)
from genco_model import EV_HEAD, _rows, ev_inputs  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]

# consolidated lines every actual quarter must carry, Rs crore
LINES = ("sales", "fuel", "employee", "other_exp", "depreciation", "other_income", "interest", "jv_share",
         "exceptional", "pbt", "tax", "minority", "pat")
# reported only at balance-sheet dates: typed where known
SPARSE = ("capex", "gross_debt", "cash", "net_worth")
BASES = ("yoy", "trailing4")
BIZ_KINDS = ("regulated", "margin", "flat")
SEG = "Capacity & generation"


def crossfoot(cfg: dict, tol: float = 3.0) -> list[str]:
    """Every actual quarter must foot before anything is written: PBT from its
    components, PAT = PBT - tax - minority. A bucket table that does not cover
    the reported quarters, a capacity typed on a forecast quarter, weights that
    do not sum to one, or too little history for a year-ago PLF all refuse here,
    rather than becoming a plausible price."""
    c = cfg["consolidated"]
    errs = []
    acts = list(c.get("pat", {}))
    for k in LINES:
        if k not in c:
            errs.append(f"consolidated.{k}: missing")
        elif set(c[k]) != set(acts):
            errs.append(f"consolidated.{k}: quarters differ from pat")
    if errs:
        return errs
    qs = quarters(cfg["first_quarter"], cfg["last_quarter"])
    n_act = qs.index(cfg["actual_through"]) + 1
    want = qs[:n_act]
    if acts != want:
        errs.append(f"consolidated quarters {acts} are not {want[0]}..{want[-1]}")
    if n_act < 4:
        errs.append("fewer than four reported quarters: a forecast's year-ago PLF would not exist")
    for k in SPARSE:
        for q in (cfg.get("sparse") or {}).get(k, {}):
            if q not in acts:
                errs.append(f"sparse.{k}: {q} is not an actual quarter")
    for q in acts:
        pbt = (c["sales"][q] - c["fuel"][q] - c["employee"][q] - c["other_exp"][q] - c["depreciation"][q]
               + c["other_income"][q] - c["interest"][q] + c["jv_share"][q] + c["exceptional"][q])
        if abs(pbt - c["pbt"][q]) > tol:
            errs.append(f"{q}: PBT components {pbt:,.1f} vs reported {c['pbt'][q]:,.1f}")
        pat = c["pbt"][q] - c["tax"][q] - c["minority"][q]
        if abs(pat - c["pat"][q]) > tol:
            errs.append(f"{q}: PBT - tax - minority {pat:,.1f} vs PAT {c['pat'][q]:,.1f}")
    keys = [b["key"] for b in cfg["buckets"]]
    if len(set(keys)) != len(keys) or "others" in keys:
        errs.append(f"bucket keys must be unique and not 'others': {keys}")
    for b in cfg["buckets"]:
        for k in ("mw", "gen_mu", "revenue", "ebitda_oi"):
            if set(b.get(k, {})) != set(acts):
                errs.append(f"bucket {b['key']}.{k}: quarters are not the reported quarters")
        if b.get("unit_basis") not in BASES:
            errs.append(f"bucket {b['key']}.unit_basis: one of {BASES}, got {b.get('unit_basis')!r}")
        if b.get("rev_basis", b.get("unit_basis")) not in BASES:
            errs.append(f"bucket {b['key']}.rev_basis: one of {BASES}, got {b.get('rev_basis')!r}")
        for fy in b.get("plan_mw", {}):
            if not fy.startswith("FY"):
                errs.append(f"bucket {b['key']}.plan_mw: {fy!r} is not a fiscal year")
        ad = b.get("additions")
        if ad:
            techs = ad.get("techs") or []
            tk = [t.get("key") for t in techs]
            mix = sum(float((t.get("mix") or {}).get("value", 0)) for t in techs)
            if not techs or abs(mix - 1.0) > 1e-6:
                errs.append(f"bucket {b['key']}.additions: technology mixes must sum to 1.0, got {mix:.4f}")
            for j, t in enumerate(techs):
                if not isinstance((t.get("tariff") or {}).get("value"), (int, float)):
                    errs.append(f"addition {t.get('key')}: no contract tariff")
                if t.get("plf_from"):
                    if any(x not in tk[:j] for x in t["plf_from"]):
                        errs.append(f"addition {t['key']}.plf_from must name technologies listed before it")
                else:
                    hist = t.get("plf_hist") or {}
                    if [q for q in hist if q not in acts] or not set(acts[-4:]) <= set(hist):
                        errs.append(f"addition {t.get('key')}.plf_hist: needs every one of the last four reported "
                                    "quarters (a forecast reads the year-ago quarter) and nothing else")
    # thermal plants: a plant's lines cover every reported quarter; its long-term generation (where
    # disclosed) cannot exceed its total; a copied plant names one listed before it
    PL = cfg.get("plants") or []
    pk = [p.get("key") for p in PL]
    if PL:
        if len(set(pk + keys)) != len(pk + keys):
            errs.append(f"plant and bucket keys must be unique: {pk + keys}")
        for j, p in enumerate(PL):
            if p.get("copy_from"):
                if p["copy_from"] not in [x["key"] for x in PL[:j] if not x.get("copy_from")]:
                    errs.append(f"plant {p['key']}.copy_from must name a reported plant listed before it")
                continue
            for k in ("mw", "gen_mu", "revenue", "ebitda_oi"):
                if set(p.get(k, {})) != set(acts):
                    errs.append(f"plant {p['key']}.{k}: quarters are not the reported quarters")
            for q, v in (p.get("gen_lt_mu") or {}).items():
                if q not in acts:
                    errs.append(f"plant {p['key']}.gen_lt_mu: {q} is not a reported quarter")
                elif v > p["gen_mu"].get(q, 0) + tol:
                    errs.append(f"plant {p['key']} {q}: long-term generation {v:,.0f} exceeds total {p['gen_mu'][q]:,.0f}")
            for fld in ("plf_from", "share_from", "cpm_from"):
                if fld in p and p[fld].get("value") not in qs:
                    errs.append(f"plant {p['key']}.{fld}: {p[fld].get('value')!r} is not a model quarter")
        mer = cfg.get("merchant") or {}
        if not isinstance((mer.get("price_forecast") or {}).get("value"), (int, float)):
            errs.append("merchant.price_forecast: a number (Rs/kWh) is needed when there are plants")
        for q in (mer.get("price") or {}):
            if q not in acts:
                errs.append(f"merchant.price: {q} is not a reported quarter")
    # businesses without a plant: lines cover every reported quarter; kind, bases and constants are known
    BZ = cfg.get("businesses") or []
    zk = [z.get("key") for z in BZ]
    if BZ:
        if len(set(zk + keys + pk)) != len(zk + keys + pk) or "others" in zk:
            errs.append(f"business, plant and bucket keys must be unique and not 'others': {zk + keys + pk}")
        num_ = lambda e_: isinstance((e_ or {}).get("value"), (int, float))
        for z in BZ:
            k_ = z.get("key") or ""
            if not re.fullmatch(r"[a-z][a-z0-9_]*", k_):
                errs.append(f"business key {k_!r}: lowercase letters, digits and underscores (it names workbook cells)")
            kind = z.get("kind")
            if kind not in BIZ_KINDS:
                errs.append(f"business {k_}.kind: one of {BIZ_KINDS}, got {kind!r}")
                continue
            for f_ in ("revenue", "ebitda_oi") + (("reg_equity",) if kind == "regulated" else ()):
                if set(z.get(f_, {})) != set(acts):
                    errs.append(f"business {k_}.{f_}: quarters are not the reported quarters")
            ok_b = BASES if kind == "flat" else BASES + ("fixed",)
            if z.get("basis", "trailing4") not in ok_b:
                errs.append(f"business {k_}.basis: one of {ok_b}, got {z.get('basis')!r}")
            if z.get("basis") == "fixed" and not num_(z.get("ratio_fixed")):
                errs.append(f"business {k_}: basis 'fixed' needs ratio_fixed (a number, with its source)")
            if z.get("rev_basis", "yoy") not in BASES:
                errs.append(f"business {k_}.rev_basis: one of {BASES}, got {z.get('rev_basis')!r}")
            if not num_(z.get("rev_growth")):
                errs.append(f"business {k_}.rev_growth: a number is needed")
            if kind == "regulated" and not (num_(z.get("open_re")) and num_(z.get("re_growth"))):
                errs.append(f"business {k_}: a regulated line needs open_re and re_growth")
    if cfg.get("ebitda_basis") not in (None, "incl_other_income"):
        errs.append(f"ebitda_basis: 'incl_other_income' or absent, got {cfg.get('ebitda_basis')!r}")
    for k in ("weights_mw", "weights_capex"):
        w = cfg["plans"][k]["value"]
        if len(w) != 4 or abs(sum(w) - 1.0) > 1e-6:
            errs.append(f"plans.{k}: four weights summing to 1.0, got {w}")
    return errs


def build(cfg: dict, out: pathlib.Path, case: dict | None = None) -> dict:
    """`case` is the build.json the Valuation sheet takes its targets, basis
    and net debt from; default: the build.json beside `out`."""
    errs = crossfoot(cfg)
    if errs:
        raise SystemExit("config does not cross-foot:\n  " + "\n  ".join(errs))
    qs = quarters(cfg["first_quarter"], cfg["last_quarter"])
    n_act = qs.index(cfg["actual_through"]) + 1
    act = set(qs[:n_act])
    N = len(qs)
    last = col(N - 1)
    C, O, P = cfg["constants"], cfg["opening"], cfg["plans"]
    cs, sp = cfg["consolidated"], cfg.get("sparse") or {}
    BK = cfg["buckets"]
    PLANTS = cfg.get("plants") or []
    MER = cfg.get("merchant") or {}
    ADD_B = next((b for b in BK if b.get("additions")), None)
    ADD = ADD_B["additions"] if ADD_B else None
    BIZ = cfg.get("businesses") or []
    INCL_OI = cfg.get("ebitda_basis") == "incl_other_income"
    typed = lambda d: {q: d[q] for q in qs if q in act and q in d}
    wb = Workbook()
    wb.remove(wb.active)
    c_ = col

    def A(i):
        return f'Inputs!{col(i)}$6="A"'

    def rng(sheet, r):
        return f"'{sheet}'!$D${r}:${last}${r}"

    def prev4(sheet, r, i):
        return f"AVERAGE('{sheet}'!{col(max(0, i - 4))}{r}:{col(i - 1)}{r})"

    fyc = lambda i: f"Inputs!{col(i)}$5"

    # ---------------------------------------------------------------- README
    rd = wb.create_sheet("README")
    rd.column_dimensions["A"].width = 120
    for k, (txt, style) in enumerate(readme_lines(cfg, qs, n_act), start=1):
        c = rd.cell(k, 1, txt)
        c.font = Font(name=FONT, bold=style == "h", size=13 if style == "t" else 10)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if style == "yellow":
            c.fill = YELLOW

    # ---------------------------------------------------------------- Inputs
    inp = Sheet(wb, "Inputs", qs, f"{cfg['company']} - inputs and assumptions",
                "Blue = typed input. Black = formula. Green = link to another sheet. "
                "Yellow = key assumption or the PM's override. Rs crore unless stated.")
    ws = inp.ws
    inp.header(status_from_inputs=False)
    for i, q in enumerate(qs):
        ws.cell(6, FIRST_COL + i, "A" if q in act else "F").font = Font(name=FONT, bold=True, color="FFFF00")
    ws.cell(6, 3, "<- flip F to A").font = Font(name=FONT, size=8, color="FFFFFF")
    ws.cell(7, 1, "Quarter index").font = Font(name=FONT, size=9, color="595959")
    for i in range(N):
        ws.cell(7, FIRST_COL + i, i + 1).font = Font(name=FONT, size=9, color="595959")
    name(wb, "Qrow", f"Inputs!$D$4:${last}$4")
    name(wb, "FYrow", f"Inputs!$D$5:${last}$5")
    name(wb, "Status", f"Inputs!$D$6:${last}$6")
    name(wb, "Qidx", f"Inputs!$D$7:${last}$7")
    inp.r = 8
    inp.row("Basis of the actuals", "", {q: cfg["basis"].get(q) for q in qs if q in act}, fmt="cr")
    for i in range(N):
        cell = ws.cell(8, FIRST_COL + i)
        cell.font = Font(name=FONT, size=7, color=BLUE)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[8].height = 60
    r_qstart = inp.row("Quarter start", "date", {q: dt.date.fromisoformat(quarter_dates(q)[0]) for q in qs}, fmt="date")
    r_qend = inp.row("Quarter end", "date", {q: dt.date.fromisoformat(quarter_dates(q)[1]) for q in qs}, fmt="date")
    r_hours = inp.row("Hours in the quarter", "h",
                      lambda i, q, r: f"=({c_(i)}{r_qend}-{c_(i)}{r_qstart}+1)*24", fmt="t", kind="local")
    H = lambda i: f"Inputs!{c_(i)}${r_hours}"

    inp.section("Company constants (A label, B unit, C value, D source)")

    def const(key, label, entry, fmt, yellow=False):
        r = inp.r
        ws.cell(r, 1, label).font = Font(name=FONT)
        ws.cell(r, 2, entry.get("unit", "")).font = Font(name=FONT, size=9, color="595959")
        c = ws.cell(r, 3, entry["value"])
        c.font = Font(name=FONT, color=BLUE)
        if fmt:
            c.number_format = FMT[fmt]
        if yellow:
            c.fill = YELLOW
        ws.cell(r, 4, entry.get("source", "")).font = Font(name=FONT, size=8, italic=True, color="595959")
        name(wb, key, f"Inputs!$C${r}")
        inp.r += 1

    const("Shares_mn", "Shares outstanding (basic)", C["shares_mn"], "mn")
    const("CMP", "Current market price", C["cmp"], "rs")
    const("CMP_date", "Price date", C["cmp_date"], None)
    const("Tax_rate", "Effective tax rate on PBT", C["tax_rate"], "pct", yellow=True)
    const("Int_rate", "Interest rate on opening gross debt (P&L, after capitalised interest)", C["int_rate"], "pct", yellow=True)
    const("MI_share", "Minority share of profit after tax", C["mi_share"], "pct", yellow=True)
    const("DPS", "Dividend per share, paid in Q2 (Rs)", C["dps"], "rs", yellow=True)
    const("Dep_drift", "Depreciation-rate drift per quarter (Rs cr per MW per year)", C["dep_drift"], "w", yellow=True)
    # No Target_pe since 2026-11-25: the Valuation sheet is EV/EBITDA only (PM:
    # "remove the PE column"). A config's constants.target_pe is ignored.
    for b in BK:
        k = b["key"].capitalize()
        const(f"PLF_drift_{k}", f"{b['label']}: PLF drift on the year-ago quarter (pp)", b["plf_drift"], "pct", yellow=True)
        const(f"Unit_drift_{k}", f"{b['label']}: EBITDA-per-unit drift on its basis (Rs/kWh)", b["unit_drift"], "rs", yellow=True)
    if BIZ:
        inp.section("Businesses without a plant (networks, discoms, EPC, manufacturing, eliminations): revenue "
                    "growth on its base, the EBITDA ratio and the growth of regulated equity")
        zero = {"value": 0.0, "unit": "", "source": "zero until there is a view"}
        for z in BIZ:
            k = z["key"].capitalize()
            const(f"Rev_growth_{k}", f"{z['label']}: revenue growth on its base ({z.get('rev_basis', 'yoy')})",
                  z["rev_growth"], "pct", yellow=True)
            if z["kind"] != "flat":
                what = ("EBITDA incl. other income / average regulated equity, per quarter" if z["kind"] == "regulated"
                        else "EBITDA incl. other income / revenue")
                if z.get("basis") == "fixed":
                    const(f"Ratio_{k}", f"{z['label']}: {what}, forecast quarters", z["ratio_fixed"], "pct", yellow=True)
                const(f"Ratio_drift_{k}", f"{z['label']}: drift on {what}", z.get("ratio_drift") or zero, "pct",
                      yellow=True)
            if z["kind"] == "regulated":
                const(f"RE_growth_{k}", f"{z['label']}: regulated-equity growth a year, forecast quarters",
                      z["re_growth"], "pct", yellow=True)
    if PLANTS:
        inp.section("Thermal plants: the first quarter each base is measured from (where the plant's current "
                    "structure starts; the base is the mean of the reported quarters from there, at most the last four)")
        for p in PLANTS:
            if p.get("copy_from"):
                continue
            k = p["key"].capitalize()
            for fld, nm, what in (("plf_from", "From_PLF_", "PLF"), ("share_from", "From_Share_", "merchant share"),
                                  ("cpm_from", "From_CPM_", "contracted EBITDA per MW")):
                e = p.get(fld) or {"value": qs[0], "source": "no break: the last four reported quarters"}
                const(f"{nm}{k}", f"{p['label']}: {what} measured from", {**e, "unit": "quarter"}, None, yellow=True)
        inp.section("Merchant power")
        const("Merch_price", "Merchant price, forecast quarters (Rs/kWh)", MER["price_forecast"], "rs", yellow=True)
    if ADD:
        inp.section(f"{ADD_B['label']} added from here: each technology's share of the MW still to add, and the "
                    "contract tariff it earns")
        for t in ADD["techs"]:
            T = t["key"].capitalize()
            const(f"Mix_{T}", f"{t['label']}: share of the MW still to add", t["mix"], "pct", yellow=True)
            const(f"Tariff_{T}", f"{t['label']}: contract tariff (Rs/kWh)", t["tariff"], "rs", yellow=True)

    inp.section(f"Opening balance sheet, {O['as_of']} (before the first quarter)")
    const("Open_debt", "Gross debt", O["gross_debt"], "cr")
    const("Open_cash", "Cash, bank and liquid investments (the company's net-debt basis)", O["cash"], "cr")
    const("Open_NW", "Net worth attributable to owners", O["net_worth"], "cr")
    for p in PLANTS:
        const(f"Open_MW_{p['key'].capitalize()}", f"{p['label']}: operating capacity (MW)", p["open_mw"], "t")
    for b in BK:
        const(f"Open_MW_{b['key'].capitalize()}", f"{b['label']}: operating capacity (MW)", b["open_mw"], "t")
    for z in BIZ:
        if z["kind"] == "regulated":
            const(f"Open_RE_{z['key'].capitalize()}", f"{z['label']}: regulated equity", z["open_re"], "cr")

    def plan(title, entries, nm_years, nm_vals, fmt="cr"):
        inp.section(title)
        first = inp.r
        for fy, e in entries.items():
            ws.cell(inp.r, 1, fy).font = Font(name=FONT)
            c = ws.cell(inp.r, 3, e["value"])
            c.font = Font(name=FONT, color=BLUE)
            c.fill = YELLOW
            c.number_format = FMT[fmt]
            ws.cell(inp.r, 4, e["source"]).font = Font(name=FONT, size=8, italic=True, color="595959")
            inp.r += 1
        name(wb, nm_years, f"Inputs!$A${first}:$A${inp.r - 1}")
        name(wb, nm_vals, f"Inputs!$C${first}:$C${inp.r - 1}")

    for p in PLANTS:
        if p.get("plan_mw"):
            k = p["key"].capitalize()
            plan(f"{p['label']}: capacity ADDED per fiscal year (MW)", p["plan_mw"], f"MWYears_{k}", f"MWPlan_{k}", "t")
    for b in BK:
        k = b["key"].capitalize()
        plan(f"{b['label']}: capacity ADDED per fiscal year (MW) - the driver"
             + (" (all of it lands on the technology lines; the operating fleet is held)" if b.get("additions") else ""),
             b["plan_mw"], f"MWYears_{k}", f"MWPlan_{k}", "t")
    plan("Capex plan, group (Rs crore per fiscal year)", P["capex"], "CapexYears", "CapexPlan")
    plan("Equity raised, forecast quarters only (Rs crore per fiscal year)", P["equity"], "EqYears", "EqPlan")

    inp.section("Quarter shapes: share of a year's plan in each quarter")
    wmw, wcpx = P["weights_mw"]["value"], P["weights_capex"]["value"]
    qn = lambda q: int(q[1]) - 1
    r_wmw = inp.row("Capacity-addition weight by quarter", "share", {q: wmw[qn(q)] for q in qs}, fmt="pct",
                    fill=lambda i, q: True)
    r_wcpx = inp.row("Capex and equity weight by quarter", "share", {q: wcpx[qn(q)] for q in qs}, fmt="pct",
                     fill=lambda i, q: True)
    inp.r += 1
    for lab, src in (("Capacity weight", P["weights_mw"]["source"]), ("Capex weight", P["weights_capex"]["source"])):
        ws.cell(inp.r, 1, f"{lab}: {src}").font = Font(name=FONT, size=8, italic=True, color="595959")
        inp.r += 1

    # ---------------------------------------------------------------- Capacity & generation
    # THREE LAYERS, top to bottom (PM, 2026-12-03: "The capacity sheet is too messy. Get the summary at
    # the top, keep the PM view and each plant specs lower"): the SUMMARY (every line's EBITDA and the
    # total the P&L reads, then capacity, generation and PLF by group); the PM VIEW (every override on the
    # sheet, in one place); then the DETAIL, one outlined block per plant and line, collapsible with the
    # +/- in the margin. The summary rows are reserved first and filled once the blocks below exist.
    SG = Sheet(wb, SEG, qs, f"{cfg['company']} - capacity, generation and EBITDA",
               "SUMMARY at the top; your overrides in the PM VIEW below it; each plant's and line's detail lower down "
               "(collapse a block with the +/- in the left margin). Thermal plants: contracted EBITDA per MW (paid on "
               "availability) + merchant MU x margin over fuel. Hydro and the renewables fleet: average MW x hours x the "
               "year-ago PLF x EBITDA per unit. Renewables added: generation x contract tariff x margin. MW, MU (million "
               "kWh), Rs/kWh, Rs crore.")
    SG.header()
    ws_ = SG.ws
    ws_.sheet_properties.outlinePr = Outline(summaryBelow=False, summaryRight=True)
    refs, refs_label, TR = {}, {}, {}
    F = lambda i, q: q not in act
    TECHS = ADD["techs"] if ADD else []

    def base(meas_row, from_name):
        """The mean of a measured row over the reported quarters from the plant's `from` quarter, at most the
        last four. SUMIFS/COUNTIFS on the MEASURED row, never the model row: a SUMIFS over its own row is a
        circular reference even when the criteria exclude the cell. COUNTIFS counts numbers only (a blank
        "where not disclosed" is text), so an undisclosed quarter drops out instead of reading as zero."""
        lo = f'MAX(MATCH({from_name},Qrow,0),COUNTIF(Status,"A")-3)'
        n = f'COUNTIFS(Status,"A",Qidx,">="&{lo},{rng(SEG, meas_row)},">-1E+99")'
        s = f'SUMIFS({rng(SEG, meas_row)},Status,"A",Qidx,">="&{lo})'
        return f"IF({n}=0,0,{s}/{n})"

    def slot(label, unit, fmt="cr", bold=False):
        """A summary row: label now, formulas once the blocks it reads exist."""
        return SG.row(label, unit, lambda i, q, r: None, fmt=fmt, bold=bold)

    def fill(rr, fn, fmt="cr", bold=False):
        for i, q in enumerate(qs):
            f = fn(i)
            c = ws_.cell(rr, FIRST_COL + i, f)
            c.font = Font(name=FONT, color=GREEN if "!" in f else BLACK, bold=bold)
            c.number_format = FMT[fmt]

    def outline(first, last):
        if last >= first:
            ws_.row_dimensions.group(first, last, outline_level=1, hidden=False)

    # ================================================================ 1. SUMMARY
    SG.section("SUMMARY - EBITDA incl. other income by line (Rs crore); each line is built in its block lower down")
    s_e = {}
    for p in PLANTS:
        s_e[("p", p["key"])] = slot(f"   {p['label']}", "Rs cr")
    if PLANTS:
        s_e["th"] = slot("Thermal", "Rs cr", bold=True)
        s_e["th_me"] = slot("   of which merchant (blank where the price was not disclosed)", "Rs cr")
    for b in BK:
        if b.get("additions"):
            s_e[("b", b["key"])] = slot(f"   {b['label']}, operating fleet", "Rs cr")
            for t in TECHS:
                s_e[("t", t["key"])] = slot(f"   {t['label']} added from here", "Rs cr")
            s_e["re"] = slot(b["label"], "Rs cr", bold=True)
        else:
            s_e[("b", b["key"])] = slot(b["label"], "Rs cr", bold=True)
    zgroups = []
    for z in BIZ:                                     # businesses without a plant (Tata Power), grouped as named
        g = z.get("group")
        if not g:
            s_e[("z", z["key"])] = slot(z["label"], "Rs cr", bold=True)
        elif g not in zgroups:
            zgroups.append(g)
            for x in [x for x in BIZ if x.get("group") == g]:
                s_e[("z", x["key"])] = slot(f"   {x['label']}", "Rs cr")
            s_e[("g", g)] = slot(g, "Rs cr", bold=True)
    s_e["oe"] = slot("Others", "Rs cr", bold=True)
    r_te = slot("TOTAL: EBITDA incl. other income", "Rs cr", bold=True)
    r_tchk = slot("Check: TOTAL less the P&L's EBITDA + other income (zero in every quarter)", "Rs cr")
    SG.section("SUMMARY - capacity, generation and PLF by line")
    groups = (["Thermal"] if PLANTS else []) + [b["label"] for b in BK]
    s_g = {g: (slot(f"Capacity, closing (MW) - {g}", "MW", "t"), slot(f"Net generation (MU) - {g}", "MU", "t"),
               slot(f"PLF - {g}", "%", "pct")) for g in groups}
    if PLANTS:
        s_mg = slot("Merchant generation (MU) - Thermal (blank where a plant did not disclose it)", "MU", "t")
        s_mp = slot("Merchant price (Rs/kWh) - from the merchant block", "Rs/kWh", "rs")
        s_mm = slot("Merchant margin over fuel (Rs/kWh) - from the merchant block", "Rs/kWh", "rs")
    r_tmw = slot("Operating capacity, closing", "MW", "t", bold=True)
    r_tavg = slot("Operating capacity, average", "MW", "t")
    r_tgen = slot("Net generation", "MU", "t", bold=True)
    r_trev = slot("Revenue", "Rs cr", bold=True)

    # ================================================================ 2. PM VIEW
    SG.section("PM VIEW - your overrides (yellow; blank = the model's own number). Each feeds its block lower down; "
               "capacity plans, Merch_price, mixes, tariffs and each plant's From_ quarters are on Inputs")
    ov = {}
    if PLANTS:
        ov["mp"] = SG.row("Merchant price override", "Rs/kWh", {}, fmt="rs", fill=F)
        ov["fu"] = SG.row("Fuel cost per unit override", "Rs/kWh", {}, fmt="rs", fill=F)
    for p in PLANTS:
        lab, po = p["label"], p.get("plf_override")
        ov[(p["key"], "plf")] = SG.row(f"{lab}: PLF override", "%", {q: po["value"] for q in qs if q not in act} if po else {},
                                       fmt="pct", fill=F, comment=(po or {}).get("source"))
        ov[(p["key"], "sh")] = SG.row(f"{lab}: merchant share override", "%", {}, fmt="pct", fill=F)
        ov[(p["key"], "cpm")] = SG.row(f"{lab}: contracted EBITDA per MW override", "Rs cr/MW", {}, fmt="w", fill=F)
    for b in BK:
        ov[(b["key"], "plf")] = SG.row(f"{b['label']}: PLF override", "%", {}, fmt="pct", fill=F)
        ov[(b["key"], "eu")] = SG.row(f"{b['label']}: EBITDA per unit override", "Rs/kWh", {}, fmt="rs", fill=F)
    for t in TECHS:
        ov[(t["key"], "plf")] = SG.row(f"{t['label']} added: PLF override", "%", {}, fmt="pct", fill=F)
    for z in BIZ:
        lab = z["label"]
        ov[(z["key"], "rev")] = SG.row(f"{lab}: revenue override", "Rs cr", {}, fill=F)
        if z["kind"] != "flat":
            ov[(z["key"], "ratio")] = SG.row(
                f"{lab}: " + ("yield on regulated equity override (per quarter)" if z["kind"] == "regulated"
                              else "EBITDA margin override"), "%", {}, fmt="pct", fill=F)
        ov[(z["key"], "e")] = SG.row(f"{lab}: EBITDA incl. other income override", "Rs cr", {}, fill=F)
    r_orev_ov = SG.row("Others: revenue override", "Rs cr", {}, fill=F)
    r_oe_ov = SG.row("Others: EBITDA incl. other income override", "Rs cr", {}, fill=F)

    # ================================================================ 3. DETAIL
    SG.section("DETAIL - each plant and line, built from what the company reports (collapse a block with the +/- "
               "in the left margin)")

    def capacity(lab, k, r_mw_t, planned, hold=False, hold_why=""):
        """MW added / opening / closing / average. A held line adds nothing on a forecast quarter."""
        # a separate reported row, so the model row's SUMIFS never ranges over itself (a circular
        # reference in Excel even when the criteria exclude the cell; genco_model's finding)
        r_add_t = SG.row(f"{lab}: MW added, reported", "MW",
                         lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_mw_t}-"
                         + (f"Open_MW_{k}" if i == 0 else f"{c_(i - 1)}{r_mw_t}") + ',"")', fmt="t", kind="local")

        def add(i, q, r):
            if hold or not planned:
                return f"=IF({A(i)},{c_(i)}{r_add_t},0)"
            plan_cell = f"IFERROR(INDEX(MWPlan_{k},MATCH({fyc(i)},MWYears_{k},0)),0)"
            done = f'SUMIFS({rng(SEG, r_add_t)},FYrow,{fyc(i)},Status,"A")'
            wsum = f'SUMIFS({rng("Inputs", r_wmw)},FYrow,{fyc(i)},Status,"F")'
            return f"=IF({A(i)},{c_(i)}{r_add_t},IF({wsum}=0,0,({plan_cell}-{done})*Inputs!{c_(i)}{r_wmw}/{wsum}))"

        r_add = SG.row(f"{lab}: MW added", "MW", add, fmt="t",
                       comment=(hold_why if hold else
                                "Forecast = (the fiscal year's plan on Inputs - the MW already reported that year) x this "
                                "quarter's weight / the weights of the year's forecast quarters." if planned else
                                "No plan on Inputs: nothing is added on a forecast quarter."))
        r_open = SG.row(f"{lab}: operating capacity, opening", "MW",
                        lambda i, q, r: f"=Open_MW_{k}" if i == 0 else f"={c_(i - 1)}{r + 1}", fmt="t")
        r_mw = SG.row(f"{lab}: operating capacity, closing", "MW",
                      lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_mw_t},{c_(i)}{r_open}+{c_(i)}{r_add})", fmt="t", bold=True)
        r_avg = SG.row(f"{lab}: operating capacity, average", "MW",
                       lambda i, q, r: f"=({c_(i)}{r_open}+{c_(i)}{r_mw})/2", fmt="t")
        return r_add_t, r_mw, r_avg

    # ---- merchant power: the price, the fuel it burns, the margin between them
    if PLANTS:
        SG.section("Merchant power (thermal short-term sales): price, fuel cost per unit and the margin between them")
        g0 = SG.r
        r_mp_t = SG.row("Merchant price, reported (blank where not disclosed)", "Rs/kWh",
                        {q: e["value"] for q, e in (MER.get("price") or {}).items() if q in act}, fmt="rs",
                        comment="; ".join(f"{q}: {e.get('source', '')}" for q, e in (MER.get("price") or {}).items()))
        r_tfu_m = SG.row("Thermal fuel cost per unit, measured: consolidated fuel / thermal generation", "Rs/kWh",
                         lambda i, q, r: None, fmt="rs")                       # filled once the P&L rows exist
        r_mp = SG.row("Merchant price", "Rs/kWh",
                      lambda i, q, r: f'=IF({A(i)},IF(ISNUMBER({c_(i)}{r_mp_t}),{c_(i)}{r_mp_t},""),'
                                      f"IF(ISNUMBER({c_(i)}{ov['mp']}),{c_(i)}{ov['mp']},Merch_price))", fmt="rs", fill=F,
                      comment="Reported quarter: the disclosed realisation, blank where none was disclosed. Forecast: "
                              "Merch_price on Inputs, unless the PM view's override carries a number.")
        r_fu = SG.row("Fuel cost per unit", "Rs/kWh",
                      lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_tfu_m},IF(ISNUMBER({c_(i)}{ov['fu']}),{c_(i)}{ov['fu']},"
                                      f'INDEX({rng(SEG, r_tfu_m)},COUNTIF(Status,"A"))))', fmt="rs",
                      comment="Forecast: the latest reported quarter's, carried. The fleet average stands in for each "
                              "plant's own, which the company does not report: it understates an imported-coal plant's "
                              "cost (Ratnagiri) and so overstates that plant's merchant margin.")
        r_mm = SG.row("Merchant margin over fuel", "Rs/kWh",
                      lambda i, q, r: f'=IF(ISNUMBER({c_(i)}{r_mp}),{c_(i)}{r_mp}-{c_(i)}{r_fu},"")', fmt="rs", bold=True)
        outline(g0, SG.r - 1)

    # ---- thermal, plant by plant
    for p in PLANTS:
        k = p["key"].capitalize()
        lab = p["label"]
        src = p.get("copy_from")
        S = refs[src] if src else None
        z = {q: 0 for q in qs if q in act}
        lt = p["gen_mu"] if p.get("all_long_term") else (p.get("gen_lt_mu") or {})
        o_plf, o_sh, o_cpm = ov[(p["key"], "plf")], ov[(p["key"], "sh")], ov[(p["key"], "cpm")]
        SG.section(f"{lab} - plant detail" + (f" ({p['note']})" if p.get("note") else ""))
        g0 = SG.r
        r_mw_t = SG.row(f"{lab}: operating capacity, reported (closing)", "MW", z if src else typed(p["mw"]), fmt="t")
        r_gen_t = SG.row(f"{lab}: net generation, reported", "MU", z if src else typed(p["gen_mu"]), fmt="t")
        r_lt_t = SG.row(f"{lab}: long-term (PPA) generation, reported"
                        + (" (all of it: no merchant sales)" if p.get("all_long_term") else " (blank where not disclosed)"),
                        "MU", z if src else typed(lt), fmt="t")
        r_rev_t = SG.row(f"{lab}: revenue, reported", "Rs cr", z if src else typed(p["revenue"]))
        r_e_t = SG.row(f"{lab}: EBITDA incl. other income, reported", "Rs cr", z if src else typed(p["ebitda_oi"]))
        r_add_t, r_mw, r_avg = capacity(lab, k, r_mw_t, bool(p.get("plan_mw")))
        r_plf_m = SG.row(f"{lab}: PLF, measured", "%",
                         lambda i, q, r: f'=IF(AND({A(i)},{c_(i)}{r_avg}>0),{c_(i)}{r_gen_t}*1000/({c_(i)}{r_avg}*{H(i)}),"")',
                         fmt="pct")
        r_mg_m = SG.row(f"{lab}: merchant generation, measured (total less long-term)", "MU",
                        lambda i, q, r: f'=IF(AND({A(i)},ISNUMBER({c_(i)}{r_lt_t})),{c_(i)}{r_gen_t}-{c_(i)}{r_lt_t},"")',
                        fmt="t")
        r_sh_m = SG.row(f"{lab}: merchant share of generation, measured", "%",
                        lambda i, q, r: f'=IF(AND(ISNUMBER({c_(i)}{r_mg_m}),{c_(i)}{r_gen_t}>0),'
                                        f'{c_(i)}{r_mg_m}/{c_(i)}{r_gen_t},"")', fmt="pct")
        r_ok = SG.row(f"{lab}: split measurable (1 = merchant volume known, and no merchant or its price known)", "1/0",
                      lambda i, q, r: f"=IF(ISNUMBER({c_(i)}{r_mg_m}),IF({c_(i)}{r_mg_m}=0,1,"
                                      f"IF(ISNUMBER({c_(i)}{r_mm}),1,0)),0)", fmt="t")
        r_cpm_m = SG.row(f"{lab}: contracted EBITDA per MW, measured", "Rs cr/MW",
                         lambda i, q, r: f"=IF(AND({c_(i)}{r_ok}=1,{c_(i)}{r_avg}>0),({c_(i)}{r_e_t}-"
                                         f'IF({c_(i)}{r_mg_m}=0,0,{c_(i)}{r_mg_m}*{c_(i)}{r_mm}/10))/{c_(i)}{r_avg},"")',
                         fmt="w", comment="(EBITDA incl. other income - merchant MU x merchant margin) / average MW, per "
                                          "quarter. Measurable only where the merchant price is disclosed, or the plant "
                                          "sold nothing merchant.")
        r_ru_m = SG.row(f"{lab}: revenue per unit, measured", "Rs/kWh",
                        lambda i, q, r: f'=IF(AND({A(i)},{c_(i)}{r_gen_t}>0),{c_(i)}{r_rev_t}*10/{c_(i)}{r_gen_t},"")',
                        fmt="rs")

        def fc(i, meas, frm, o, skey):
            b_ = f"{c_(i)}{S[skey]}" if src else base(meas, f"{frm}{k}")
            return f"IF(ISNUMBER({c_(i)}{o}),{c_(i)}{o},{b_})" if o else b_

        why_src = f" Forecast: {refs_label[src]}'s, quarter for quarter ({p.get('copy_why', '')})." if src else ""
        r_plf = SG.row(f"{lab}: PLF", "%",
                       lambda i, q, r: f"=IF({A(i)},IF(ISNUMBER({c_(i)}{r_plf_m}),{c_(i)}{r_plf_m},0),"
                                       f"{fc(i, r_plf_m, 'From_PLF_', o_plf, 'plf')})", fmt="pct",
                       comment="Reported: net generation / (average MW x hours). Forecast: the mean of the measured "
                               "quarters from From_PLF on Inputs, unless the PM view overrides it." + why_src)
        r_gen = SG.row(f"{lab}: net generation", "MU",
                       lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_gen_t},{c_(i)}{r_avg}*{H(i)}*{c_(i)}{r_plf}/1000)",
                       fmt="t", bold=True)
        r_sh = SG.row(f"{lab}: merchant share of generation", "%",
                      lambda i, q, r: f'=IF({A(i)},IF(ISNUMBER({c_(i)}{r_sh_m}),{c_(i)}{r_sh_m},""),'
                                      f"{fc(i, r_sh_m, 'From_Share_', o_sh, 'sh')})", fmt="pct")
        r_mg = SG.row(f"{lab}: merchant generation", "MU",
                      lambda i, q, r: f'=IF({A(i)},IF(ISNUMBER({c_(i)}{r_mg_m}),{c_(i)}{r_mg_m},""),'
                                      f"{c_(i)}{r_gen}*{c_(i)}{r_sh})", fmt="t")
        r_cpm = SG.row(f"{lab}: contracted EBITDA per MW (paid on availability)", "Rs cr/MW",
                       lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_cpm_m},{fc(i, r_cpm_m, 'From_CPM_', o_cpm, 'cpm')})",
                       fmt="w",
                       comment="Per quarter. A capacity charge (or a regulated return) is earned on availability, so "
                               "generation does not move it; only the merchant slice moves with output." + why_src)
        r_ce = SG.row(f"{lab}: contracted EBITDA", "Rs cr",
                      lambda i, q, r: f"=IF({A(i)},IF({c_(i)}{r_ok}=1,{c_(i)}{r_e_t}-IF({c_(i)}{r_mg_m}=0,0,"
                                      f'{c_(i)}{r_mg_m}*{c_(i)}{r_mm}/10),""),{c_(i)}{r_avg}*{c_(i)}{r_cpm})')
        r_me = SG.row(f"{lab}: merchant EBITDA", "Rs cr",
                      lambda i, q, r: f"=IF({A(i)},IF({c_(i)}{r_ok}=1,IF({c_(i)}{r_mg_m}=0,0,"
                                      f'{c_(i)}{r_mg_m}*{c_(i)}{r_mm}/10),""),{c_(i)}{r_mg}*{c_(i)}{r_mm}/10)',
                      comment="Merchant MU x (merchant price - fuel cost per unit). Blank on a reported quarter whose "
                              "merchant price was not disclosed: the plant's EBITDA is reported whole there.")
        r_ru = SG.row(f"{lab}: revenue per unit", "Rs/kWh",
                      lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_ru_m},{fc(i, r_ru_m, 'From_Share_', None, 'ru')})", fmt="rs")
        r_rev = SG.row(f"{lab}: revenue", "Rs cr",
                       lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_rev_t},{c_(i)}{r_gen}*{c_(i)}{r_ru}/10)")
        r_e = SG.row(f"{lab}: EBITDA incl. other income", "Rs cr",
                     lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_e_t},{c_(i)}{r_ce}+{c_(i)}{r_me})", bold=True)
        SG.row(f"{lab}: EBITDA per unit", "Rs/kWh",
               lambda i, q, r: f"=IF({c_(i)}{r_gen}=0,0,{c_(i)}{r_e}*10/{c_(i)}{r_gen})", fmt="rs")
        outline(g0, SG.r - 1)
        refs[p["key"]] = {"mw": r_mw, "avg": r_avg, "gen": r_gen, "rev": r_rev, "e": r_e, "me": r_me, "mg": r_mg,
                          "plf": r_plf, "sh": r_sh, "cpm": r_cpm, "ru": r_ru, "label": lab}
        refs_label[p["key"]] = lab

    if PLANTS:
        SG.section("Thermal - all plants")
        g0 = SG.r
        pk = [p["key"] for p in PLANTS]
        psum = lambda key: (lambda i, q, r: "=" + "+".join(f"N({c_(i)}{refs[x][key]})" for x in pk))
        r_th_mw = SG.row("Thermal: operating capacity, closing", "MW", psum("mw"), fmt="t", bold=True)
        r_th_avg = SG.row("Thermal: operating capacity, average", "MW", psum("avg"), fmt="t")
        r_th_gen = SG.row("Thermal: net generation", "MU", psum("gen"), fmt="t", bold=True)
        cnt = lambda key, i: ",".join(f"{c_(i)}{refs[x][key]}" for x in pk)
        r_th_mg = SG.row("Thermal: merchant generation (blank where a plant did not disclose it)", "MU",
                         lambda i, q, r: f'=IF(COUNT({cnt("mg", i)})={len(pk)},SUM({cnt("mg", i)}),"")', fmt="t")
        r_th_rev = SG.row("Thermal: revenue", "Rs cr", psum("rev"))
        r_th_e = SG.row("Thermal: EBITDA incl. other income", "Rs cr", psum("e"), bold=True)
        r_th_me = SG.row("Thermal: of which merchant EBITDA (blank where the price was not disclosed)", "Rs cr",
                         lambda i, q, r: f'=IF(COUNT({cnt("me", i)})={len(pk)},SUM({cnt("me", i)}),"")')
        outline(g0, SG.r - 1)

    for b in BK:
        k = b["key"].capitalize()
        lab = b["label"]
        hold = bool(b.get("additions"))
        r_plf_ov, r_eu_ov = ov[(b["key"], "plf")], ov[(b["key"], "eu")]
        SG.section(f"{lab} - detail" + (" (the operating fleet: held at its last reported MW; what is added from here "
                                        "is on the technology blocks below)" if hold else ""))
        g0 = SG.r
        r_mw_t = SG.row(f"{lab}: operating capacity, reported (closing)", "MW", typed(b["mw"]), fmt="t")
        r_gen_t = SG.row(f"{lab}: net generation, reported", "MU", typed(b["gen_mu"]), fmt="t")
        r_rev_t = SG.row(f"{lab}: revenue, reported", "Rs cr", typed(b["revenue"]))
        r_e_t = SG.row(f"{lab}: EBITDA incl. other income, reported", "Rs cr", typed(b["ebitda_oi"]))
        r_add_t, r_mw, r_avg = capacity(
            lab, k, r_mw_t, True, hold=hold,
            hold_why="Held at the last reported MW on a forecast quarter: the plan on Inputs lands on the technology "
                     "blocks below, each at its own contract tariff.")

        def plf(i, q, r, rg=r_gen_t, ra=r_avg, ov_=r_plf_ov, k=k):
            meas = f"IF({c_(i)}{ra}=0,0,{c_(i)}{rg}*1000/({c_(i)}{ra}*{H(i)}))"
            base_ = f"{c_(i - 4)}{r}" if i >= 4 else "0"
            return f"=IF({A(i)},{meas},IF(ISNUMBER({c_(i)}{ov_}),{c_(i)}{ov_},{base_}+PLF_drift_{k}))"

        r_plf = SG.row(f"{lab}: PLF", "%", plf, fmt="pct",
                       comment="Reported quarter: net generation / (average MW x hours). Forecast: the SAME QUARTER A "
                               "YEAR EARLIER plus the drift on Inputs, unless the PM view overrides it.")
        r_gen = SG.row(f"{lab}: net generation", "MU",
                       lambda i, q, r, rg=r_gen_t, ra=r_avg, rp=r_plf: f"=IF({A(i)},{c_(i)}{rg},{c_(i)}{ra}*{H(i)}*{c_(i)}{rp}/1000)",
                       fmt="t", bold=True)
        # EBITDA per unit and revenue per unit may sit on different bases: renewables'
        # EBITDA per unit is seasonal (solar-heavy Q4 earns more a unit than windy Q2),
        # while one quarter's revenue per unit can carry a one-off (O2, Q4FY26: Rs5.39/kWh
        # on low-margin revenue) that the year-ago rule would repeat a year later.
        ubasis, rbasis = b["unit_basis"], b.get("rev_basis", b["unit_basis"])

        def per_unit(i, q, r, num, rgen, drift=None, ov_=None, basis=None):
            meas = f"IF({c_(i)}{rgen}=0,0,{c_(i)}{num}*10/{c_(i)}{rgen})"
            if basis == "yoy":
                base_ = f"{c_(i - 4)}{r}" if i >= 4 else "0"
            else:
                base_ = prev4(SEG, r, i) if i else "0"
            fc_ = base_ + (f"+{drift}" if drift else "")
            if ov_:
                fc_ = f"IF(ISNUMBER({c_(i)}{ov_}),{c_(i)}{ov_},{fc_})"
            return f"=IF({A(i)},{meas},{fc_})"

        r_ru = SG.row(f"{lab}: revenue per unit", "Rs/kWh",
                      lambda i, q, r, rr=r_rev_t, rg=r_gen_t, bs=rbasis: per_unit(i, q, r, rr, rg, basis=bs), fmt="rs",
                      comment=f"Reported quarter: revenue x 10 / generation. Forecast basis: {rbasis}"
                              + (f" ({b['rev_why']})." if b.get("rev_why") else "."))
        r_eu = SG.row(f"{lab}: EBITDA per unit (incl. other income)", "Rs/kWh",
                      lambda i, q, r, re=r_e_t, rg=r_gen_t, k=k, o=r_eu_ov, bs=ubasis:
                      per_unit(i, q, r, re, rg, f"Unit_drift_{k}", o, basis=bs),
                      fmt="rs",
                      comment=f"Reported quarter: EBITDA incl. other income x 10 / generation. Forecast basis: {ubasis} "
                              f"({b.get('unit_why', '')}), plus the drift on Inputs, unless the PM view overrides it.")
        r_rev = SG.row(f"{lab}: revenue", "Rs cr",
                       lambda i, q, r, rr=r_rev_t, rg=r_gen, ru=r_ru: f"=IF({A(i)},{c_(i)}{rr},{c_(i)}{rg}*{c_(i)}{ru}/10)")
        r_e = SG.row(f"{lab}: EBITDA incl. other income", "Rs cr",
                     lambda i, q, r, re=r_e_t, rg=r_gen, ru=r_eu: f"=IF({A(i)},{c_(i)}{re},{c_(i)}{rg}*{c_(i)}{ru}/10)",
                     bold=True)
        SG.row(f"{lab}: EBITDA margin", "%",
               lambda i, q, r, re=r_e, rr=r_rev: f"=IF({c_(i)}{rr}=0,0,{c_(i)}{re}/{c_(i)}{rr})", fmt="pct")
        outline(g0, SG.r - 1)
        refs[b["key"]] = {"mw": r_mw, "avg": r_avg, "gen": r_gen, "rev": r_rev, "e": r_e, "plf": r_plf,
                          "add_t": r_add_t, "rev_t": r_rev_t, "e_t": r_e_t,
                          "label": lab + (", operating fleet" if hold else "")}
        refs_label[b["key"]] = lab

    # ---- renewables added from here, by technology, each at its contract tariff
    TECH = []
    if ADD:
        RB, K = refs[ADD_B["key"]], ADD_B["key"].capitalize()
        RL = ADD_B["label"]
        SG.section(f"{RL} added from here, by technology: generation x contract tariff x margin")
        g0 = SG.r
        r_marg = SG.row(f"{RL}: EBITDA incl. other income / revenue, last four reported quarters", "%",
                        lambda i, q, r: (f'=IF(SUMIFS({rng(SEG, RB["rev_t"])},Status,"A",Qidx,">="&(COUNTIF(Status,"A")-3))=0,0,'
                                         f'SUMIFS({rng(SEG, RB["e_t"])},Status,"A",Qidx,">="&(COUNTIF(Status,"A")-3))/'
                                         f'SUMIFS({rng(SEG, RB["rev_t"])},Status,"A",Qidx,">="&(COUNTIF(Status,"A")-3)))'),
                        fmt="pct", comment=ADD.get("margin_why", "The operating fleet's own margin, applied to the "
                                                                 "tariff revenue of what is added."))
        outline(g0, SG.r - 1)
        for t in TECHS:
            T = t["key"].capitalize()
            tl = f"{t['label']} added"
            r_pov = ov[(t["key"], "plf")]
            SG.section(f"{tl} - detail" + (f" ({t['note']})" if t.get("note") else ""))
            g0 = SG.r
            hist = t.get("plf_hist") or {}
            r_pt = (SG.row(f"{t['label']}: the company's reported PLF (its whole {t['label'].lower()} fleet)", "%",
                           {q: e for q, e in hist.items() if q in act}, fmt="pct", comment=t.get("plf_source"))
                    if hist else None)

            def tadd(i, q, r, T=T):
                plan_cell = f"IFERROR(INDEX(MWPlan_{K},MATCH({fyc(i)},MWYears_{K},0)),0)"
                done = f'SUMIFS({rng(SEG, RB["add_t"])},FYrow,{fyc(i)},Status,"A")'
                wsum = f'SUMIFS({rng("Inputs", r_wmw)},FYrow,{fyc(i)},Status,"F")'
                return (f"=IF({A(i)},0,IF({wsum}=0,0,MAX(0,{plan_cell}-{done})*Mix_{T}"
                        f"*Inputs!{c_(i)}{r_wmw}/{wsum}))")

            r_ta = SG.row(f"{tl}: MW added", "MW", tadd, fmt="t",
                          comment=f"(The fiscal year's {RL.lower()} plan on Inputs - the MW reported that year) x Mix_{T} "
                                  "x this quarter's weight / the weights of the year's forecast quarters.")
            r_to = SG.row(f"{tl}: operating capacity, opening", "MW",
                          lambda i, q, r: "=0" if i == 0 else f"={c_(i - 1)}{r + 1}", fmt="t")
            r_tm = SG.row(f"{tl}: operating capacity, closing", "MW",
                          lambda i, q, r: f"={c_(i)}{r_to}+{c_(i)}{r_ta}", fmt="t", bold=True)
            r_tv = SG.row(f"{tl}: operating capacity, average", "MW",
                          lambda i, q, r: f"=({c_(i)}{r_to}+{c_(i)}{r_tm})/2", fmt="t")
            if t.get("plf_from"):
                parts = lambda i, t=t: ",".join(f"{c_(i)}{TR[x]['plf']}" for x in t["plf_from"])
                tplf = lambda i, q, r, parts=parts, r_pov=r_pov: (f"=IF(ISNUMBER({c_(i)}{r_pov}),{c_(i)}{r_pov},"
                                                                   f"AVERAGE({parts(i)}))")
                pcom = t.get("plf_why", "The mean of the component technologies' PLFs, same quarter.")
            else:
                tplf = lambda i, q, r, r_pt=r_pt, r_pov=r_pov: (
                    f'=IF({A(i)},{c_(i)}{r_pt},IF(ISNUMBER({c_(i)}{r_pov}),{c_(i)}{r_pov},'
                    + (f"{c_(i - 4)}{r}" if i >= 4 else "0") + "))")
                pcom = ("Reported quarter: the company's PLF for its whole fleet of this technology. Forecast: the "
                        "SAME QUARTER A YEAR EARLIER, unless the PM view overrides it.")
            r_tp = SG.row(f"{tl}: PLF", "%", tplf, fmt="pct", comment=pcom)
            r_tg = SG.row(f"{tl}: net generation", "MU",
                          lambda i, q, r: f"={c_(i)}{r_tv}*{H(i)}*N({c_(i)}{r_tp})/1000", fmt="t", bold=True)
            r_tr = SG.row(f"{tl}: revenue at Tariff_{T}", "Rs cr", lambda i, q, r: f"={c_(i)}{r_tg}*Tariff_{T}/10")
            r_te_ = SG.row(f"{tl}: EBITDA incl. other income", "Rs cr",
                           lambda i, q, r: f"={c_(i)}{r_tr}*{c_(i)}{r_marg}", bold=True)
            outline(g0, SG.r - 1)
            TR[t["key"]] = {"mw": r_tm, "avg": r_tv, "gen": r_tg, "rev": r_tr, "e": r_te_, "plf": r_tp, "label": tl}
            TECH.append(t["key"])
        SG.section(f"{RL} - the operating fleet plus what is added")
        g0 = SG.r
        rk = [ADD_B["key"]]
        rsum = lambda key: (lambda i, q, r: "=" + "+".join([f"{c_(i)}{refs[x][key]}" for x in rk]
                                                          + [f"{c_(i)}{TR[x][key]}" for x in TECH]))
        # labels distinct from the fleet's own rows: every reader here finds a row by its label
        r_re_mw = SG.row(f"{RL} in total: operating capacity, closing", "MW", rsum("mw"), fmt="t", bold=True)
        r_re_avg = SG.row(f"{RL} in total: operating capacity, average", "MW", rsum("avg"), fmt="t")
        r_re_gen = SG.row(f"{RL} in total: net generation", "MU", rsum("gen"), fmt="t", bold=True)
        r_re_e = SG.row(f"{RL} in total: EBITDA incl. other income", "Rs cr", rsum("e"), bold=True)
        outline(g0, SG.r - 1)

    # ---- businesses without a plant (2026-12-03, Tata Power): networks and discoms on regulated equity,
    # EPC and manufacturing on a margin, eliminations carried flat. Each adds a revenue and an EBITDA line
    # to the final total. The ratio row sits directly above its EBITDA row and reads it as r + 1.
    BR = {}
    for z in BIZ:
        k, lab, kind = z["key"].capitalize(), z["label"], z["kind"]
        basis, rbasis = z.get("basis", "trailing4"), z.get("rev_basis", "yoy")
        z_rv_ov, z_ra_ov, z_e_ov = ov[(z["key"], "rev")], ov.get((z["key"], "ratio")), ov[(z["key"], "e")]
        SG.section(f"{lab} - detail" + (f" ({z['note']})" if z.get("note") else ""))
        g0 = SG.r
        z_rev_t = SG.row(f"{lab}: revenue, reported", "Rs cr", typed(z["revenue"]))
        z_e_t = SG.row(f"{lab}: EBITDA incl. other income, reported", "Rs cr", typed(z["ebitda_oi"]))
        z_re_t = (SG.row(f"{lab}: regulated equity, reported (closing)", "Rs cr", typed(z["reg_equity"]))
                  if kind == "regulated" else None)

        def zrev(i, q, r, rt=z_rev_t, ov_=z_rv_ov, k=k, bs=rbasis):
            base_ = (f"{c_(i - 4)}{r}" if i >= 4 else "0") if bs == "yoy" else (prev4(SEG, r, i) if i else "0")
            return f"=IF({A(i)},{c_(i)}{rt},IF(ISNUMBER({c_(i)}{ov_}),{c_(i)}{ov_},({base_})*(1+Rev_growth_{k})))"

        how = "the same quarter a year earlier" if rbasis == "yoy" else "the mean of the previous four quarters"
        z_rev = SG.row(f"{lab}: revenue", "Rs cr", zrev,
                       comment=f"Forecast: {how} x (1 + Rev_growth_{k}), unless the PM view overrides it.")
        drv = z_rev
        if kind == "regulated":
            z_re = SG.row(f"{lab}: regulated equity, closing", "Rs cr",
                          lambda i, q, r, rt=z_re_t, k=k: f"=IF({A(i)},{c_(i)}{rt},"
                          + (f"Open_RE_{k}" if i == 0 else f"{c_(i - 1)}{r}") + f"*(1+RE_growth_{k}/4))", bold=True,
                          comment=f"Forecast: the previous quarter x (1 + RE_growth_{k} / 4).")
            drv = SG.row(f"{lab}: regulated equity, average", "Rs cr",
                         lambda i, q, r, re_=z_re, k=k: "=(" + (f"Open_RE_{k}" if i == 0 else f"{c_(i - 1)}{re_}")
                         + f"+{c_(i)}{re_})/2")
        if kind != "flat":
            def zratio(i, q, r, et=z_e_t, dv=drv, ov_=z_ra_ov, k=k, bs=basis):
                meas = f"IF({c_(i)}{dv}=0,0,{c_(i)}{et}/{c_(i)}{dv})"
                if bs == "fixed":
                    base_ = f"Ratio_{k}"
                elif bs == "yoy":
                    base_ = f"{c_(i - 4)}{r}" if i >= 4 else "0"
                else:                       # the last four quarters' EBITDA (the row below) over their driver
                    lo, hi = c_(max(0, i - 4)), c_(i - 1)
                    base_ = (f"IF(SUM({lo}{dv}:{hi}{dv})=0,0,SUM({lo}{r + 1}:{hi}{r + 1})/SUM({lo}{dv}:{hi}{dv}))"
                             if i else "0")
                return f"=IF({A(i)},{meas},IF(ISNUMBER({c_(i)}{ov_}),{c_(i)}{ov_},{base_}+Ratio_drift_{k}))"

            SG.row(f"{lab}: " + ("yield on average regulated equity (per quarter)" if kind == "regulated"
                                 else "EBITDA margin (incl. other income)"), "%", zratio, fmt="pct",
                   comment=f"Reported quarter: measured. Forecast basis: {basis}, plus Ratio_drift_{k}, unless the "
                           "PM view overrides it." + (f" {z['basis_why']}" if z.get("basis_why") else ""))

        def zebit(i, q, r, et=z_e_t, ov_=z_e_ov, dv=drv, kind=kind, bs=basis):
            if kind == "flat":
                fc_ = (f"{c_(i - 4)}{r}" if i >= 4 else "0") if bs == "yoy" else (prev4(SEG, r, i) if i else "0")
            else:
                fc_ = f"{c_(i)}{dv}*{c_(i)}{r - 1}"
            return f"=IF({A(i)},{c_(i)}{et},IF(ISNUMBER({c_(i)}{ov_}),{c_(i)}{ov_},{fc_}))"

        z_e = SG.row(f"{lab}: EBITDA incl. other income", "Rs cr", zebit, bold=True,
                     comment=("Forecast: carried on its base (" + basis + "), unless overridden." if kind == "flat" else
                              "Forecast: " + ("average regulated equity" if kind == "regulated" else "revenue")
                              + " x the ratio in the row above, unless the PM view overrides it."))
        outline(g0, SG.r - 1)
        BR[z["key"]] = {"rev": z_rev, "e": z_e, "label": lab}
        refs_label[z["key"]] = lab

    # Others: the plug on reported quarters, filled once the P&L rows exist
    SG.section(cfg.get("others_label", "Others (transmission, storage, green hydrogen, unallocated, eliminations)")
               + " - detail")
    g0 = SG.r
    r_orev = SG.row("Others: revenue (reported quarter: the plug to reported revenue)", "Rs cr", lambda i, q, r: None)
    r_oe = SG.row("Others: EBITDA incl. other income (reported quarter: the plug)", "Rs cr", lambda i, q, r: None, bold=True)
    outline(g0, SG.r - 1)

    # ================================================================ the summary, now its sources exist
    units = ([refs[p["key"]] for p in PLANTS] + [refs[b["key"]] for b in BK] + [TR[x] for x in TECH]
             + [BR[z["key"]] for z in BIZ])
    # a business has revenue and EBITDA but no MW or generation: it joins only the sums it has a row for
    tsum = lambda key: (lambda i: "=" + "+".join(f"N({c_(i)}{u[key]})" for u in units if key in u))
    link = lambda rr: (lambda i: f"={c_(i)}{rr}")
    bold_keys = {"th", "re", "oe"} | {("b", b["key"]) for b in BK if not b.get("additions")} | \
        {("z", z["key"]) for z in BIZ if not z.get("group")} | {("g", g) for g in zgroups}
    plain = {"th": r_th_e if PLANTS else None, "th_me": r_th_me if PLANTS else None,
             "re": r_re_e if ADD else None, "oe": r_oe}
    for key, rr in s_e.items():
        if not isinstance(key, tuple):
            fill(rr, link(plain[key]), bold=key in bold_keys)
        elif key[0] == "g":                           # a group of businesses: the sum of its members
            mem = [z["key"] for z in BIZ if z.get("group") == key[1]]
            fill(rr, lambda i, mem=mem: "=" + "+".join(f"{c_(i)}{BR[x]['e']}" for x in mem), bold=True)
        else:
            src_row = (refs[key[1]]["e"] if key[0] in ("p", "b") else TR[key[1]]["e"] if key[0] == "t"
                       else BR[key[1]]["e"])
            fill(rr, link(src_row), bold=key in bold_keys)
    fill(r_te, lambda i: tsum("e")(i) + f"+{c_(i)}{r_oe}", bold=True)
    gsrc = {}
    if PLANTS:
        gsrc["Thermal"] = (r_th_mw, r_th_gen, r_th_avg)
    for b in BK:
        gsrc[b["label"]] = (r_re_mw, r_re_gen, r_re_avg) if b.get("additions") else \
            (refs[b["key"]]["mw"], refs[b["key"]]["gen"], refs[b["key"]]["avg"])
    for g, (rmw, rgen, rplf) in s_g.items():
        smw, sgen, savg = gsrc[g]
        fill(rmw, link(smw), "t")
        fill(rgen, link(sgen), "t")
        fill(rplf, lambda i, sgen=sgen, savg=savg: f"=IF({c_(i)}{savg}=0,0,{c_(i)}{sgen}*1000/({c_(i)}{savg}*{H(i)}))",
             "pct")
    if PLANTS:
        fill(s_mg, link(r_th_mg), "t")
        fill(s_mp, link(r_mp), "rs")
        fill(s_mm, link(r_mm), "rs")
    fill(r_tmw, tsum("mw"), "t", bold=True)
    fill(r_tavg, tsum("avg"), "t")
    fill(r_tgen, tsum("gen"), "t", bold=True)
    fill(r_trev, lambda i: tsum("rev")(i) + f"+{c_(i)}{r_orev}", bold=True)
    SEGR = lambda r, i: f"'{SEG}'!{c_(i)}{r}"

    # ---------------------------------------------------------------- P&L
    PL = Sheet(wb, "P&L", qs, f"{cfg['company']} - consolidated P&L",
               "Reported rows typed; model rows read them while the status is A. EBITDA = the buckets' EBITDA incl. "
               "other income less other income. Rs crore.")
    PL.header()
    PL.section("Reported (typed)")
    r_sales_t = PL.row("Revenue from operations, reported", "Rs cr", typed(cs["sales"]))
    r_fuel_t = PL.row("Fuel and purchased power, reported", "Rs cr", typed(cs["fuel"]))
    r_emp_t = PL.row("Employee cost, reported", "Rs cr", typed(cs["employee"]))
    r_oth_t = PL.row("Other expenses, reported", "Rs cr", typed(cs["other_exp"]))
    r_dep_t = PL.row("Depreciation, reported", "Rs cr", typed(cs["depreciation"]))
    r_oi_t = PL.row("Other income, reported", "Rs cr", typed(cs["other_income"]))
    r_int_t = PL.row("Finance cost, reported", "Rs cr", typed(cs["interest"]))
    r_jv_t = PL.row("Share of associates and JVs, reported", "Rs cr", typed(cs["jv_share"]))
    r_xo_t = PL.row("Exceptional items, reported (pre-tax)", "Rs cr", typed(cs["exceptional"]))
    r_tax_t = PL.row("Tax, reported", "Rs cr", typed(cs["tax"]))
    r_mi_t = PL.row("Minority interest, reported", "Rs cr", typed(cs["minority"]))
    r_pat_t = PL.row("PAT attributable to owners, reported", "Rs cr", typed(cs["pat"]))
    PL.section("The PM's overrides (yellow; blank = the model's own number)")
    oio = cfg.get("other_income_override")
    r_oi_ov = PL.row("Other income override", "Rs cr",
                     {q: oio["value"] for q in qs if q not in act} if oio else {},
                     fill=lambda i, q: q not in act, comment=(oio or {}).get("source"))
    PL.ws.cell(PL.r, 1, "Capacity is overridden on Inputs (the fiscal-year plan); PLF and EBITDA per unit on "
                        f"'{SEG}'.").font = Font(name=FONT, size=8, italic=True, color="595959")
    PL.r += 1
    PL.section("Model")
    r_rev = PL.row("Revenue from operations", "Rs cr",
                   lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_sales_t},{SEGR(r_trev, i)})", bold=True)
    r_oi = PL.row("Other income", "Rs cr",
                  lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_oi_t},IF(ISNUMBER({c_(i)}{r_oi_ov}),{c_(i)}{r_oi_ov},"
                                  + ("0" if i == 0 else prev4("P&L", r, i)) + "))")
    r_ebitda = PL.row("EBITDA", "Rs cr",
                      lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_sales_t}-{c_(i)}{r_fuel_t}-{c_(i)}{r_emp_t}-{c_(i)}{r_oth_t},"
                                      f"{SEGR(r_te, i)}-{c_(i)}{r_oi})", bold=True,
                      comment="Reported quarter: revenue less fuel and purchased power, employee and other expenses. "
                              "Forecast: the buckets' EBITDA incl. other income less consolidated other income.")
    PL.row("EBITDA margin", "%", lambda i, q, r: f"=IF({c_(i)}{r_rev}=0,0,{c_(i)}{r_ebitda}/{c_(i)}{r_rev})", fmt="pct")
    PL.row("EBITDA growth, year on year", "%",
           lambda i, q, r: None if i < 4 else f"={c_(i)}{r_ebitda}/{c_(i - 4)}{r_ebitda}-1", fmt="pct")
    # the EBITDA the Valuation sheet and the street check read: before other income unless the config says
    # the company's own measure includes it (Tata Power: its entity table, and the houses' forecasts, do)
    r_val = r_ebitda
    if INCL_OI:
        r_val = PL.row("EBITDA incl. other income (the company's reported EBITDA)", "Rs cr",
                       lambda i, q, r: f"={c_(i)}{r_ebitda}+{c_(i)}{r_oi}", bold=True,
                       comment="EBITDA + other income: the FINAL TOTAL of the plants and businesses. The Valuation "
                               "sheet reads this row.")
    r_depr = PL.row("Depreciation x 4 / average operating MW", "Rs cr/MW",
                    lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_dep_t}*4/{SEGR(r_tavg, i)},"
                                    + ("0" if i == 0 else f"{c_(i - 1)}{r}+Dep_drift") + ")", fmt="w",
                    comment="The latest reported quarter's rate per average operating MW, carried, plus Dep_drift "
                            "(Inputs). A trailing average of a rate that is moving puts the bias straight into EPS "
                            "(power_model.py's finding).")
    r_dep = PL.row("Depreciation", "Rs cr",
                   lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_dep_t},{SEGR(r_tavg, i)}*{c_(i)}{r_depr}/4)")
    r_int = PL.row("Finance cost", "Rs cr", lambda i, q, r: None)          # filled once the Cash flow rows exist
    r_jv = PL.row("Share of associates and JVs", "Rs cr",
                  lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_jv_t}," + ("0" if i == 0 else prev4("P&L", r, i)) + ")")
    r_xo = PL.row("Exceptional items (pre-tax)", "Rs cr", lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_xo_t},0)")
    r_pbt = PL.row("PBT", "Rs cr",
                   lambda i, q, r: f"={c_(i)}{r_ebitda}-{c_(i)}{r_dep}+{c_(i)}{r_oi}-{c_(i)}{r_int}+{c_(i)}{r_jv}+{c_(i)}{r_xo}",
                   bold=True)
    r_tax = PL.row("Tax", "Rs cr", lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_tax_t},{c_(i)}{r_pbt}*Tax_rate)")
    PL.row("Tax rate", "%", lambda i, q, r: f"=IF({c_(i)}{r_pbt}=0,0,{c_(i)}{r_tax}/{c_(i)}{r_pbt})", fmt="pct")
    r_mi = PL.row("Minority interest", "Rs cr",
                  lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_mi_t},({c_(i)}{r_pbt}-{c_(i)}{r_tax})*MI_share)")
    r_pat = PL.row("PAT attributable to owners", "Rs cr",
                   lambda i, q, r: f"={c_(i)}{r_pbt}-{c_(i)}{r_tax}-{c_(i)}{r_mi}", bold=True)
    PL.row("Check: model PAT less reported (actual quarters)", "Rs cr",
           lambda i, q, r: f"=IF({A(i)},{c_(i)}{r_pat}-{c_(i)}{r_pat_t},\"\")")
    PL.row("Check: buckets' EBITDA incl. other income less (EBITDA + other income)", "Rs cr",
           lambda i, q, r: f"={SEGR(r_te, i)}-{c_(i)}{r_ebitda}-{c_(i)}{r_oi}",
           comment="Zero in every quarter: on a reported quarter Others is the plug, on a forecast EBITDA is defined "
                   "from the buckets.")
    r_eps = PL.row("EPS (Rs)", "Rs", lambda i, q, r: f"={c_(i)}{r_pat}*10/Shares_mn", fmt="rs", bold=True)
    D = "DATE(LEFT(CMP_date,4),MID(CMP_date,6,2),RIGHT(CMP_date,2))"
    r_w = PL.row("Weight of this quarter in the 12 months from the price date", "share",
                 lambda i, q, r: (f"=MAX(0,MIN(Inputs!{c_(i)}{r_qend},{D}+364)-MAX(Inputs!{c_(i)}{r_qstart},{D})+1)"
                                  f"/(Inputs!{c_(i)}{r_qend}-Inputs!{c_(i)}{r_qstart}+1)"), fmt="w")

    # the Others plug, now that the reported P&L rows exist
    # (and the thermal fuel cost per unit, and the final total's check against the P&L)
    for i, q in enumerate(qs):
        bsum_rev = "+".join(f"N({c_(i)}{u['rev']})" for u in units)
        bsum_e = "+".join(f"N({c_(i)}{u['e']})" for u in units)
        fr = (f"=IF({A(i)},'P&L'!{c_(i)}{r_sales_t}-({bsum_rev}),IF(ISNUMBER({c_(i)}{r_orev_ov}),{c_(i)}{r_orev_ov},"
              + ("0" if i == 0 else prev4(SEG, r_orev, i)) + "))")
        fe = (f"=IF({A(i)},'P&L'!{c_(i)}{r_sales_t}-'P&L'!{c_(i)}{r_fuel_t}-'P&L'!{c_(i)}{r_emp_t}-'P&L'!{c_(i)}{r_oth_t}"
              f"+'P&L'!{c_(i)}{r_oi_t}-({bsum_e}),IF(ISNUMBER({c_(i)}{r_oe_ov}),{c_(i)}{r_oe_ov},"
              + ("0" if i == 0 else prev4(SEG, r_oe, i)) + "))")
        fills = [(r_orev, fr, False, "cr"), (r_oe, fe, True, "cr"),
                 (r_tchk, f"={c_(i)}{r_te}-'P&L'!{c_(i)}{r_ebitda}-'P&L'!{c_(i)}{r_oi}", False, "cr")]
        if PLANTS:
            fills.append((r_tfu_m, f"=IF(AND({A(i)},{c_(i)}{r_th_gen}>0),'P&L'!{c_(i)}{r_fuel_t}*10/{c_(i)}{r_th_gen},\"\")",
                          False, "rs"))
        for rr, f, bold, fmt in fills:
            c = SG.ws.cell(rr, FIRST_COL + i, f)
            c.font = Font(name=FONT, color=GREEN, bold=bold)
            c.number_format = FMT[fmt]

    # ---------------------------------------------------------------- Cash flow
    CF = Sheet(wb, "Cash flow", qs, f"{cfg['company']} - cash, debt and net worth",
               "CFO = PAT + minority + depreciation (no working capital). Capex follows the fiscal-year plan. GROSS DEBT "
               "IS THE PLUG (capex + dividends - CFO - equity raised); cash holds at the last reported balance. Debt, "
               "cash and net worth are typed at balance-sheet dates and the roll resets to them. Rs crore.")
    CF.header()
    CF.section("Reported (typed; blank where no balance sheet was published)")
    r_capex_t = CF.row("Capex, reported (blank where the quarter is not disclosed)", "Rs cr", typed(sp.get("capex", {})))
    r_debt_t = CF.row("Gross debt, reported (closing)", "Rs cr", typed(sp.get("gross_debt", {})))
    r_cash_t = CF.row("Cash, bank and liquid investments, reported (closing)", "Rs cr", typed(sp.get("cash", {})))
    r_nw_t = CF.row("Net worth attributable to owners, reported (closing)", "Rs cr", typed(sp.get("net_worth", {})))
    r_weff = CF.row("Capex weight still to place (0 where the quarter is typed)", "share",
                    lambda i, q, r: f"=IF(ISNUMBER({c_(i)}{r_capex_t}),0,Inputs!{c_(i)}{r_wcpx})", fmt="pct")
    CF.section("Model")

    def capex(i, q, r):
        plan_cell = f"IFERROR(INDEX(CapexPlan,MATCH({fyc(i)},CapexYears,0)),0)"
        done = f"SUMIFS({rng('Cash flow', r_capex_t)},FYrow,{fyc(i)})"
        wsum = f"SUMIFS({rng('Cash flow', r_weff)},FYrow,{fyc(i)})"
        return (f"=IF(ISNUMBER({c_(i)}{r_capex_t}),{c_(i)}{r_capex_t},"
                f"IF({wsum}=0,0,({plan_cell}-{done})*{c_(i)}{r_weff}/{wsum}))")

    r_capex = CF.row("Capex", "Rs cr", capex, bold=True,
                     comment="A typed quarter is used as typed. Every other quarter takes its weight's share of the fiscal "
                             "year's plan on Inputs, less the quarters typed.")
    r_cfo = CF.row("Cash from operations (PAT + minority + depreciation)", "Rs cr",
                   lambda i, q, r: f"='P&L'!{c_(i)}{r_pat}+'P&L'!{c_(i)}{r_mi}+'P&L'!{c_(i)}{r_dep}")
    r_fcf = CF.row("Free cash flow", "Rs cr", lambda i, q, r: f"={c_(i)}{r_cfo}-{c_(i)}{r_capex}", bold=True)
    r_div = CF.row("Dividends paid", "Rs cr",
                   lambda i, q, r: f"=IF(LEFT(Inputs!{c_(i)}$4,2)=\"Q2\",DPS*Shares_mn/10,0)",
                   comment="DPS (Inputs) x shares, in Q2 after the AGM.")

    def equity(i, q, r):
        plan_cell = f"IFERROR(INDEX(EqPlan,MATCH({fyc(i)},EqYears,0)),0)"
        wsum = f'SUMIFS({rng("Inputs", r_wcpx)},FYrow,{fyc(i)},Status,"F")'
        return f"=IF({A(i)},0,IF({wsum}=0,0,{plan_cell}*Inputs!{c_(i)}{r_wcpx}/{wsum}))"

    r_eq = CF.row("Equity raised (forecast quarters; reported ones sit inside the typed balance sheet)", "Rs cr", equity)
    r_cash = CF.row("Cash, bank and liquid investments, closing (held at the last reported)", "Rs cr",
                    lambda i, q, r: f"=IF(ISNUMBER({c_(i)}{r_cash_t}),{c_(i)}{r_cash_t},"
                                    + ("Open_cash" if i == 0 else f"{c_(i - 1)}{r}") + ")")
    r_ddebt = CF.row("Change in gross debt (the plug)", "Rs cr",
                     lambda i, q, r: f"=IF(ISNUMBER({c_(i)}{r_debt_t}),{c_(i)}{r_debt_t}-"
                                     + ("Open_debt" if i == 0 else f"{c_(i - 1)}{r + 1}")
                                     + f",{c_(i)}{r_capex}+{c_(i)}{r_div}-{c_(i)}{r_cfo}-{c_(i)}{r_eq}+{c_(i)}{r_cash}-"
                                     + ("Open_cash" if i == 0 else f"{c_(i - 1)}{r_cash}") + ")",
                     comment="Typed debt where a balance sheet is published. Otherwise capex + dividends - CFO - equity "
                             "raised + the change in cash: the funding gap lands on debt, and so on interest.")
    r_debt = CF.row("Gross debt, closing", "Rs cr",
                    lambda i, q, r: "=" + ("Open_debt" if i == 0 else f"{c_(i - 1)}{r}") + f"+{c_(i)}{r_ddebt}", bold=True)
    r_nd = CF.row("Net debt, closing", "Rs cr", lambda i, q, r: f"={c_(i)}{r_debt}-{c_(i)}{r_cash}", bold=True)
    r_nw = CF.row("Net worth attributable to owners, closing", "Rs cr",
                  lambda i, q, r: f"=IF(ISNUMBER({c_(i)}{r_nw_t}),{c_(i)}{r_nw_t},"
                                  + ("Open_NW" if i == 0 else f"{c_(i - 1)}{r}")
                                  + f"+'P&L'!{c_(i)}{r_pat}-{c_(i)}{r_div}+{c_(i)}{r_eq})", bold=True)
    CF.row("Net debt / annualised EBITDA", "x",
           lambda i, q, r: f"=IF('P&L'!{c_(i)}{r_ebitda}=0,0,{c_(i)}{r_nd}/('P&L'!{c_(i)}{r_ebitda}*4))", fmt="x2")
    CF.row("Gross debt / net worth", "x", lambda i, q, r: f"={c_(i)}{r_debt}/{c_(i)}{r_nw}", fmt="x2")
    CF.row("Book value per share (Rs)", "Rs", lambda i, q, r: f"={c_(i)}{r_nw}*10/Shares_mn", fmt="rs")

    for i, q in enumerate(qs):
        c = PL.ws.cell(r_int, FIRST_COL + i,
                       f"=IF({A(i)},{c_(i)}{r_int_t}," + ("Open_debt" if i == 0 else f"'Cash flow'!{c_(i - 1)}{r_debt}")
                       + "*Int_rate/4)")
        c.font = Font(name=FONT, color=GREEN)
        c.number_format = FMT["cr"]

    # ---------------------------------------------------------------- Annual
    an = wb.create_sheet("Annual")
    an["A1"] = f"{cfg['company']} - fiscal-year summary"
    an["A1"].font = Font(name=FONT, bold=True, size=13)
    an["A2"] = "Sums of the quarters; a year with any forecast quarter is marked F."
    an["A2"].font = Font(name=FONT, italic=True, size=9, color="595959")
    an.column_dimensions["A"].width = 52
    fys = sorted({fy_of(q) for q in qs if sum(fy_of(x) == fy_of(q) for x in qs) == 4})
    for j, fy in enumerate(fys):
        L = get_column_letter(2 + j)
        c = an.cell(4, 2 + j, fy)
        c.font = Font(name=FONT, bold=True, color="FFFFFF")
        c.fill = HEAD
        c.alignment = Alignment(horizontal="center")
        an.column_dimensions[L].width = 12
        s = an.cell(5, 2 + j, f'=IF(COUNTIFS(FYrow,{L}4,Status,"F")>0,"F","A")')
        s.font = Font(name=FONT, bold=True)
        s.alignment = Alignment(horizontal="center")
    an.cell(4, 1, "Fiscal year").font = Font(name=FONT, bold=True, color="FFFFFF")
    an.cell(4, 1).fill = HEAD
    an.cell(5, 1, "Status").font = Font(name=FONT, bold=True)
    yend = lambda sheet, r, ref: f"INDEX({rng(sheet, r)},MATCH(\"Q4\"&{ref},Qrow,0))"
    sm = lambda sheet, r: (lambda L: f"=SUMIFS({rng(sheet, r)},FYrow,{L}$4)")
    arows = []
    # the groups the final total adds: thermal (or its bucket), hydro, renewables (fleet + added), Others
    groups = []
    if PLANTS:
        groups.append(("Thermal", r_th_mw, r_th_gen, r_th_e))
    for b in BK:
        if b.get("additions"):
            groups.append((b["label"], r_re_mw, r_re_gen, r_re_e))
        else:
            groups.append((b["label"], refs[b["key"]]["mw"], refs[b["key"]]["gen"], refs[b["key"]]["e"]))
    for g, rmw, _, _ in groups:
        arows.append((f"{g}: capacity, year end (MW)", lambda L, r=rmw: f"={yend(SEG, r, L + '$4')}", "t"))
    arows += [("Operating capacity, year end (MW)", lambda L: f"={yend(SEG, r_tmw, L + '$4')}", "t")]
    for g, _, rgen, _ in groups:
        arows.append((f"{g}: net generation (MU)", sm(SEG, rgen), "t"))
    arows += [("Net generation (MU)", sm(SEG, r_tgen), "t")]
    for p in PLANTS:
        arows.append((f"   {p['label']}: EBITDA incl. other income (Rs cr)", sm(SEG, refs[p['key']]['e']), "cr"))
    if PLANTS:
        arows.append(("   Thermal merchant EBITDA (Rs cr; blank in a year with an undisclosed price)",
                      lambda L: f'=IF(COUNTIFS(FYrow,{L}$4)=COUNTIFS(FYrow,{L}$4,{rng(SEG, r_th_me)},">-1E+99"),'
                                f'SUMIFS({rng(SEG, r_th_me)},FYrow,{L}$4),"")', "cr"))
    if ADD:
        arows.append((f"   {refs[ADD_B['key']]['label']}: EBITDA incl. other income (Rs cr)", sm(SEG, refs[ADD_B['key']]['e']), "cr"))
        for x in TECH:
            arows.append((f"   {TR[x]['label']} from here: EBITDA incl. other income (Rs cr)", sm(SEG, TR[x]['e']), "cr"))
    for g, _, _, re_ in groups:
        arows.append((f"{g}: EBITDA incl. other income (Rs cr)", sm(SEG, re_), "cr"))
    for z in BIZ:
        arows.append((f"   {BR[z['key']]['label']}: EBITDA incl. other income (Rs cr)", sm(SEG, BR[z['key']]['e']), "cr"))
    arows += [
        ("Others: EBITDA incl. other income (Rs cr)", sm(SEG, r_oe), "cr"),
        ("TOTAL: EBITDA incl. other income (Rs cr)", sm(SEG, r_te), "cr"),
        ("Revenue from operations (Rs cr)", sm("P&L", r_rev), "cr"),
        ("EBITDA (Rs cr)", sm("P&L", r_ebitda), "cr"),
        ("Other income (Rs cr)", sm("P&L", r_oi), "cr"),
        ("Depreciation (Rs cr)", sm("P&L", r_dep), "cr"),
        ("Finance cost (Rs cr)", sm("P&L", r_int), "cr"),
        ("PAT attributable to owners (Rs cr)", sm("P&L", r_pat), "cr"),
        ("EPS (Rs)", sm("P&L", r_eps), "rs"),
        ("Capex (Rs cr)", sm("Cash flow", r_capex), "cr"),
        ("Free cash flow (Rs cr)", sm("Cash flow", r_fcf), "cr"),
        ("Gross debt, year end (Rs cr)", lambda L: f"={yend('Cash flow', r_debt, L + '$4')}", "cr"),
        ("Net debt, year end (Rs cr)", lambda L: f"={yend('Cash flow', r_nd, L + '$4')}", "cr"),
        ("Net debt / EBITDA", lambda L: f"={yend('Cash flow', r_nd, L + '$4')}/SUMIFS({rng('P&L', r_ebitda)},FYrow,{L}$4)", "x2"),
        ("Net worth, year end (Rs cr)", lambda L: f"={yend('Cash flow', r_nw, L + '$4')}", "cr"),
    ]
    if INCL_OI:
        arows.append(("EBITDA incl. other income, the company's reported EBITDA (Rs cr)", sm("P&L", r_val), "cr"))
    for k, (lab, fn, fmt) in enumerate(arows):
        r = 6 + k
        an.cell(r, 1, lab).font = Font(name=FONT)
        for j in range(len(fys)):
            c = an.cell(r, 2 + j, fn(get_column_letter(2 + j)))
            c.font = Font(name=FONT, color=GREEN)
            c.number_format = FMT[fmt]

    # ---------------------------------------------------------------- Valuation
    va = wb.create_sheet("Valuation")
    for L, w in (("A", 60), ("B", 14), ("C", 14), ("D", 14), ("E", 74)):
        va.column_dimensions[L].width = w
    va["A1"] = f"{cfg['company']} - the valuation year's earnings to an expected price"
    va["A1"].font = Font(name=FONT, bold=True, size=13)
    va["A2"] = ("For the PM's eye. The system's juice comes from case_brief.py (median house-implied multiple on street "
                "EBITDA, sigma range); the model's earnings are the cross-check.")
    va["A2"].font = Font(name=FONT, italic=True, size=9, color="595959")
    street = cfg.get("street") or {}
    vfy = cfg.get("valuation_fy", "FY28")
    # EV/EBITDA ONLY, in column B (PM, 2026-11-25: "remove the PE column").
    # Until then this was genco_model's layout, P/E in B and ev_block's
    # EV/EBITDA in C, and the two read Rs367 against Rs542.5 on the same model:
    # the P/E column applied a multiple measured on consensus EPS to an EPS 32%
    # below it, and depreciation plus interest are ~88% of this company's EBITDA.
    # The target multiple is the median of the house table below: each target
    # as EV/EBITDA on the STREET EBITDA it was set on (build.json consensus,
    # case_brief's denominator), applied to the MODEL's EBITDA. For its first
    # day it was implied on the model's own EBITDA, which handed back the
    # median target (Rs542.5) whatever the model earned (SILENT_BUGS 16).
    if case is None:
        bj = out.parent / "build.json"
        case = json.loads(bj.read_text(encoding="utf-8")) if bj.exists() else None
    evi = ev_inputs(cfg if cfg.get("house_tps") else case)
    hs = sorted((h for h in evi["houses"] if isinstance(h.get("tp"), (int, float))), key=lambda h: h["tp"])
    if not hs:
        raise SystemExit("the Valuation sheet needs house targets: house_tps in build.json (or the config)")
    st = evi["street"].get(vfy) or ((cfg.get("street") or {}).get(vfy) or {}).get("ebitda_cr")
    st = st if isinstance(st, tuple) else ((float(st), "config street") if isinstance(st, (int, float)) else None)
    if not st:
        raise SystemExit(f"no street EBITDA for {vfy}: the houses' targets cannot be turned into a multiple "
                         "(build.json consensus: {FY: {ebitda_cr, source}})")
    nd_asof = evi["net_debt"][1] if evi["net_debt"] else cfg["actual_through"]
    nd_val = (float(evi["net_debt"][0]) if evi["net_debt"] else f"=INDEX({rng('Cash flow', r_nd)},MATCH(B8,Qrow,0))")
    fy_list = [fy for fy in ("FY27", "FY28", "FY29") if fy in {fy_of(q) for q in qs}]
    vrows = [
        ("Valuation basis", "EV/EBITDA", None, "inp", "Read by the Analysis card (model_view)."),                       # 4
        ("Valuation year", vfy, None, "inp", "Sum of that year's four quarters of EBITDA ("
         + ("INCLUDING other income: the company's reported EBITDA" if INCL_OI else "before other income") + ")."),  # 5
        ("Quarters in the valuation year", "=COUNTIFS(FYrow,B5)", None, "f", "Must read 4."),                           # 6
        ("EBITDA, valuation year (Rs cr)", f"=SUMIFS({rng('P&L', r_val)},FYrow,B5)", "cr", "f", "The model's."),       # 7
        ("Net debt as of (quarter)", nd_asof, None, "inp",
         "The case build's date (build.json net_debt_asof)." if evi["net_debt"] else
         "A model quarter: the last reported one by default."),                                                        # 8
        ("Net debt at that quarter (Rs cr)", nd_val, "cr", "inp" if evi["net_debt"] else "f",
         "build.json net_debt_cr, the figure case_brief.py bridges with, so the two use one net debt."
         if evi["net_debt"] else ""),                                                                                  # 9
        ("Market cap today (Rs cr)", "=CMP*Shares_mn/10", "cr", "f", "CMP x shares (Inputs)."),                         # 10
        ("EV today: market cap + that net debt (Rs cr)", "=B10+B9", "cr", "f", ""),                                    # 11
        ("EV/EBITDA today, on the valuation year", "=B11/B7", "x2", "f", ""),                                           # 12
        ("Target EV/EBITDA multiple", None, "x2", "key",
         "The houses' median EV/EBITDA, below, measured on the street EBITDA they valued; applied here to the "
         "MODEL's EBITDA in B7. The same multiple case_brief.py anchors on."),                                         # 13
        ("Enterprise value at the target (Rs cr)", "=B7*B13", "cr", "f", ""),                                          # 14
        ("Equity value (Rs cr)", "=B14-B9", "cr", "f", "Minority interest not deducted (as in the case)."),            # 15
        ("Expected price (Rs)", "=B15*10/Shares_mn", "rs", "f", ""),                                                    # 16
        ("Upside vs CMP", "=B16/CMP-1", "pct", "f", ""),                                                                # 17
        ("Dividend per share in the valuation year (Rs)", f"=SUMIFS({rng('Cash flow', r_div)},FYrow,B5)*10/Shares_mn", "rs", "f", ""),  # 18
        ("Total return vs CMP, price plus that dividend", "=(B16+B18)/CMP-1", "pct", "f", ""),                          # 19
    ]
    stb = 4 + len(vrows) + 1
    top = stb + 2 * (len(fy_list) + 2)                 # the house table, under the two street checks
    rs = top + 1                                       # the street EBITDA the targets are divided by
    h1, hn = top + 3, top + 2 + len(hs)
    vrows[9] = vrows[9][:1] + (f"=MEDIAN(C{h1}:C{hn})",) + vrows[9][2:]
    for k, (lab, v, fmt, kind, note) in enumerate(vrows):
        r = 4 + k
        bold = lab in ("Expected price (Rs)", "Upside vs CMP", "Target EV/EBITDA multiple")
        va.cell(r, 1, lab).font = Font(name=FONT, bold=bold)
        c = va.cell(r, 2, v)
        is_f = isinstance(v, str) and v.startswith("=")
        linked = is_f and any(t in v for t in ("!", "FYrow", "Qrow", "Shares_mn", "CMP"))
        c.font = Font(name=FONT, color=(GREEN if linked else BLACK) if is_f else BLUE, bold=bold)
        if fmt:
            c.number_format = FMT[fmt]
        if kind in ("inp", "key"):
            c.fill = YELLOW
        if note:
            va.cell(r, 5, note).font = Font(name=FONT, size=8, italic=True, color="595959")
    for blk, (key, unit, fmt, rowref) in enumerate((("ebitda_cr", "Rs cr", "cr", r_val), ("eps", "Rs", "rs", r_eps))):
        word = "EPS" if key == "eps" else "EBITDA"
        t0 = stb + blk * (len(fy_list) + 2)
        for j, h in enumerate((f"Street check: consensus {word} (type in) against the model", "Street", "Model",
                               "Model vs street")):
            va.cell(t0, 1 + j, h).font = Font(name=FONT, bold=True)
        for k, fy in enumerate(fy_list):
            r = t0 + 1 + k
            va.cell(r, 1, f"Consensus {word} {fy} ({unit})").font = Font(name=FONT)
            s = (street.get(fy) or {})
            c = va.cell(r, 2, s.get(key))
            c.fill = YELLOW
            c.font = Font(name=FONT, color=BLUE)
            c.number_format = FMT[fmt]
            c = va.cell(r, 3, f"=SUMIFS({rng('P&L', rowref)},FYrow,\"{fy}\")")
            c.font = Font(name=FONT, color=GREEN)
            c.number_format = FMT[fmt]
            c = va.cell(r, 4, f'=IF(ISNUMBER(B{r}),C{r}/B{r}-1,"")')
            c.number_format = FMT["pct"]
            if s.get("source"):
                va.cell(r, 5, s["source"]).font = Font(name=FONT, size=8, italic=True, color="595959")

    # the houses' targets and the EV/EBITDA each implies (B13 is their median)
    def put(r, c, v, fmt=None, color=BLACK, bold=False, fill=False, note=False):
        cell = va.cell(r, c, v)
        cell.font = (Font(name=FONT, size=8, italic=True, color="595959") if note
                     else Font(name=FONT, color=color, bold=bold))
        if fmt:
            cell.number_format = FMT[fmt]
        if fill:
            cell.fill = YELLOW

    put(top, 1, EV_HEAD, bold=True)
    put(top, 5, f"Implied EV/EBITDA = (target x shares + the net debt in B9) / the street EBITDA in B{rs}, the figure "
                "the houses valued; minorities and JV investments are not adjusted. After a re-strike: ipp_model.py "
                f"--rewrite-valuation {cfg['entity']}.", note=True)
    put(rs, 1, f"Street EBITDA the targets are measured on, {vfy} (Rs cr)", bold=True)
    put(rs, 2, st[0], "cr", BLUE, fill=True)
    put(rs, 5, st[1][:220], note=True)
    for c, h in ((1, "House"), (2, "Target (Rs)"), (3, "Implied EV/EBITDA"), (5, "Date, rating and basis")):
        put(top + 2, c, h, bold=True)
    for k, h in enumerate(hs):
        r = h1 + k
        put(r, 1, str(h.get("house", "")))
        put(r, 2, float(h["tp"]), "rs", BLUE, fill=True)
        put(r, 3, f"=(B{r}*Shares_mn/10+$B$9)/$B${rs}", "x2", GREEN)
        put(r, 5, ", ".join(str(x) for x in (h.get("date"), h.get("basis")) if x), note=True)
    for k, (lab, fn) in enumerate((("Median", "MEDIAN"), ("Mean", "AVERAGE"))):
        r = hn + 1 + k
        put(r, 1, lab, bold=True)
        put(r, 2, f"={fn}(B{h1}:B{hn})", "rs", bold=True)
        put(r, 3, f"={fn}(C{h1}:C{hn})", "x2", bold=True)
    put(hn + 3, 1, "Highest over lowest")
    for c in (2, 3):
        Lc = get_column_letter(c)
        put(hn + 3, c, f"=MAX({Lc}{h1}:{Lc}{hn})/MIN({Lc}{h1}:{Lc}{hn})-1", "pct")
    put(hn + 3, 5, "Debt is most of the enterprise value, so the same spread of targets is a much narrower spread of "
                   "EV/EBITDA.", note=True)
    put(hn + 4, 1, "At today's price")
    put(hn + 4, 2, "=CMP", "rs", GREEN)
    put(hn + 4, 3, f"=B11/B{rs}", "x2")                # today's EV on street EBITDA, like the houses

    # ---------------------------------------------------------------- Sources
    so = wb.create_sheet("Sources")
    for L, w in (("A", 48), ("B", 22), ("C", 120)):
        so.column_dimensions[L].width = w
    for j, h in enumerate(("Item", "Quarters", "Where it comes from")):
        c = so.cell(1, 1 + j, h)
        c.font = Font(name=FONT, bold=True, color="FFFFFF")
        c.fill = HEAD
    for rr, item in enumerate(cfg.get("sources", []), start=2):
        for j, v in enumerate(item):
            c = so.cell(rr, 1 + j, v)
            c.font = Font(name=FONT, size=9)
            c.alignment = Alignment(wrap_text=True, vertical="top")

    wb.move_sheet("README", offset=-wb.index(wb["README"]))
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return {"quarters": N, "actual": n_act}


def readme_lines(cfg, qs, n_act):
    bk = ", ".join(f"{b['label'].lower()} ({b['unit_basis']}"
                   + (f"; revenue per unit {b['rev_basis']}" if b.get("rev_basis", b["unit_basis"]) != b["unit_basis"] else "")
                   + ")" for b in cfg["buckets"])
    plants = [p["label"] for p in cfg.get("plants") or []]
    add_b = next((b for b in cfg["buckets"] if b.get("additions")), None)
    extra = []
    if plants:
        extra += [("Thermal, plant by plant", "h"),
                  (f"Plants: {', '.join(plants)}. Each earns a contracted EBITDA per MW (a capacity charge or a regulated "
                   "return, paid on availability: generation does not move it) plus its merchant generation x the merchant "
                   "margin over fuel. The merchant price is disclosed for Q2FY27 only, so the contracted base of a plant "
                   "that sells merchant is measured on that quarter; Barmer sells nothing merchant and is measured on every "
                   "quarter. Override per plant: PLF, merchant share, contracted EBITDA per MW. Override for the fleet: "
                   f"merchant price and fuel cost per unit ({SEG}); Merch_price and each plant's From_ quarters (Inputs).",
                   ""), ("", "")]
    if add_b:
        extra += [(f"{add_b['label']} added from here", "h"),
                  ("The operating fleet is held at its last reported MW. The fiscal-year plan, less what is already "
                   "reported, goes to " + ", ".join(t["label"].lower() for t in add_b["additions"]["techs"])
                   + " by the Mix_ share on Inputs; each earns generation x its Tariff_ (Inputs) x the fleet's margin over "
                   "the last four reported quarters, at its technology's year-ago reported PLF.", ""), ("", "")]
    biz = cfg.get("businesses") or []
    if biz:
        kinds = {"regulated": "average regulated equity x a yield per quarter", "margin": "revenue x a margin",
                 "flat": "carried on its base"}
        extra += [("Businesses without a plant", "h"),
                  ("Networks, discoms, EPC, manufacturing and eliminations, each on its own block: "
                   + "; ".join(f"{z['label']} ({kinds[z['kind']]}, {z.get('basis', 'trailing4')})" for z in biz)
                   + ". Revenue takes its base x (1 + Rev_growth) on Inputs; regulated equity grows at RE_growth a "
                   "year. Override per line: revenue, the ratio, or EBITDA outright.", ""), ("", "")]
    if cfg.get("ebitda_basis") == "incl_other_income":
        extra += [("Which EBITDA", "h"),
                  ("The Valuation sheet and the street check read EBITDA INCLUDING other income (P&L, 'EBITDA incl. "
                   "other income'): the company's reported EBITDA, which the plant and business lines add up to.", ""),
                  ("", "")]
    if plants or add_b or biz:
        extra += [("The final total, and how the sheet is laid out", "h"),
                  (f"{SEG} opens with the SUMMARY: every line's EBITDA and their total, which is what the P&L reads "
                   "(its check row is zero in every quarter), then capacity, generation and PLF by group. Below it, "
                   "the PM VIEW holds every override on the sheet. Below that is each plant's and line's detail; "
                   "collapse a block with the +/- in the left margin.", ""), ("", "")]
    return [
        (f"{cfg['company']} - quarterly model", "t"),
        (f"Built {cfg['built']} by packages/book/ipp_model.py from {cfg['entity']}/model_config.json. "
         f"Actuals {qs[0]} to {qs[n_act - 1]}; forecasts to {qs[-1]}. Consolidated, Rs crore.", ""),
        ("", ""),
        ("How it flows", "h"),
        ("Inputs (timeline, constants, each bucket's capacity-addition plan, the capex and equity plans, quarter shapes) "
         f"-> {SEG} (per bucket: MW added, operating MW, PLF, net generation, revenue and EBITDA per unit; Others; "
         "totals) -> P&L (EBITDA = the buckets less other income; depreciation per MW; interest on opening debt) -> "
         "Cash flow (CFO, capex, dividends, debt as the plug, cash, net worth) -> Annual -> Valuation (EV/EBITDA "
         "on the valuation year, the houses' targets and the multiple each implies).", ""),
        ("", ""),
        *extra,
        ("Colours", "h"),
        ("Blue = typed. Black = formula. Green = link to another sheet. Yellow = a key assumption or the PM's override. "
         "Status row: A = reported quarter, F = forecast.", ""),
        ("", ""),
        ("Rolling a new quarter", "h"),
        (f"Type the quarter's reported lines into the blue 'Reported' blocks on {SEG} (capacity, generation, the "
         "entity-wise revenue and EBITDA incl. other income from the results presentation), P&L and, at a balance-sheet "
         "date, Cash flow; then flip its status on Inputs row 6 from F to A. Every model row switches to the reported "
         "value and the next year's same quarter re-bases on it.", "yellow"),
        ("", ""),
        ("What the PM overrides", "h"),
        ("The capacity-addition plan per bucket and fiscal year (Inputs) is the lever that moves earnings. PLF and "
         f"EBITDA per unit have yellow override rows per bucket on {SEG} for a visible-quarter view; Others and other "
         "income have their own. The drifts on Inputs (PLF pp, EBITDA per unit Rs/kWh) are zero until there is a view.", ""),
        ("", ""),
        ("The forecast rules, and why", "h"),
        ("Generation = average MW x hours x the SAME QUARTER A YEAR EARLIER's PLF: hydro and wind are seasonal and a "
         f"trailing average would put the monsoon into the winter. EBITDA per unit by bucket: {bk}. "
         + (cfg.get("unit_note") or ""), ""),
        ("", ""),
        ("What the model leaves out, on purpose", "h"),
        (cfg.get("leaves_out") or
         "Tariffs plant by plant and contract by contract, merchant prices, fuel costs: each bucket's EBITDA per unit "
         "carries them, measured on reported quarters. Working capital. Interest capitalised on the construction book "
         "beyond what the P&L rate already nets. Acquisitions not yet announced.", ""),
        ("", ""),
        ("Where the actuals come from", "h"),
        (cfg.get("readme_history") or "The Sources sheet names the document for every line.", ""),
    ]


# --------------------------------------------------------------------------
# the Valuation sheet into a LIVE workbook
# --------------------------------------------------------------------------
def _norm(f):
    # Excel saves 'Inputs'!$D$72 as Inputs!$D$72: the same reference
    return f.replace("'Inputs'!", "Inputs!") if isinstance(f, str) else f


def rewrite_valuation(entity: str, base: pathlib.Path | None = None, quiet: bool = False) -> int:
    """Rewrite the Valuation sheet of an EXISTING workbook through Excel, from
    the model_config.json and build.json beside it, so every typed cell on the
    other sheets survives and an open window takes the edit in place. Run it
    after a re-strike (new house targets in build.json). On a workbook built
    before 2026-11-25 it also takes Inputs' Target_pe row and name off: Excel
    shifts every reference below the row, which puts the workbook where a
    rebuild would, and the check after the write proves it.

    Refused before Excel is touched when P&L or Cash flow do not line up row
    for row with a fresh build: the sheet's formulas address their rows."""
    import model_view
    from power_model import bulk_ops
    base = base or model_view.CASES
    p = model_view.path_for(entity, base)
    if p is None:
        raise SystemExit(f"no model for {entity!r}")
    cfg = json.loads((p.parent / "model_config.json").read_text(encoding="utf-8"))
    bj = p.parent / "build.json"
    case = json.loads(bj.read_text(encoding="utf-8")) if bj.exists() else None
    live = load_workbook(p)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ipp_val_")) / "scratch.xlsx"
    build(cfg, tmp, case=case)
    new = load_workbook(tmp)
    bad = []
    for sh in ("Inputs", "P&L", "Cash flow"):
        if sh not in live.sheetnames:
            bad.append(f"no '{sh}' sheet")
            continue
        def labels(ws, drop_pe=False):
            la = [ws.cell(r, 1).value for r in range(1, ws.max_row + 1)]
            if drop_pe:               # an old workbook's Target_pe row is the one difference allowed
                la = [x for x in la if not str(x or "").startswith("Target P/E multiple")]
            while la and la[-1] is None:
                la.pop()
            return la
        la, lb = labels(live[sh], sh == "Inputs"), labels(new[sh])
        if la != lb:
            at = next((i for i, (x, y) in enumerate(zip(la, lb), 1) if x != y), min(len(la), len(lb)) + 1)
            bad.append(f"'{sh}' rows differ from a fresh build (from row {at})")
    bad += [f"name {n} missing" for n in ("CMP", "Shares_mn", "FYrow", "Qrow") if n not in live.defined_names]
    if bad:
        raise SystemExit("refusing to rewrite the Valuation sheet:\n  " + "\n  ".join(bad))
    nv, lv = new["Valuation"], live["Valuation"]
    ncol = max(nv.max_column, lv.max_column)
    ops = [{"sheet": "Valuation", "cell": f"{L}1", "mode": "width", "value": d.width}
           for L, d in sorted(nv.column_dimensions.items()) if d.width]
    ops += bulk_ops(nv, "Valuation", 1, nv.max_row, ncol, clear_to=lv.max_row)
    rd, nrd = live["README"], new["README"]
    for r in range(1, rd.max_row + 1):
        v = rd.cell(r, 1).value
        if isinstance(v, str) and "-> Valuation (" in v:
            want = next((x.value for x in nrd["A"] if isinstance(x.value, str) and "-> Valuation (" in x.value), None)
            if want and want != v:
                ops.append({"sheet": "README", "cell": f"A{r}", "mode": "set", "value": "'" + want})
    inp = live["Inputs"]
    if "Target_pe" in live.defined_names:
        ops.append({"sheet": "Inputs", "cell": "A1", "mode": "delname", "value": "Target_pe"})
    for r in sorted((r for r in range(1, inp.max_row + 1)
                     if str(inp.cell(r, 1).value or "").startswith("Target P/E multiple")), reverse=True):
        ops.append({"sheet": "Inputs", "cell": f"A{r}", "mode": "delrow", "value": None})
    res = model_view.excel(entity, ops, base)
    out = print if not quiet else (lambda *a, **k: None)
    out(f"{p.name}: Valuation rewritten, {len(ops)} operations" + (" (into the open window)" if res.get("attached") else ""))
    for note in res.get("notes") or []:
        out(f"  NOTE {note}")
    # the proof: every formula outside the README now reads as a fresh build's
    after = load_workbook(p)
    diff = [f"{sh}!{c.coordinate}" for sh in new.sheetnames if sh != "README" for row in new[sh].iter_rows()
            for c in row if isinstance(c.value, str) and c.value.startswith("=")
            and _norm(after[sh][c.coordinate].value) != _norm(c.value)]
    left = [n for n in ("Target_pe",) if n in after.defined_names]
    bad_cells = errors(p)
    out(f"  formulas unlike a fresh build: {len(diff)} {diff[:6]}; names left: {left}; error cells: {len(bad_cells)} {bad_cells[:6]}")
    return 1 if diff or left or bad_cells else 0


# --------------------------------------------------------------------------
# selftest
# --------------------------------------------------------------------------
def _fixture() -> dict:
    qs = ["Q1FY26", "Q2FY26", "Q3FY26", "Q4FY26"]
    e = lambda v, u="", s="t": {"value": v, "unit": u, "source": s}
    lines = dict(sales=(5000, 5200, 4000, 4500), fuel=(1500, 1400, 1200, 1300), employee=(150, 160, 160, 170),
                 other_exp=(550, 560, 570, 600), depreciation=(700, 750, 780, 800), other_income=(200, 180, 150, 300),
                 interest=(1300, 1400, 1450, 1500), jv_share=(3, 2, 3, 2), exceptional=(0, 0, -60, 0))
    cons = {k: dict(zip(qs, v)) for k, v in lines.items()}
    pbt = {q: cons["sales"][q] - cons["fuel"][q] - cons["employee"][q] - cons["other_exp"][q] - cons["depreciation"][q]
           + cons["other_income"][q] - cons["interest"][q] + cons["jv_share"][q] + cons["exceptional"][q] for q in qs}
    tax = {q: round(pbt[q] * 0.2, 1) for q in qs}
    mi = {q: round((pbt[q] - tax[q]) * 0.1, 1) for q in qs}
    cons.update(pbt=pbt, tax=tax, minority=mi, pat={q: pbt[q] - tax[q] - mi[q] for q in qs})
    mk = lambda key, lab, basis, mw, gen, rev, eb, plan: {
        "key": key, "label": lab, "unit_basis": basis, "unit_why": "t", "open_mw": e(mw[0] - 10),
        "plf_drift": e(0.0), "unit_drift": e(0.0),
        "mw": dict(zip(qs, mw)), "gen_mu": dict(zip(qs, gen)), "revenue": dict(zip(qs, rev)),
        "ebitda_oi": dict(zip(qs, eb)), "plan_mw": {"FY26": e(mw[-1] - mw[0] + 10), "FY27": e(plan)}}
    return {"company": "Fixture IPP", "entity": "fixture_ipp", "built": "2026-11-25",
            "first_quarter": "Q1FY26", "last_quarter": "Q4FY27", "actual_through": "Q4FY26", "valuation_fy": "FY27",
            "basis": {q: "t" for q in qs},
            "buckets": [
                mk("thermal", "Thermal", "trailing4", [5000, 5000, 5000, 5000], [7500, 6800, 6900, 7800],
                   [3200, 2900, 2600, 3000], [1500, 1350, 1200, 1700], 600),
                mk("hydro", "Hydro", "yoy", [1500, 1500, 1500, 1500], [1900, 3000, 800, 450],
                   [350, 480, 200, 180], [330, 460, 170, 140], 0),
                {**mk("renewables", "Renewables", "yoy", [4000, 4200, 4400, 4600], [2600, 3100, 1500, 1700],
                      [1000, 1200, 600, 700], [900, 1100, 480, 560], 2000), "rev_basis": "trailing4"}],
            "consolidated": cons,
            "sparse": {"gross_debt": {"Q4FY26": 70000.0}, "cash": {"Q4FY26": 6000.0}, "net_worth": {"Q4FY26": 31000.0},
                       "capex": {"Q2FY26": 9000.0}},
            "constants": {"shares_mn": e(1800.0), "cmp": e(500.0), "cmp_date": e("2026-11-24"), "tax_rate": e(0.2),
                          "int_rate": e(0.08), "mi_share": e(0.1), "dps": e(2.0), "dep_drift": e(0.0)},
            "opening": {"as_of": "31-Mar-2025", "gross_debt": e(60000), "cash": e(5000), "net_worth": e(28000)},
            "plans": {"capex": {"FY26": e(25000), "FY27": e(20000)}, "equity": {"FY27": e(1000)},
                      "weights_mw": e([0.25, 0.25, 0.25, 0.25]), "weights_capex": e([0.2, 0.25, 0.25, 0.3])},
            "street": {"FY27": {"eps": 15.0, "ebitda_cr": 13000.0, "source": "t"}},
            "house_tps": [{"house": "C", "tp": 600, "date": "2026-11-02", "basis": "t"}, {"house": "A", "tp": 500},
                          {"house": "B", "tp": 540}],
            "sources": [["a", "b", "c"]]}


def _fixture_plants() -> dict:
    """The fixture with thermal split into plants (one with merchant sales, one regulated with none, one
    copied expansion) and renewables additions by technology."""
    fx = json.loads(json.dumps(_fixture()))
    qs = ["Q1FY26", "Q2FY26", "Q3FY26", "Q4FY26"]
    e = lambda v, s="t": {"value": v, "unit": "", "source": s}
    z = lambda v: dict(zip(qs, v))
    fx["buckets"] = [b for b in fx["buckets"] if b["key"] != "thermal"]
    fx["plants"] = [
        {"key": "alpha", "label": "Alpha", "open_mw": e(4000), "mw": z([4000] * 4), "gen_mu": z([6000, 5400, 5500, 6300]),
         "gen_lt_mu": z([5000, 4600, 4700, 5400]), "revenue": z([2600, 2350, 2100, 2450]),
         "ebitda_oi": z([1200, 1080, 950, 1380])},
        {"key": "beta", "label": "Beta", "all_long_term": True, "open_mw": e(1000), "mw": z([1000] * 4),
         "gen_mu": z([1500, 1400, 1400, 1500]), "revenue": z([600, 550, 500, 550]), "ebitda_oi": z([300, 270, 250, 320])},
        {"key": "gamma", "label": "Gamma", "copy_from": "alpha", "open_mw": e(0), "plan_mw": {"FY27": e(600)}}]
    fx["merchant"] = {"price": {"Q4FY26": e(6.0)}, "price_forecast": e(6.5)}
    re_ = next(b for b in fx["buckets"] if b["key"] == "renewables")
    re_["additions"] = {"techs": [
        {"key": "wind", "label": "Wind", "mix": e(0.4), "tariff": e(3.5), "plf_hist": z([0.30, 0.41, 0.16, 0.16])},
        {"key": "solar", "label": "Solar", "mix": e(0.35), "tariff": e(2.8), "plf_hist": z([0.21, 0.19, 0.20, 0.23])},
        {"key": "hybrid", "label": "Hybrid", "mix": e(0.25), "tariff": e(3.9), "plf_from": ["wind", "solar"]}]}
    return fx


OI_ROW = "EBITDA incl. other income (the company's reported EBITDA)"


def bz_qs() -> list:
    return quarters("Q1FY26", "Q4FY27")


def _biz_fixture() -> dict:
    """The fixture plus three businesses, one of each kind, valued on EBITDA incl. other income."""
    fx = _fixture()
    qs = ["Q1FY26", "Q2FY26", "Q3FY26", "Q4FY26"]
    z = lambda v: dict(zip(qs, v))
    e = lambda v, s="t": {"value": v, "unit": "", "source": s}
    fx["businesses"] = [
        {"key": "wires", "label": "Wires", "group": "Networks", "kind": "regulated", "basis": "trailing4",
         "rev_basis": "yoy", "rev_growth": e(0.05), "re_growth": e(0.08), "open_re": e(990),
         "revenue": z([100, 104, 102, 106]), "ebitda_oi": z([50, 52, 51, 53]),
         "reg_equity": z([1000, 1010, 1020, 1030])},
        {"key": "panels", "label": "Panels", "group": "Networks", "kind": "margin", "basis": "fixed",
         "ratio_fixed": e(0.12), "rev_basis": "yoy", "rev_growth": e(0.10),
         "revenue": z([400, 420, 380, 440]), "ebitda_oi": z([40, 50, 30, 60])},
        {"key": "elims", "label": "Elims", "kind": "flat", "basis": "yoy", "rev_basis": "yoy", "rev_growth": e(0.0),
         "revenue": z([-200, -210, -190, -220]), "ebitda_oi": z([-20, -22, -18, -25])}]
    fx["ebitda_basis"] = "incl_other_income"
    fx["other_income_override"] = e(222.0, "fixture")
    return fx


def selftest() -> int:
    fails = 0

    def chk(label, got, want=True):
        nonlocal fails
        ok = got == want
        fails += not ok
        print(f"  {'ok ' if ok else 'FAIL'} {label}: {got!r}" + ("" if ok else f" (want {want!r})"))

    cp = lambda o: json.loads(json.dumps(o))
    print("ipp_model selftest")
    fx = _fixture()
    chk("footed fixture accepted", crossfoot(fx), [])
    bad = cp(fx); bad["consolidated"]["tax"]["Q1FY26"] += 9                     # a mistyped tax
    chk("a mistyped tax refused (PAT no longer foots)", len(crossfoot(bad)), 1)
    bad = cp(fx); bad["consolidated"]["fuel"]["Q2FY26"] = 1410
    chk("a mistyped fuel line refused (PBT no longer foots)", len(crossfoot(bad)), 1)
    bad = cp(fx); bad["plans"]["weights_mw"]["value"] = [0.25, 0.25, 0.25, 0.2]
    chk("weights that do not sum to one refused", len(crossfoot(bad)), 1)
    bad = cp(fx); bad["sparse"]["gross_debt"]["Q1FY27"] = 1.0
    chk("a balance-sheet figure typed on a forecast quarter refused", len(crossfoot(bad)), 1)
    bad = cp(fx); del bad["buckets"][1]["gen_mu"]["Q3FY26"]
    chk("a bucket missing a reported quarter refused", len(crossfoot(bad)), 1)
    bad = cp(fx); bad["buckets"][2]["unit_basis"] = "last"
    chk("an unknown per-unit basis refused", len(crossfoot(bad)), 1)
    bad = cp(fx); bad["actual_through"] = "Q3FY26"
    for k in list(bad["consolidated"]):
        bad["consolidated"][k].pop("Q4FY26")
    for b in bad["buckets"]:
        for k in ("mw", "gen_mu", "revenue", "ebitda_oi"):
            b[k].pop("Q4FY26")
    bad["sparse"] = {}
    chk("fewer than four reported quarters refused (no year-ago PLF)", len(crossfoot(bad)), 1)

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ipp_selftest_"))
    p0 = tmp / "Fixture_model.xlsx"
    info = build(fx, p0)
    chk("built: quarters, actual", (info["quarters"], info["actual"]), (8, 4))
    wb = load_workbook(p0)
    chk("sheets", wb.sheetnames, ["README", "Inputs", SEG, "P&L", "Cash flow", "Annual", "Valuation", "Sources"])
    chk("CMP, CMP_date and the plans are workbook names (model_view.set_cmp writes CMP)",
        all(n in wb.defined_names for n in ("CMP", "CMP_date", "MWPlan_Renewables", "CapexPlan")))
    import model_view
    va0 = wb["Valuation"]
    vr = model_view._val_rows(va0)
    chk("model_view finds the target, basis, year, net-debt date and typed multiple by label",
        sorted(vr), ["basis", "multiple_typed", "nd_quarter", "tp", "year"])
    chk("the sheet is EV/EBITDA only, in column B (PM 2026-11-25: 'remove the PE column')",
        (va0.cell(vr["basis"], 2).value, model_view._val_col(va0, vr)), ("EV/EBITDA", 2))
    pe_left = [f"{ws.title}!{c.coordinate}" for ws in wb for row in ws.iter_rows() for c in row
               if isinstance(c.value, str) and ("P/E" in c.value or "Target_pe" in c.value) and ws.title != "README"]
    chk("no P/E anywhere: no label, no formula, no Target_pe name", (pe_left, "Target_pe" in wb.defined_names), ([], False))
    chk("without a case net debt: the last reported quarter, looked up on Cash flow",
        (va0.cell(vr["nd_quarter"], 2).value, str(va0.cell(vr["nd_quarter"] + 1, 2).value).startswith("=INDEX(")),
        ("Q4FY26", True))
    evfx = cp(fx); evfx.update(valuation="ev_ebitda", net_debt_cr=64000.0, net_debt_asof="Sep-26")
    pe_ = tmp / "Ev_model.xlsx"
    build(evfx, pe_)
    ve = load_workbook(pe_)["Valuation"]
    chk("an EV/EBITDA case types its own net debt and its date",
        (ve.cell(vr["nd_quarter"], 2).value, ve.cell(vr["nd_quarter"] + 1, 2).value), ("Sep-26", 64000.0))
    nohouse = cp(fx); nohouse.pop("house_tps")
    try:
        build(nohouse, tmp / "Nohouse_model.xlsx", case={})
        chk("no house targets refused", "built", "refused")
    except SystemExit:
        chk("no house targets refused", "refused", "refused")
    # the live writer refuses a workbook whose rows do not line up, before Excel
    lb = tmp / "live" / "fixture_ipp"
    lb.mkdir(parents=True)
    cfg_nh = cp(fx); cfg_nh.pop("house_tps")
    (lb / "model_config.json").write_text(json.dumps(cfg_nh), encoding="utf-8")
    (lb / "build.json").write_text(json.dumps({"house_tps": fx["house_tps"], "valuation": "ev_ebitda",
                                               "net_debt_cr": 64000.0, "net_debt_asof": "Sep-26"}), encoding="utf-8")
    mis = tmp / "mis" / "fixture_ipp"
    mis.mkdir(parents=True)
    for f in ("model_config.json", "build.json"):
        (mis / f).write_text((lb / f).read_text(encoding="utf-8"), encoding="utf-8")
    build(cfg_nh, mis / "Fixture_model.xlsx")
    wm = load_workbook(mis / "Fixture_model.xlsx"); wm["P&L"].insert_rows(12); wm.save(mis / "Fixture_model.xlsx")
    try:
        rewrite_valuation("fixture_ipp", base=mis.parent, quiet=True)
        chk("a workbook whose P&L rows moved is refused before Excel", "written", "refused")
    except SystemExit as ex:
        chk("a workbook whose P&L rows moved is refused before Excel", "P&L" in str(ex) and "refused", "refused")
    sg = wb[SEG]; R = _rows(sg)
    self_ref = [c.coordinate for name_ in ("Thermal: MW added", "Renewables: MW added") for c in sg[R[name_]]
                if isinstance(c.value, str) and f"${R[name_]}:" in c.value]
    chk("the MW-added rows' SUMIFS never range over themselves (no circular reference)", self_ref, [])
    plf_f = sg.cell(R["Hydro: PLF"], FIRST_COL + 6).value           # Q3FY27, a forecast
    chk("a forecast PLF reads the SAME quarter a year earlier (Q3FY27 -> Q3FY26, column F)",
        ",F" in plf_f and "+PLF_drift_Hydro" in plf_f, True)
    eu_f = sg.cell(R["Renewables: EBITDA per unit (incl. other income)"], FIRST_COL + 6).value
    ru_f = sg.cell(R["Renewables: revenue per unit"], FIRST_COL + 6).value
    chk("EBITDA and revenue per unit keep their own bases (renewables: EBITDA yoy, revenue trailing4)",
        ("AVERAGE" not in eu_f and f",F{R['Renewables: EBITDA per unit (incl. other income)']}+" in eu_f,
         "AVERAGE(" in ru_f), (True, True))
    bad = cp(fx); bad["buckets"][2]["rev_basis"] = "median"
    chk("an unknown revenue-per-unit basis refused", len(crossfoot(bad)), 1)

    # ---- businesses without a plant (2026-12-03): acceptance, rejection, and the layout untouched without them
    bz = _biz_fixture()
    chk("a config with businesses accepted", crossfoot(bz), [])
    bad = cp(bz); bad["businesses"][0]["kind"] = "annuity"
    chk("an unknown business kind refused", len(crossfoot(bad)), 1)
    bad = cp(bz); del bad["businesses"][0]["reg_equity"]["Q2FY26"]
    chk("a regulated line missing a quarter of regulated equity refused", len(crossfoot(bad)), 1)
    bad = cp(bz); del bad["businesses"][1]["ratio_fixed"]
    chk("a fixed ratio with no number refused", len(crossfoot(bad)), 1)
    bad = cp(bz); bad["businesses"][2]["key"] = "T&D elim"
    chk("a business key that cannot name a cell refused", len(crossfoot(bad)), 1)
    bad = cp(bz); bad["businesses"][2]["key"] = "hydro"
    chk("a business key that repeats a bucket's refused", len(crossfoot(bad)), 1)
    bad = cp(bz); bad["ebitda_basis"] = "adjusted"
    chk("an unknown ebitda_basis refused", len(crossfoot(bad)), 1)
    pz = tmp / "Biz_model.xlsx"
    build(bz, pz)
    wz = load_workbook(pz)
    sz, pl_z = wz[SEG], wz["P&L"]
    Rz = _rows(sz)
    chk("each business has its model rows, and the regulated one its regulated equity",
        all(x in Rz for x in ("Wires: regulated equity, average", "Wires: yield on average regulated equity (per quarter)",
                              "Wires: EBITDA incl. other income", "Panels: EBITDA margin (incl. other income)",
                              "Elims: EBITDA incl. other income")), True)
    chk("a flat line has no ratio row", any(str(k_).startswith("Elims: EBITDA margin") for k_ in Rz), False)
    f_reg = sz.cell(Rz["Wires: EBITDA incl. other income"], FIRST_COL + 5).value
    chk("a regulated forecast is average regulated equity x the yield in the row above",
        f"{Rz['Wires: regulated equity, average']}*" in f_reg and f"{Rz['Wires: EBITDA incl. other income'] - 1}" in f_reg)
    f_flat = sz.cell(Rz["Elims: EBITDA incl. other income"], FIRST_COL + 6).value
    chk("a flat yoy forecast reads the same quarter a year earlier (Q3FY27 -> column F)",
        f",F{Rz['Elims: EBITDA incl. other income']}))" in f_flat, True)
    chk("the business constants are workbook names",
        all(n in wz.defined_names for n in ("Rev_growth_Wires", "RE_growth_Wires", "Open_RE_Wires", "Ratio_Panels",
                                            "Ratio_drift_Panels", "Rev_growth_Elims")), True)
    chk("ebitda_basis incl_other_income adds the P&L row the Valuation sheet reads",
        (f"${_rows(pl_z)[OI_ROW]}:" in str(wz["Valuation"].cell(7, 2).value)), True)
    chk("without the flag there is no such row (a P&L layout the live workbooks rely on)",
        any("incl. other income (the company" in str(k_) for k_ in _rows(wb["P&L"])), False)
    chk("a prefilled other-income override lands on forecast quarters only",
        [pl_z.cell(_rows(pl_z)["Other income override"], FIRST_COL + i).value for i in (3, 4, 7)], [None, 222.0, 222.0])

    try:
        fx2 = cp(fx); fx2["buckets"][1]["plf_drift"]["value"] = 0.05            # +5pp hydro PLF
        p1 = tmp / "Fixture_plf_model.xlsx"
        build(fx2, p1)
        recalc(p0.resolve()); recalc(p1.resolve())
    except Exception as ex:            # no Excel: the structural checks above still stand
        print(f"  skip Excel recalculation ({type(ex).__name__}): numbers not checked")
        print(f"ipp_model selftest: {'FAILED ' + str(fails) if fails else 'all checks passed'}")
        return 1 if fails else 0
    chk("no error cells after recalculation", errors(p0), [])
    v0, v1 = load_workbook(p0, data_only=True), load_workbook(p1, data_only=True)
    val = lambda w, sheet, label, i: w[sheet].cell(_rows(w[sheet])[label], FIRST_COL + i).value
    chk("model PAT equals reported on every actual quarter",
        [round(val(v0, "P&L", "Check: model PAT less reported (actual quarters)", i), 6) for i in range(4)], [0] * 4)
    chk("the buckets add back to EBITDA + other income in every quarter",
        [round(val(v0, "P&L", "Check: buckets' EBITDA incl. other income less (EBITDA + other income)", i), 6)
         for i in range(8)], [0] * 8)
    fy27 = sum(val(v0, SEG, "Renewables: MW added", i) for i in range(4, 8))
    chk("a year's MW additions sum to its plan", round(fy27, 6), 2000.0)
    i = 6
    avg, hrs = val(v0, SEG, "Hydro: operating capacity, average", i), val(v0, "Inputs", "Hours in the quarter", i)
    chk("forecast generation = average MW x hours x the year-ago PLF",
        round(val(v0, SEG, "Hydro: net generation", i), 6),
        round(avg * hrs * val(v0, SEG, "Hydro: PLF", 2) / 1000, 6))
    chk("forecast EBITDA per unit on a trailing4 basis = the mean of the four quarters before it",
        round(val(v0, SEG, "Thermal: EBITDA per unit (incl. other income)", 4), 9),
        round(sum(val(v0, SEG, "Thermal: EBITDA per unit (incl. other income)", k) for k in range(4)) / 4, 9))
    chk("a +5pp hydro PLF drift lifts the forecast hydro PLF by exactly 5pp",
        round(val(v1, SEG, "Hydro: PLF", 6) - val(v0, SEG, "Hydro: PLF", 6), 9), 0.05)
    g0 = val(v0, SEG, "Hydro: net generation", 6)
    chk("...and moves hydro generation, and EBITDA with it",
        val(v1, SEG, "Hydro: net generation", 6) > g0 and
        val(v1, "P&L", "EBITDA", 6) > val(v0, "P&L", "EBITDA", 6), True)
    cf = lambda lab, k: val(v0, "Cash flow", lab, k)
    k = 5
    plug = (cf("Capex", k) + cf("Dividends paid", k) - cf("Cash from operations (PAT + minority + depreciation)", k)
            - cf("Equity raised (forecast quarters; reported ones sit inside the typed balance sheet)", k))
    chk("gross debt is the plug: change = capex + dividends - CFO - equity, cash held",
        (round(cf("Change in gross debt (the plug)", k), 6), cf("Cash, bank and liquid investments, closing (held at the last reported)", k)),
        (round(plug, 6), 6000.0))
    chk("interest = opening gross debt x the rate / 4",
        round(val(v0, "P&L", "Finance cost", 5), 6), round(cf("Gross debt, closing", 4) * 0.08 / 4, 6))
    chk("the typed balance sheet stands on its quarter",
        (cf("Gross debt, closing", 3), cf("Net worth attributable to owners, closing", 3)), (70000.0, 31000.0))
    vv = v0["Valuation"]
    V = _rows(vv)
    eb27 = sum(val(v0, "P&L", "EBITDA", k) for k in range(4, 8))
    chk("EBITDA of the valuation year is the P&L's four quarters", round(vv.cell(V["EBITDA, valuation year (Rs cr)"], 2).value, 6),
        round(eb27, 6))
    nd0 = vv.cell(V["Net debt at that quarter (Rs cr)"], 2).value
    med = (540 * 180.0 + nd0) / 13000.0                 # the median target on the fixture's street FY27 EBITDA
    chk("target multiple = the houses' median on STREET EBITDA", round(vv.cell(V["Target EV/EBITDA multiple"], 2).value, 9),
        round(med, 9))
    chk("expected price = that multiple x the MODEL's EBITDA less net debt, NOT the median target (540)",
        (round(vv.cell(V["Expected price (Rs)"], 2).value, 6), round(eb27) != 13000),
        (round((med * eb27 - nd0) / 180.0, 6), True))
    nost = cp(fx); nost["street"]["FY27"].pop("ebitda_cr")
    try:
        build(nost, tmp / "Nostreet_model.xlsx", case={})
        chk("no street EBITDA for the valuation year refused", "built", "refused")
    except SystemExit:
        chk("no street EBITDA for the valuation year refused", "refused", "refused")

    # the live writer: an old workbook's Target_pe row and name go, a re-struck
    # target reaches the price, and every formula then reads as a fresh build's
    lw = lb / "Fixture_model.xlsx"
    build(cfg_nh, lw)
    wl = load_workbook(lw)
    ri = wl["Inputs"].max_row + 2
    wl["Inputs"].cell(ri, 1, "Target P/E multiple (the P/E column of Valuation reads this)")
    wl["Inputs"].cell(ri, 3, 30.0)
    name(wl, "Target_pe", f"Inputs!$C${ri}")
    wl.save(lw)
    bjl = json.loads((lb / "build.json").read_text(encoding="utf-8"))
    bjl["house_tps"][2]["tp"] = 560                    # house B 540 -> 560: median 560
    (lb / "build.json").write_text(json.dumps(bjl), encoding="utf-8")
    rc = rewrite_valuation("fixture_ipp", base=lb.parent, quiet=True)
    wa, wv = load_workbook(lw), load_workbook(lw, data_only=True)["Valuation"]
    chk("rewrite: clean, Target_pe row and name gone",
        (rc, "Target_pe" in wa.defined_names,
         any(str(c.value or "").startswith("Target P/E") for c in wa["Inputs"]["A"])), (0, False, False))
    eb = wv.cell(_rows(wv)["EBITDA, valuation year (Rs cr)"], 2).value
    chk("rewrite: a re-struck target (median 560) reaches the expected price through the multiple",
        round(wv.cell(model_view._val_rows(wv)["tp"], 2).value, 6),
        round(((560 * 180.0 + 64000.0) / 13000.0 * eb - 64000.0) / 180.0, 6))

    # ---- plant by plant (PM, 2026-12-03: "Do both, but show a final total")
    fp = _fixture_plants()
    chk("plants: footed fixture accepted", crossfoot(fp), [])
    bad = cp(fp); bad["plants"][0]["gen_lt_mu"]["Q2FY26"] = 5500
    chk("plants: long-term generation above the total refused", len(crossfoot(bad)), 1)
    bad = cp(fp); bad["plants"][2]["copy_from"] = "delta"
    chk("plants: a copied plant naming no reported plant refused", len(crossfoot(bad)), 1)
    bad = cp(fp); bad["merchant"].pop("price_forecast")
    chk("plants: no forecast merchant price refused", len(crossfoot(bad)), 1)
    bad = cp(fp); bad["buckets"][1]["additions"]["techs"][0]["mix"]["value"] = 0.5
    chk("additions: mixes that do not sum to one refused", len(crossfoot(bad)), 1)
    bad = cp(fp); bad["buckets"][1]["additions"]["techs"][0]["plf_hist"].pop("Q3FY26")
    chk("additions: a technology with no year-ago PLF refused", len(crossfoot(bad)), 1)
    p2, p3 = tmp / "Plants_model.xlsx", tmp / "Plants_ov_model.xlsx"
    build(fp, p2)
    wp = load_workbook(p2)
    Rp = _rows(wp[SEG])
    for lab, i, v in (("Merchant price override", 4, 7.5), ("Beta: PLF override", 4, 0.95)):
        wp[SEG].cell(Rp[lab], FIRST_COL + i, v)
    wp.save(p3)
    recalc(p2.resolve()); recalc(p3.resolve())
    dup = {sh: sorted({x for x in labs if labs.count(x) > 1})
           for sh in (SEG, "P&L", "Cash flow", "Inputs")
           for labs in [[c.value for c in wp[sh]["A"] if isinstance(c.value, str) and c.value.strip()]]}
    chk("plants: no label repeats on a sheet (every reader finds a row by its label)",
        {sh: d for sh, d in dup.items() if d and sh != "Inputs"}, {})
    labs0 = [c.value for c in wb[SEG]["A"] if isinstance(c.value, str)]
    chk("no label repeats on the plain fixture's sheet either", sorted({x for x in labs0 if labs0.count(x) > 1}), [])
    # the layout (PM, 2026-12-03: "Get the summary at the top, keep the PM view and each plant specs lower")
    colA = [(c.row, str(c.value)) for c in wp[SEG]["A"] if c.value and c.row > 7]     # below the title rows
    head = lambda word: next(r for r, v in colA if v.startswith(word))
    h_sum, h_pm, h_det = head("SUMMARY"), head("PM VIEW"), head("DETAIL")
    ovr = [r for r, v in colA if "override" in v.lower() and r not in (h_sum, h_pm, h_det)]
    chk("layout: SUMMARY, then the PM VIEW, then the DETAIL, top to bottom",
        h_sum < Rp["TOTAL: EBITDA incl. other income"] < h_pm < h_det < Rp["Alpha: EBITDA incl. other income"], True)
    chk("layout: every override on the sheet sits in the PM VIEW", all(h_pm < r < h_det for r in ovr) and len(ovr) > 5,
        True)
    chk("layout: a plant's detail block is outlined (collapsible), the summary is not",
        (wp[SEG].row_dimensions[Rp["Alpha: contracted EBITDA"]].outline_level,
         wp[SEG].row_dimensions[Rp["TOTAL: EBITDA incl. other income"]].outline_level), (1, 0))
    chk("plants: no error cells after recalculation", (errors(p2), errors(p3)), ([], []))
    w2, w3 = load_workbook(p2, data_only=True), load_workbook(p3, data_only=True)
    v2 = lambda lab, i: val(w2, SEG, lab, i)
    chk("plants: the FINAL TOTAL equals the P&L's EBITDA + other income in every quarter",
        [round(v2("Check: TOTAL less the P&L's EBITDA + other income (zero in every quarter)", i), 6) for i in range(8)],
        [0] * 8)
    chk("plants: model PAT equals reported on every actual quarter",
        [round(val(w2, "P&L", "Check: model PAT less reported (actual quarters)", i), 6) for i in range(4)], [0] * 4)
    chk("plants: a reported plant quarter is the reported figure",
        (v2("Alpha: EBITDA incl. other income", 3), v2("Beta: EBITDA incl. other income", 1)), (1380, 270))
    fu = 1300 * 10 / 7800                                       # consolidated fuel / thermal generation, Q4FY26
    chk("plants: fuel cost per unit measured on the reported quarter, carried into the forecast",
        (round(v2("Fuel cost per unit", 3), 9), round(v2("Fuel cost per unit", 6), 9)), (round(fu, 9), round(fu, 9)))
    cpm = (1380 - 900 * (6.0 - fu) / 10) / 4000
    chk("plants: contracted EBITDA per MW measurable only where the merchant price is disclosed",
        (v2("Alpha: contracted EBITDA per MW, measured", 0) in (None, ""),
         round(v2("Alpha: contracted EBITDA per MW, measured", 3), 9)), (True, round(cpm, 9)))
    chk("plants: forecast contracted EBITDA = average MW x that per-MW base",
        round(v2("Alpha: contracted EBITDA", 5), 6), round(4000 * cpm, 6))
    mg5 = v2("Alpha: merchant generation", 5)
    chk("plants: forecast merchant EBITDA = merchant MU x (Merch_price - fuel cost per unit)",
        round(v2("Alpha: merchant EBITDA", 5), 6), round(mg5 * (6.5 - fu) / 10, 6))
    sh = sum(m / g for m, g in ((1000, 6000), (800, 5400), (800, 5500), (900, 6300))) / 4
    chk("plants: forecast merchant share = the mean of the measured quarters", round(v2("Alpha: merchant share of generation", 5), 9),
        round(sh, 9))
    d_e = val(w3, SEG, "Alpha: EBITDA incl. other income", 4) - v2("Alpha: EBITDA incl. other income", 4)
    chk("plants: Rs1 more on the merchant price adds exactly merchant MU x 1 / 10, contracted unmoved",
        (round(d_e, 6), round(val(w3, SEG, "Alpha: contracted EBITDA", 4) - v2("Alpha: contracted EBITDA", 4), 9)),
        (round(v2("Alpha: merchant generation", 4) * 1.0 / 10, 6), 0))
    chk("plants: a PLF override moves a plant with no merchant sales not at all (paid on availability)",
        (round(val(w3, SEG, "Beta: net generation", 4) - v2("Beta: net generation", 4), 3) > 0,
         round(val(w3, SEG, "Beta: EBITDA incl. other income", 4) - v2("Beta: EBITDA incl. other income", 4), 9)),
        (True, 0))
    chk("plants: the regulated plant's base is its mean EBITDA per MW", round(v2("Beta: contracted EBITDA", 5), 6),
        round(1000 * (300 + 270 + 250 + 320) / 4 / 1000, 6))
    chk("plants: a copied plant is nothing until its MW arrive, then earns its source's per-MW",
        (v2("Gamma: EBITDA incl. other income", 3),
         round(v2("Gamma: contracted EBITDA", 4), 6)), (0, round(v2("Gamma: operating capacity, average", 4) * cpm, 6)))
    chk("additions: the operating fleet is held (no forecast MW added)",
        [v2("Renewables: MW added", i) for i in range(4, 8)], [0, 0, 0, 0])
    chk("additions: a technology's FY27 MW = the plan x its mix",
        round(sum(v2("Wind added: MW added", i) for i in range(4, 8)), 6), round(2000 * 0.4, 6))
    chk("additions: a forecast PLF reads the technology's year-ago reported PLF (Q1FY27 -> 30%)",
        round(v2("Wind added: PLF", 4), 9), 0.30)
    chk("additions: hybrid PLF = the mean of wind and solar, same quarter",
        round(v2("Hybrid added: PLF", 5), 9), round((v2("Wind added: PLF", 5) + v2("Solar added: PLF", 5)) / 2, 9))
    marg = (900 + 1100 + 480 + 560) / (1000 + 1200 + 600 + 700)
    chk("additions: revenue = generation x contract tariff; EBITDA = revenue x the fleet's last-four-quarter margin",
        (round(v2("Solar added: revenue at Tariff_Solar", 6), 6), round(v2("Solar added: EBITDA incl. other income", 6), 6)),
        (round(v2("Solar added: net generation", 6) * 2.8 / 10, 6),
         round(v2("Solar added: net generation", 6) * 2.8 / 10 * marg, 6)))
    # ---- businesses, in numbers
    wzz = load_workbook(pz)                 # the PM's override, typed into the yellow row
    wzz[SEG].cell(Rz["Panels: EBITDA incl. other income override"], FIRST_COL + 7).value = 99
    wzz.save(pz)
    recalc(pz.resolve())
    chk("businesses: no error cells after recalculation", errors(pz), [])
    vz = load_workbook(pz, data_only=True)
    chk("businesses: every line still adds back to EBITDA + other income in every quarter",
        [round(val(vz, "P&L", "Check: buckets' EBITDA incl. other income less (EBITDA + other income)", i), 6)
         for i in range(8)], [0] * 8)
    chk("businesses: model PAT equals reported on every actual quarter",
        [round(val(vz, "P&L", "Check: model PAT less reported (actual quarters)", i), 6) for i in range(4)], [0] * 4)
    re4 = 1030 * (1 + 0.08 / 4)
    want_reg = (1030 + re4) / 2 * (50 + 52 + 51 + 53) / (995 + 1005 + 1015 + 1025)
    chk("regulated: Q1FY27 EBITDA = average regulated equity x the trailing-four yield",
        round(val(vz, SEG, "Wires: EBITDA incl. other income", 4), 4), round(want_reg, 4))
    chk("margin, fixed: Q1FY27 = the year-ago revenue x (1 + growth) x the typed margin",
        (round(val(vz, SEG, "Panels: revenue", 4), 4), round(val(vz, SEG, "Panels: EBITDA incl. other income", 4), 4)),
        (440.0, 52.8))
    chk("flat, yoy: Q1FY27 and Q2FY27 carry the year-ago quarters",
        [val(vz, SEG, "Elims: EBITDA incl. other income", i) for i in (4, 5)], [-20, -22])
    chk("an EBITDA override wins over the ratio",
        val(vz, SEG, "Panels: EBITDA incl. other income", 7), 99.0)
    chk("businesses: the summary's group line is the sum of its members, and sits above the PM view",
        ([round(val(vz, SEG, "Networks", i) - val(vz, SEG, "Wires: EBITDA incl. other income", i)
                - val(vz, SEG, "Panels: EBITDA incl. other income", i), 6) for i in range(8)],
         Rz["Networks"] < Rz["Panels: EBITDA incl. other income override"] < Rz["Panels: revenue"]), ([0] * 8, True))
    fy_ = [i for i in range(8) if fy_of(bz_qs()[i]) == bz.get("valuation_fy", "FY28")]
    want_val = sum(val(vz, "P&L", "EBITDA", i) + val(vz, "P&L", "Other income", i) for i in fy_)
    chk("the Valuation sheet's EBITDA is EBITDA + other income for the valuation year",
        round(vz["Valuation"].cell(7, 2).value - want_val, 6), 0)
    chk("forecast other income is the prefilled override", val(vz, "P&L", "Other income", 5), 222.0)

    print(f"ipp_model selftest: {'FAILED ' + str(fails) if fails else 'all checks passed'}")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path)
    ap.add_argument("--force", action="store_true", help="overwrite an existing workbook (loses its edits)")
    ap.add_argument("--recalc", action="store_true", help="open in Excel over COM, recalculate, save, check errors")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--rewrite-valuation", metavar="ENTITY",
                    help="rewrite the Valuation sheet of a live workbook through Excel (after a re-strike)")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.rewrite_valuation:
        return rewrite_valuation(a.rewrite_valuation)
    if not (a.config and a.out):
        ap.error("--config and --out are required")
    if a.out.exists() and not a.force:
        raise SystemExit(f"{a.out} exists and may carry your edits; pass --force to rebuild it")
    cfg = json.loads(a.config.read_text(encoding="utf-8"))
    info = build(cfg, a.out)
    print(f"wrote {a.out}: {info['quarters']} quarters, {info['actual']} actual")
    if a.recalc:
        recalc(a.out.resolve())
        bad = errors(a.out)
        print(f"recalculated in Excel; {len(bad)} error cells" + "".join(f"\n  {b}" for b in bad[:30]))
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

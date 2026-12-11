"""Power tab tracking series -> power_series table. Display only; scores nothing.

PM, 2026-12-10: "Let's work on the power tab. 2 major things we track: india
interest rates and power demand. You will find mahir mudra from nuvama's excel
for the daily demand. fetch rates from a single source." Then, after the IEX
test (11-Dec): "Yes, track all three".

    python packages/adapters/power_watch.py --all            # what refresh.py runs
    python packages/adapters/power_watch.py --nuvama         # Outlook -> staging -> load
    python packages/adapters/power_watch.py --load-nuvama F  # load a saved workbook
    python packages/adapters/power_watch.py --fbil                       # last 30 days, daily
    python packages/adapters/power_watch.py --fbil --since 2023-01-01 --weekly   # backfill
    python packages/adapters/power_watch.py --report
    python packages/adapters/power_watch.py --selftest

FOUR SERIES, TWO SOURCES
  demand_energy_mu   Grid-India energy met, MU/day      Nuvama daily file
  demand_peak_mw     Grid-India max demand met, MW      Nuvama daily file
  iex_dam_rs_kwh     IEX day-ahead average, Rs/kWh      Nuvama daily file
  india_10y_par      FBIL 10Y G-sec par yield, % (s/a)  FBIL, plain urllib

WHY ITS OWN TABLE, NEVER `prices`. Anything in `prices` becomes bridge-
shockable and a candidate for the store clock (series.latest_daily_date). A
yield or a demand print is neither a cost nor a realisation of any spec'd
name. Same wall as flow_series and estimates.

WHAT THE SENSITIVITY TEST FOUND (10-11 Dec 2026, scratch, not in the repo):
weekly returns of the 12 power names regressed on Nifty + the change in each
factor, Apr-23..Dec-26, HAC t. Demand and the 10Y add <=4% R2 over Nifty; IEX
is the best of the three (every name positive, t ~2 on NHPC, Tata Power, NTPC,
Waaree) but JSW Energy, the clearest merchant earner, shows nothing. So these
are TRACKED, not sized: the tab prints the series and no sensitivities.

NUVAMA. Mahir Moondra's "Daily Power Demand" mail (also "Weekly Power Demand",
which carries the same file) attaches "Power demand Supply April23 -
<Month>YY Final.xlsx". THE FILE IS CUMULATIVE from 2022-04-01, so a missed
morning loses nothing: the next file carries it. That is why this does no
in-process retry the way outlook_pack.py must. The workbook is broker content
and the remote is PUBLIC, so it is saved under data/staging/power/, which
.gitignore excludes (only top-level *.csv/*.json/*.tsv in staging are tracked).

Two traps in the `Daily` sheet, both met on the first read:
  * dates run ACROSS the columns, and the last four columns are a summary
    block ("YoY % CHANGE", then unlabelled numbers) whose header is not a date.
  * "Energy Met (MU)" appears TWICE: row 2 is the data, row 36 is a growth
    row full of #REF!. A dict built over all rows keeps the LAST one, and the
    first analysis read YoY demand growth of -1,537% off it. FIRST occurrence.

FBIL. Financial Benchmarks India (RBI's benchmark administrator) publishes the
day's G-sec valuation file, whose "Par Yield" sheet has tenor 10. No login.
  /wasdm/gsec/fetchfiltered?fromDate&toDate&authenticated=false -> published dates
  /wasdm/gsec/downloadPublished?date=YYYY-MM-DD                 -> that day's file
Files before ~2023 are legacy .xls (xlrd) at ~750KB; later ones .xlsx ~27KB.
investing.com answers 403, worldgovernmentbonds refuses a non-browser origin,
and FRED carries India's 10Y monthly only — so FBIL is the single source.
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import pathlib
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
DB = REPO / "data" / "ims.db"
STAGE = REPO / "data" / "staging" / "power"

DDL = """
CREATE TABLE IF NOT EXISTS power_series (
    series_id    TEXT NOT NULL,   -- demand_energy_mu | demand_peak_mw | iex_dam_rs_kwh | india_10y_par
    date         TEXT NOT NULL,   -- the day the value describes
    value        REAL NOT NULL,
    source       TEXT NOT NULL,   -- 'nuvama' | 'fbil'
    source_note  TEXT NOT NULL CHECK (length(trim(source_note)) > 0),
    captured_at  TEXT NOT NULL,
    PRIMARY KEY (series_id, date),
    CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]')
) STRICT;
"""

SERIES = {
    "demand_energy_mu": ("Energy Met (MU)", 2000.0, 9000.0, "MU/day"),
    "demand_peak_mw":   ("Max Demand (MW)", 100000.0, 400000.0, "MW"),
    "iex_dam_rs_kwh":   ("DAM-IEX Prices", 0.0, 25.0, "Rs/kWh"),
}
TEN_Y = "india_10y_par"
TEN_Y_RANGE = (3.0, 12.0)

SUBJECT_HINT = "Power Demand"            # 'Daily Power Demand' and 'Weekly Power Demand'
ATTACH_PREFIX = "Power demand Supply"
LOOKBACK_DAYS = 10
FBIL = "https://www.fbil.org.in/wasdm/gsec"
UA = {"User-Agent": "Mozilla/5.0"}


def connect(path=DB) -> sqlite3.Connection:
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    c.executescript(DDL)
    return c


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# --------------------------------------------------------------------------- Nuvama
def parse_nuvama(path) -> dict[str, list[tuple[str, float]]]:
    """{series_id: [(iso_date, value)]} from the workbook's `Daily` sheet.
    Raises on any structural or plausibility failure: ALL OR NOTHING."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    name = next((n for n in wb.sheetnames if n.strip().lower() == "daily"), None)
    if name is None:
        raise ValueError(f"no 'Daily' sheet (sheets: {wb.sheetnames})")
    rows = list(wb[name].iter_rows(values_only=True))
    hdr = rows[0]
    first = {}
    for i, r in enumerate(rows):          # FIRST occurrence; see docstring
        if r and isinstance(r[0], str) and r[0].strip() not in first:
            first[r[0].strip()] = i
    cols = [j for j in range(1, len(hdr)) if isinstance(hdr[j], dt.datetime)]
    if len(cols) < 365:
        raise ValueError(f"only {len(cols)} date columns")
    dates = [hdr[j].date() for j in cols]
    steps = {(b - a).days for a, b in zip(dates, dates[1:])}
    if steps != {1}:
        raise ValueError(f"date header is not consecutive days (steps {sorted(steps)})")
    out, problems = {}, []
    for sid, (label, lo, hi, _unit) in SERIES.items():
        if label not in first:
            problems.append(f"row '{label}' missing")
            continue
        r = rows[first[label]]
        pts = []
        for j, d in zip(cols, dates):
            v = r[j] if j < len(r) else None
            if v is None or (isinstance(v, str) and not v.strip()):
                continue                    # the newest day can be blank for a row
            if not isinstance(v, (int, float)):
                problems.append(f"{sid} {d}: non-numeric {v!r}")
                continue
            if not lo <= float(v) <= hi:
                problems.append(f"{sid} {d}: {v} outside {lo}-{hi}")
                continue
            pts.append((d.isoformat(), float(v)))
        if len(pts) < 365:
            problems.append(f"{sid}: only {len(pts)} values")
        out[sid] = pts
    if problems:
        raise ValueError("; ".join(problems[:8]) + (f" (+{len(problems) - 8} more)" if len(problems) > 8 else ""))
    return out


def load_nuvama(path, conn=None) -> dict:
    data = parse_nuvama(path)
    own = conn is None
    conn = conn or connect()
    note = f"Nuvama (M. Moondra) daily power file: {pathlib.Path(path).name}"
    now = _now()
    n = 0
    with conn:
        for sid, pts in data.items():
            conn.executemany(
                "INSERT OR REPLACE INTO power_series VALUES (?,?,?,?,?,?)",
                [(sid, d, v, "nuvama", note, now) for d, v in pts])
            n += len(pts)
    if own:
        conn.close()
    return {"rows": n, "last": {k: v[-1] for k, v in data.items()}}


def fetch_nuvama(save: bool = True) -> dict:
    """Save the newest Nuvama power file from Outlook. Reuses outlook_pack's
    PowerShell scan (cold-start handling, index iteration, error line), with
    this mail's subject, attachment prefix and file name substituted in."""
    import outlook_pack as op
    ps = op.PS
    for marker in ("__SUBJ__", "__PREFIX__", "metals_pack_", "__STAGE__", "__TARGET__"):
        if marker not in ps:               # a refactor of outlook_pack must fail loudly here
            raise RuntimeError(f"outlook_pack.PS no longer carries {marker!r}")
    today = dt.date.today().isoformat()
    ps = (ps.replace("metals_pack_", "nuvama_power_")
            .replace("__DAYS__", str(LOOKBACK_DAYS))
            .replace("__SUBJ__", SUBJECT_HINT)
            .replace("__PREFIX__", ATTACH_PREFIX)
            .replace("__STAGE__", str(STAGE))
            .replace("__SAVE__", "yes" if save else "no")
            .replace("__TARGET__", today)
            .replace("__WAITS__", "0")       # cumulative file: no retry needed
            .replace("__EXTRAWAIT__", "0")
            .replace("__EXTRA__", "0"))
    STAGE.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                       capture_output=True, text=True, timeout=180)
    return op.parse(p.stdout or "", p.stderr or "")


# --------------------------------------------------------------------------- FBIL
def _get(url: str) -> bytes:
    err = None
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(2 + 3 * k)
    raise err


def par10(blob: bytes) -> float | None:
    """Tenor-10 semi-annual par yield from one FBIL file (.xlsx or legacy .xls)."""
    if blob[:2] == b"PK":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(blob), data_only=True, read_only=True)
        name = next((n for n in wb.sheetnames
                     if n.lower().replace("-", " ").startswith("par")), None)
        if name is None:
            return None
        rows = wb[name].iter_rows(values_only=True)
    else:
        import xlrd
        b = xlrd.open_workbook(file_contents=blob)
        sh = next((s for s in b.sheets()
                   if s.name.lower().replace("-", " ").startswith("par")), None)
        if sh is None:
            return None
        rows = (sh.row_values(i) for i in range(sh.nrows))
    for r in rows:
        if r and isinstance(r[0], (int, float)) and abs(float(r[0]) - 10.0) < 1e-9:
            if isinstance(r[1], (int, float)):
                return float(r[1])
    return None


def fbil_dates(frm: dt.date, to: dt.date) -> list[str]:
    out = []
    d = frm
    while d <= to:
        e = min(dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1) - dt.timedelta(days=1), to)
        lst = json.loads(_get(f"{FBIL}/fetchfiltered?fromDate={d}&toDate={e}&authenticated=false"))
        out += [x["processRunDate"] for x in lst if x.get("processRunDate")]
        d = e + dt.timedelta(days=1)
    return sorted(set(out))


def weekly(dates: list[str]) -> list[str]:
    """The last published date in each ISO week."""
    wk = {}
    for s in dates:
        y, w, _ = dt.date.fromisoformat(s).isocalendar()
        wk[(y, w)] = max(wk.get((y, w), s), s)
    return sorted(wk.values())


def load_fbil(since: str | None = None, conn=None, quiet=False,
              thin_weekly: bool = False) -> dict:
    """Daily top-up by default (last 30 days). `thin_weekly` is the BACKFILL
    path: one file per week. A daily backfill was tried on 2026-12-11 and ran
    at ~30s a file (18 files in 10 minutes), i.e. hours of requests against a
    public benchmark site for a chart whose history reads the same weekly. So
    the store holds weekly prints before the first daily top-up and daily
    after it; source_note says which."""
    own = conn is None
    conn = conn or connect()
    have = {r[0] for r in conn.execute(
        "SELECT date FROM power_series WHERE series_id=?", (TEN_Y,))}
    frm = dt.date.fromisoformat(since) if since else dt.date.today() - dt.timedelta(days=30)
    pub = fbil_dates(frm, dt.date.today())
    # THE PUBLIC LIST LAGS ABOUT A WEEK. On 2026-12-11 fetchfiltered named
    # nothing after 12-04 while downloadPublished served 12-07..12-10 (7.29,
    # 7.28). Trusting the list alone would leave the 10Y a week stale every
    # day, and the stale flag would read it as a broken feed. So the daily
    # path also PROBES every weekday since `frm`; an unlisted day that answers
    # HTTP 500 (FBIL's answer for a Sunday, a holiday or today before the
    # evening release) is simply not out yet, never a failure.
    listed = set(pub)
    if thin_weekly:
        cand = weekly(pub)
    else:
        probe = [(frm + dt.timedelta(days=k)).isoformat()
                 for k in range((dt.date.today() - frm).days + 1)
                 if (frm + dt.timedelta(days=k)).weekday() < 5]
        cand = sorted(listed | set(probe))
    want = [d for d in cand if d not in have]
    tag = "weekly backfill" if thin_weekly else "daily"
    got, bad, unpublished = 0, [], 0
    for d in want:
        try:
            if d in listed:
                blob = _get(f"{FBIL}/downloadPublished?date={d}")
            else:
                try:   # one attempt: a 500 here is the ordinary "not out yet"
                    with urllib.request.urlopen(urllib.request.Request(
                            f"{FBIL}/downloadPublished?date={d}", headers=UA), timeout=60) as r:
                        blob = r.read()
                except urllib.error.HTTPError as he:
                    if he.code in (404, 500):
                        unpublished += 1
                        continue
                    raise
            v = par10(blob)
        except Exception as e:  # noqa: BLE001
            bad.append(f"{d}: {e}")
            continue
        if v is None or not TEN_Y_RANGE[0] <= v <= TEN_Y_RANGE[1]:
            bad.append(f"{d}: tenor-10 par yield {v!r} missing or implausible")
            continue
        with conn:
            conn.execute("INSERT OR REPLACE INTO power_series VALUES (?,?,?,?,?,?)",
                         (TEN_Y, d, v, "fbil",
                          f"FBIL GSec Base/Par Yield, tenor 10, semi-annual, {d} ({tag})", _now()))
        got += 1
        if not quiet and got % 50 == 0:
            print(f"  fbil {got}/{len(want)} .. {d} {v:.3f}", flush=True)
        time.sleep(0.3)
    if own:
        conn.close()
    return {"new": got, "asked": len(want), "failed": bad, "unpublished": unpublished}


# --------------------------------------------------------------------------- report
def report(conn=None) -> list[str]:
    own = conn is None
    conn = conn or connect()
    lines = []
    for sid in list(SERIES) + [TEN_Y]:
        r = conn.execute("SELECT COUNT(*), MIN(date), MAX(date) FROM power_series "
                         "WHERE series_id=?", (sid,)).fetchone()
        last = conn.execute("SELECT date, value FROM power_series WHERE series_id=? "
                            "ORDER BY date DESC LIMIT 1", (sid,)).fetchone()
        lines.append(f"{sid:18s} n={r[0]:5d} {r[1]} .. {r[2]}  last "
                     f"{last['value'] if last else '-'}")
    if own:
        conn.close()
    return lines


# --------------------------------------------------------------------------- selftest
def _selftest() -> int:
    import tempfile
    import openpyxl
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(("PASS " if cond else "FAIL ") + name)

    def book(dup_bad=True, gap=False, bad_val=None, days=400):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Daily"
        d0 = dt.datetime(2024, 4, 1)
        ds = [d0 + dt.timedelta(days=i + (1 if gap and i > 200 else 0)) for i in range(days)]
        ws.append(["Parameters", None] + ds + ["YoY % CHANGE", None])
        ws.append(["Max Demand (MW)", None] + [200000 + i for i in range(days)] + [0.1, 240288])
        ws.append(["Energy Met (MU)", None] + [4500.0] * days + [0.08, None])
        ws.append(["DAM-IEX Prices", None] + [5.0] * days + [0.7, None])
        if dup_bad:   # the second, broken "Energy Met (MU)" row of the real file
            ws.append(["Energy Met (MU)", None] + ["#REF!"] * days)
        if bad_val is not None:
            ws.cell(row=3, column=10, value=bad_val)
        f = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        f.close()
        wb.save(f.name)
        return f.name

    # acceptance: duplicate #REF! row ignored, summary columns ignored
    d = parse_nuvama(book())
    check("accept: first 'Energy Met' row wins over the #REF! duplicate",
          len(d["demand_energy_mu"]) == 400 and d["demand_energy_mu"][0][1] == 4500.0)
    check("accept: summary block past the dates is not read as a day",
          d["demand_peak_mw"][-1] == ("2025-05-05", 200399.0))
    # rejection: a gap in the date header
    try:
        parse_nuvama(book(gap=True)); check("reject: non-consecutive date header", False)
    except ValueError as e:
        check("reject: non-consecutive date header", "consecutive" in str(e))
    # rejection: implausible value (a GWh/MU slip) refuses the whole file
    try:
        parse_nuvama(book(bad_val=45000.0)); check("reject: energy outside range", False)
    except ValueError as e:
        check("reject: energy outside range", "outside" in str(e))
    # rejection: a text value inside the data row
    try:
        parse_nuvama(book(bad_val="n/a")); check("reject: non-numeric cell", False)
    except ValueError as e:
        check("reject: non-numeric cell", "non-numeric" in str(e))
    # load is all-or-nothing and idempotent
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    c = connect(tmp.name)
    load_nuvama(book(), conn=c)
    load_nuvama(book(), conn=c)
    n = c.execute("SELECT COUNT(*) FROM power_series").fetchone()[0]
    check("load: re-loading the cumulative file does not duplicate rows", n == 1200)
    try:
        load_nuvama(book(bad_val=45000.0), conn=c)
    except ValueError:
        pass
    check("load: a refused file writes nothing", c.execute(
        "SELECT COUNT(*) FROM power_series").fetchone()[0] == 1200)
    try:
        with c:
            c.execute("INSERT INTO power_series VALUES ('x','2026-01-01',1,'s','  ','t')")
        check("schema: empty source_note refused", False)
    except sqlite3.IntegrityError:
        check("schema: empty source_note refused", True)
    c.close()
    # FBIL par-yield reader, both formats' shapes (xlsx built here; tenor exact)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "G-Sec"
    p = wb.create_sheet("Par Yield")
    p.append(["Tenor (Year)", "YTM% p.a.(Semi-Annual)", "YTM % p.a.(Annualized)"])
    for t, y in ((9.75, 7.30), (10, 7.33), (10.25, 7.34)):
        p.append([t, y, y + 0.13])
    bio = io.BytesIO()
    wb.save(bio)
    check("fbil: tenor 10 read, not 9.75 or 10.25", par10(bio.getvalue()) == 7.33)
    wb2 = openpyxl.Workbook()
    wb2.active.title = "G-Sec"
    bio2 = io.BytesIO()
    wb2.save(bio2)
    check("fbil: a file with no Par Yield sheet returns None (refused upstream)",
          par10(bio2.getvalue()) is None)
    check("fbil weekly thinning keeps the LAST print of each ISO week",
          weekly(["2026-11-30", "2026-12-02", "2026-12-04", "2026-12-07"])
          == ["2026-12-04", "2026-12-07"])
    # the substitution guard against outlook_pack drifting
    import outlook_pack as op
    check("outlook_pack.PS still carries the markers this module substitutes",
          all(m in op.PS for m in ("__SUBJ__", "__PREFIX__", "metals_pack_", "__STAGE__")))
    print("ALL PASS" if ok else "FAILURES")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--nuvama", action="store_true")
    ap.add_argument("--load-nuvama")
    ap.add_argument("--fbil", action="store_true")
    ap.add_argument("--since")
    ap.add_argument("--weekly", action="store_true",
                    help="with --fbil --since: backfill one print per ISO week")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return _selftest()
    rc = 0
    if a.load_nuvama:
        r = load_nuvama(a.load_nuvama)
        print(f"nuvama: {r['rows']} rows, last {r['last']}")
    if a.nuvama or a.all:
        res = fetch_nuvama()
        kind, rest = res["kind"], res["rest"]
        if kind == "SAVED":
            r = load_nuvama(rest[1])
            print(f"nuvama: mail {rest[0]} -> {r['rows']} rows, last energy "
                  f"{r['last']['demand_energy_mu']}")
        elif kind == "NONE":
            # cumulative file: a quiet day costs nothing; the stored series stands
            print(f"nuvama: no power-demand mail in {LOOKBACK_DAYS} days")
        else:
            print(f"nuvama: Outlook unreachable: {'|'.join(rest)}")
            rc = 1
    if a.fbil or a.all:
        try:
            r = load_fbil(a.since, thin_weekly=a.weekly)
            print(f"fbil 10Y: {r['new']} new of {r['asked']} tried, "
                  f"{r['unpublished']} not published yet"
                  + (f"; FAILED {r['failed'][:3]}" if r["failed"] else ""))
            if r["failed"]:
                rc = 1
        except Exception as e:  # noqa: BLE001
            print(f"fbil 10Y: unreachable: {e}")
            rc = 1
    if a.report or a.all:
        print("\n".join(report()))
    return rc


if __name__ == "__main__":
    sys.exit(main())

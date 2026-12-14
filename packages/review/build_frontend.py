"""Front-end check - prove every route the page calls answers with today's data.

    python packages/review/build_frontend.py
    python packages/review/build_frontend.py --json

THERE IS NOTHING TO "BUILD". The page is `packages/web/app.html`, served live by
`packages/api/serve.py` straight out of `data/ims.db`, so it is current the moment
refresh.py finishes and no artefact needs regenerating. What CAN break is the
data behind a route: an endpoint that 500s, an empty peer group, an OI table that
stopped being written. The page shows those as a spinner or a blank panel, which
reads as "still loading" rather than "the source is dead" - the same
plausible-looking-nothing this repo keeps finding.

So this calls the engine IN-PROCESS, exactly as the API would, and reports what
the page will actually render. In-process deliberately: it needs no listening
socket, so it runs inside an unattended refresh whether or not the server is up.

WHY build_pillars_page.py IS NOT CALLED HERE, and should not be added. It renders
`packages/review/pillars.html` from `packages/review/_pillars.json` - and NOTHING
IN THE REPO WRITES THAT FILE. It has been frozen since 2026-08-21, so the step
the full-refresh skill used to call "rebuild the page" regenerates a page from a
stale snapshot every time and cannot show today's run. Wiring it into the refresh
would make a stale page look freshly built, which is worse than leaving it out.
Either give it a data builder or retire it; do not schedule it.

Exit code is nonzero when a route would fail or a live sector renders nothing,
so a broken front end shows red in status.json rather than only as a blank tab.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "packages" / "api"))

import engine            # noqa: E402
import tape as tape_mod  # noqa: E402

OUT = REPO / "data" / "refresh" / "frontend.json"


def check() -> dict:
    today = dt.date.today().isoformat()
    r: dict = {"as_of": today, "routes": [], "problems": [], "warnings": []}

    def route(name, fn):
        try:
            return fn(), None
        except Exception as exc:
            r["problems"].append(f"{name}: {type(exc).__name__}: {exc}")
            r["routes"].append({"route": name, "ok": False,
                                "detail": f"{type(exc).__name__}: {exc}"})
            return None, exc

    # /api/sectors - the top-level nav
    sectors, _ = route("/api/sectors", engine.sector_list)
    if sectors:
        live = [s["id"] for s in sectors if s["live"]]
        r["routes"].append({"route": "/api/sectors", "ok": True,
                            "detail": f"{len(sectors)} sectors, "
                                      f"{len(live)} live: {', '.join(live)}"})
        r["sectors"] = sectors

        # /api/sector?id=... - every tab must render something
        for s in sectors:
            d, _ = route(f"/api/sector?id={s['id']}",
                         lambda sid=s["id"]: engine.sector_detail(sid))
            if d is None:
                continue
            fresh = sum(1 for c in d["commodities"] if c["date"] == today)
            ok = d["n_priced"] > 0
            if not ok:
                r["problems"].append(
                    f"sector {s['id']}: NOTHING priced - the tab renders an "
                    f"empty table")
            r["routes"].append({
                "route": f"/api/sector?id={s['id']}", "ok": ok,
                "detail": f"{d['n_priced']}/{d['n_total']} priced, "
                          f"{fresh} dated today"})

        # /api/scores - the Bridge tab, one call per live peer group
        for pg in [g for s in sectors for g in s["peer_groups"]]:
            d, _ = route(f"/api/scores[{pg}]", lambda g=pg: engine.compute(g, 30))
            if d is None:
                continue
            n = len(d.get("rows") or d.get("entities") or [])
            ok = n > 0
            if not ok:
                r["problems"].append(
                    f"peer group {pg}: 0 rows - the Bridge tab renders empty")
            r["routes"].append({"route": f"/api/scores[{pg}]", "ok": ok,
                                "detail": f"{n} name(s), as_of {d.get('as_of')}"})

    # /api/oi - the Positioning tab. Its own table, and the one that went five
    # trading days stale unnoticed once already.
    oi, _ = route("/api/oi", engine.oi_snapshot)
    if oi is not None:
        dates = [x.get("date") for x in oi if x.get("date")]
        newest = max(dates) if dates else None
        age = ((dt.date.today() - dt.date.fromisoformat(newest)).days
               if newest else None)
        det = f"{len(oi)} name(s), newest {newest or 'EMPTY'}"
        if age is not None and age > 4:
            det += f" ({age}d)  <-- SOURCE MAY BE DEAD"
            r["warnings"].append(
                f"/api/oi: newest row is {newest}, {age} days old - the "
                f"Positioning tab renders, but on stale positioning. "
                f"freshness.py reports this too; it is a dead source, not a "
                f"broken route")
        elif age is not None:
            det += f" ({age}d)"
        if not oi:
            r["problems"].append("/api/oi: empty - Positioning renders nothing")
        r["routes"].append({"route": "/api/oi", "ok": bool(oi), "detail": det})

    # /api/tape - the Pair tab's charts
    tp, _ = route("/api/tape[composite]",
                  lambda: tape_mod.tape("composite", None))
    if tp is not None:
        series = tp.get("series") or {}
        # series[eid] is a dict; its "points" list is what the chart draws.
        # len(v) here counted the dict's KEYS and reported 40 for 5 names of 63
        # points each.
        pts = sum(len((v or {}).get("points") or []) for v in series.values())
        ok = len(series) > 0 and pts > 0
        if not ok:
            r["problems"].append(
                "/api/tape: no series - the pair chart and every mini chart "
                "render blank")
        r["routes"].append({"route": "/api/tape[composite]", "ok": ok,
                            "detail": f"{len(series)} name(s), {pts:,} point(s), "
                                      f"as_of_max {tp.get('as_of_max')}"})

    # /api/inputs and /api/guidance - the editable panels
    for name, fn in (("/api/inputs", engine.inputs_for_ui),
                     ("/api/guidance", engine.guidance_rows),
                     # the Results tab's default view (2026-09-22)
                     ("/api/results", engine.results_view)):
        d, _ = route(name, fn)
        if d is not None:
            r["routes"].append({"route": name, "ok": True,
                                "detail": f"{len(d)} row(s)"})

    # /api/results_board - the Results tab's sector preview board (2026-10-10).
    # An empty board is not a defect (a sector with no previews loaded), so
    # only an exception is; the row says how many houses and names it holds.
    bd, _ = route("/api/results_board", lambda: engine.results_board("it"))
    if bd is not None:
        r["routes"].append({"route": "/api/results_board", "ok": True,
                            "detail": f"it {bd.get('period')}: {len(bd.get('houses') or [])} "
                                      f"house(s), {len(bd.get('rows') or [])} name(s)"})

    # /api/book_factors - the Book's Factors sub-tab (2026-12-14). A history
    # shorter than the stored snapshots means a replay died silently.
    bf, _ = route("/api/book_factors", engine.book_factors)
    if bf is not None:
        nh = len(bf.get("history") or [])
        want_h = len(engine.book_snap_dates())
        fok = not bf.get("error") and nh == want_h and bool((bf.get("attribution") or {}).get("rows"))
        if not fok:
            r["problems"].append(f"/api/book_factors: {bf.get('error') or f'{nh} history rows, {want_h} snapshots'}")
        r["routes"].append({"route": "/api/book_factors", "ok": fok,
                            "detail": f"R2 {(bf.get('joint') or {}).get('r2')}, {nh} snapshots replayed"})

    # /api/book_analysis - the Book's Analysis sub-tab (2026-10-10). The roster
    # is the dictated legs (32 until PGEL_AMBER made it 33, 2026-10-25; 31 from
    # 2026-10-27, when the cash names DALBHARA and LTTS came off via
    # specs/book.yaml analysis_exclude, which expected_legs() honours), so a
    # count short of what the dictation names means specs/book.yaml and the
    # ticker map have drifted apart — a problem, not a quiet short list.
    ba, _ = route("/api/book_analysis", engine.book_analysis)
    if ba is not None:
        sys.path.insert(0, str(REPO / "packages" / "book"))
        import analysis as _analysis
        want = _analysis.expected_legs()
        n = len(ba.get("stocks") or [])
        ok = not ba.get("error") and n == want
        if not ok:
            r["problems"].append(f"/api/book_analysis: {ba.get('error') or f'{n} stocks, expected {want}'}")
        r["routes"].append({"route": "/api/book_analysis", "ok": ok,
                            "detail": f"{n} stocks, {ba.get('n_auto', 0)} priced automatically"})
        # /api/book_model - each stock's Excel model on its Analysis card
        # (2026-11-02). A model that fails to render, or that has never been
        # recalculated in Excel (formulas with no saved values), is a problem:
        # the card would show blanks that read as zeros.
        for ent in (ba.get("models") or {}):
            m = engine.book_model(ent)
            mok = not m.get("error") and not m.get("no_cache")
            if not mok:
                r["problems"].append(f"/api/book_model {ent}: "
                                     f"{m.get('error') or 'never recalculated in Excel; open it and save'}")
            r["routes"].append({"route": f"/api/book_model?entity={ent}", "ok": mok,
                                "detail": f"{m.get('file')}: {len(m.get('sheets') or [])} sheets, "
                                          f"saved {m.get('saved')}"})

    # /api/book's `var` block - the Book's Risk sub-tab (2026-10-25). Two
    # things fail it: an error, and pair contributions that do not add up to
    # the headline (the zero-share bug summed to $4,929 against $4,851). A
    # leg missing from ticker_map is excluded from the VaR, so it is a
    # problem too — that is how PGEL sat outside the map until 2026-10-25.
    bk, _ = route("/api/book", engine.book_view)
    if bk is not None and bk.get("as_of"):
        v = bk.get("var") or {"error": "no var block"}
        if v.get("error"):
            r["problems"].append(f"/api/book var: {v['error']}")
            r["routes"].append({"route": "/api/book (var)", "ok": False, "detail": v["error"]})
        else:
            h = v["headline"]
            gap = abs(sum(p["contrib"] for p in v.get("pairs") or []) - h["var"])
            um = [o["root"] for o in (v.get("excluded") or {}).get("unmapped") or []]
            ok = gap <= len(v.get("pairs") or []) and not um   # rounding: <=$1 a row
            if not ok:
                r["problems"].append(f"/api/book var: contributions off by ${gap:,.0f}"
                                     + (f"; unmapped {', '.join(um)}" if um else ""))
            r["routes"].append({"route": "/api/book (var)", "ok": ok,
                                "detail": f"{v['snap']}: 1d {h['confidence']:.0%} ${h['var']:,.0f} "
                                          f"({h['var'] / v['nav'] * 100:.2f}% nav), "
                                          f"backtest {v['backtest']['n']} days"})

    # /api/concall - the Results tab's Concall notes sub-tab (2026-10-08). The
    # notes live in the OneDrive vault, so an empty read is reported on the
    # route row but NOT raised as a problem: OneDrive signed out is a laptop
    # condition, and the sub-tab already says "none on file" per name.
    cc, _ = route("/api/concall", lambda: engine.concall_notes("tata_steel"))
    if cc is not None:
        n = len(cc.get("notes") or [])
        r["routes"].append({"route": "/api/concall", "ok": n > 0,
                            "detail": f"tata_steel: {n} note(s) from "
                                      f"{cc.get('folder') or 'NO vault folder'}"})

    # /api/cement_watch - the Overview banner. Checked like any other route, but
    # an EMPTY watch is not a problem: `no_data` is what a store with no sweep
    # yet correctly reports, and `calibrating` is the expected state for the
    # first fortnight. Only `error` is a defect, because that means the scrape
    # or the parse broke and the banner would be claiming nothing is happening.
    cw, _ = route("/api/cement_watch", engine.cement_watch)
    if cw is not None:
        state = cw.get("state")
        det = (f"{state}, {cw.get('n_days', 0)} capture(s), "
               f"{len(cw.get('regions', []))} region(s), "
               f"{len(cw.get('alerts', []))} alert(s)")
        if state == "error":
            r["problems"].append("/api/cement_watch: " + str(cw.get("note")))
        r["routes"].append({"route": "/api/cement_watch",
                            "ok": state != "error", "detail": det})

    # /api/morning - the Overview's morning brief. Missing or yesterday's
    # files are WARNINGS the payload itself carries (the tab renders them),
    # not route failures: on a fresh machine, or before the agent has run the
    # morning-brief skill, "no brief yet" is the correct state and the route
    # is doing its job by saying so. Only an exception is a defect.
    mo, _ = route("/api/morning", engine.morning)
    if mo is not None:
        det = (f"markets {((mo.get('markets') or {}).get('date')) or 'none'}, "
               f"brief {((mo.get('brief') or {}).get('date')) or 'none'}, "
               f"{len(mo.get('warnings') or [])} warning(s)")
        r["routes"].append({"route": "/api/morning", "ok": True, "detail": det})

    # /api/fo_basis - the Overview's Futures vs cash sub-tab (2026-10-25).
    # A store with no basis day yet is a problem: the bhavcopy step writes it
    # every morning, so an empty table means that hook broke.
    fb, _ = route("/api/fo_basis", engine.fo_basis_view)
    if fb is not None:
        okb = bool(fb.get("date")) and bool(fb.get("rows"))
        if not okb:
            r["problems"].append("/api/fo_basis: no futures basis stored")
        r["routes"].append({"route": "/api/fo_basis", "ok": okb,
                            "detail": f"{fb.get('date') or 'none'}, "
                                      f"{len(fb.get('rows') or [])} names, "
                                      f"{len(fb.get('expiries') or [])} expiries"})

    r["ok"] = not r["problems"]
    r["n_warnings"] = len(r["warnings"])
    r["n_routes"] = len(r["routes"])
    r["n_failed"] = sum(1 for x in r["routes"] if not x["ok"])
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = check()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(r, indent=2, default=str), encoding="utf-8")

    if a.json:
        print(json.dumps(r, indent=2, default=str))
        return 0 if r["ok"] else 1

    print(f"front end as of {r['as_of']}  ->  packages/web/app.html "
          f"(served live, nothing to rebuild)\n")
    # ---- IS THE RUNNING SERVER ACTUALLY SERVING THIS CODE? ----------------
    #
    # "served live, nothing to rebuild" above is true of the FILE and says nothing
    # about the PROCESS. serve.py imports engine at startup, so engine.SECTORS is
    # frozen in memory from whenever the server was launched.
    #
    # On 2026-08-26 the Steel tab still showed the "no spec" badge a full day
    # after steel went live. The server had been running since 8/25 15:17 and was
    # answering `Steel live=False, peer_groups=[]` while the code on disk said
    # otherwise. Every route answered, every check here passed, and the page was a
    # day stale — with this step's own output reassuring the reader.
    #
    # Same shape as the refresh light in CLAUDE.md: "a scheduled task that
    # silently stops looks exactly like a quiet market". A stale server looks
    # exactly like a sector with no spec.
    #
    # NOT FATAL. No server, or one on another port, is a normal state for a
    # headless run and must not fail the refresh.
    try:
        import urllib.request
        v = json.load(urllib.request.urlopen(
            "http://127.0.0.1:8770/api/version", timeout=5))
        if v.get("stale"):
            print("  !! THE RUNNING SERVER IS SERVING STALE CODE — restart it")
            print("       loaded at boot : %s" % v["boot"].get("newest_file"))
            print("       newest on disk : %s" % v["disk"].get("newest_file"))
            print("       the server imported %d modules; one is newer than the "
                  "process" % v["boot"].get("n_modules", 0))
            print()
        else:
            print("  server on 8770 is running the code on disk")
            print()
    except Exception:
        print("  no /api/version on 8770 — server absent, or older than this "
              "check (restart it once to enable staleness detection)")
        print()

    print(f"{'route':32}{'':4}detail")
    print("-" * 92)
    for x in r["routes"]:
        print(f"{x['route']:32}{'ok' if x['ok'] else 'FAIL':>4}  {x['detail']}")
    print()
    if r["ok"]:
        print(f"all {r['n_routes']} routes answer; every tab has something to render")
    else:
        print(f"{len(r['problems'])} problem(s) - a tab will render BROKEN:")
        for pr in r["problems"]:
            print(f"   {pr}")
    if r["warnings"]:
        print(f"\n{len(r['warnings'])} warning(s) - renders, but the data is old:")
        for w in r["warnings"]:
            print(f"   {w}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

"""Local API + static server. stdlib only — no install, no hosting.

    python packages/api/serve.py
    -> http://127.0.0.1:8765

Binds to 127.0.0.1 deliberately: this serves an editable view of the book's
research model and has no auth, so it must not be reachable off the machine.
"""

from __future__ import annotations

import json
import pathlib
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
WEB = REPO / "packages" / "web"
sys.path.insert(0, str(REPO / "packages" / "api"))

import engine  # noqa: E402
import tape as tape_mod  # noqa: E402
sys.path.insert(0, str(REPO / "packages" / "core"))
from code_fingerprint import fingerprint  # noqa: E402

# CAPTURED ONCE, AT IMPORT. That is the point — it records the code as it was when
# this process loaded it, so /api/version can be compared against the same
# function run fresh against disk. Computing it per request would make the two
# always agree and the guard useless.
BOOT_FINGERPRINT = fingerprint(REPO)

# 8765 is taken by the vault's existing node dashboard. Sharing a port does not
# error visibly — the other server just answers, and every request 404s as if
# the routes were wrong. Hence a distinct port AND a loud bind check below.
HOST, PORT = "127.0.0.1", 8770


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, default=str).encode(),
                   "application/json; charset=utf-8")

    def log_message(self, fmt, *args):
        pass                      # quiet; the console is for real output

    # ---------------- GET ----------------
    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html"):
                html = (WEB / "app.html").read_bytes()
                return self._send(200, html, "text/html; charset=utf-8")

            if u.path == "/api/scores":
                w = int(q.get("window", ["30"])[0])
                # Driven off engine.SECTORS rather than a literal pair of
                # groups. The two were hardcoded here, so adding steel to
                # SECTORS made it appear in the nav and stay absent from
                # /api/scores — the tab would render, the Bridge view would be
                # empty, and nothing would say why.
                return self._json({
                    pg: engine.compute(pg, w)
                    for s in engine.SECTORS for pg in s["peer_groups"]
                })
            if u.path == "/api/tape":
                # The PERSISTED tape. /api/scores recomputes the bridge live with
                # overrides applied; this one reads pillar_scores untouched. They
                # will disagree whenever an override is active or run_scores.py is
                # stale, and that is correct — the pair chart must show numbers
                # that were actually stored, or it describes a different system
                # from the one the review layer grades.
                p = q.get("pillar", ["composite"])[0]
                since = (q.get("since", [""])[0] or None)
                if p not in tape_mod.PILLARS:
                    return self._json(
                        {"error": f"unknown pillar {p!r}; "
                                  f"expected one of {tape_mod.PILLARS}"}, 400)
                # `groups` is a comma-separated peer_group list. Absent, the
                # tape returns every scored name — which is what made the Pair
                # tab identical on every sector until 2026-08-26.
                gs = [x for x in (q.get("groups", [""])[0] or "").split(",") if x]
                return self._json(tape_mod.tape(p, since, gs or None))
            if u.path == "/api/inputs":
                return self._json(engine.inputs_for_ui())
            if u.path == "/api/oi":
                return self._json(engine.oi_snapshot())
            if u.path == "/api/oi_history":
                eid = q.get("id", [""])[0]
                if not eid:
                    return self._json({"error": "id required"}, 400)
                return self._json(engine.oi_history(eid))
            if u.path == "/api/input_history":
                eid = q.get("id", [""])[0]
                if not eid:
                    return self._json({"error": "id required"}, 400)
                d = engine.input_history(eid)
                return self._json(d, 404 if d.get("error") else 200)
            if u.path == "/api/sectors":
                return self._json(engine.sector_list())
            if u.path == "/api/nav":
                return self._json(engine.nav_list())
            if u.path == "/api/overview":
                return self._json(engine.overview())
            if u.path == "/api/morning":
                return self._json(engine.morning())
            if u.path == "/api/fo_basis":
                return self._json(engine.fo_basis_view())
            # Read-only passthrough for filed company documents, so a
            # citation on the Company tab can link AT the PDF and its note.
            # Confined to data/companies/ AFTER normalisation - a path that
            # escapes the folder is refused rather than resolved.
            if u.path.startswith("/data/companies/"):
                rel = unquote(u.path[len("/data/"):])
                base = (engine.REPO / "data").resolve()
                tgt = (base / rel).resolve()
                if not str(tgt).startswith(str(base / "companies"))                         or not tgt.is_file():
                    return self._send(404, b"not found", "text/plain")
                ext = tgt.suffix.lower()
                ct = {".pdf": "application/pdf",
                      # .md as text/plain so a note opens in the tab rather
                      # than landing in Downloads.
                      ".md": "text/plain; charset=utf-8",
                      ".txt": "text/plain; charset=utf-8",
                      ".json": "application/json"}.get(ext,
                                                       "application/octet-stream")
                return self._send(200, tgt.read_bytes(), ct)
            if u.path == "/api/company":
                # slug is optional; engine falls back to the first company
                # (of the sector, when one is given) rather than erroring, so
                # a stale remembered slug cannot render the tab empty.
                return self._json(
                    engine.company_view(q.get("slug", [""])[0] or None,
                                        q.get("sector", [""])[0] or None))
            if u.path == "/api/flows":
                return self._json(engine.flows())
            if u.path == "/api/oi_bubbles":
                return self._json(engine.oi_bubbles())
            if u.path == "/api/oi_movers":
                return self._json(engine.oi_movers(
                    q.get("date", [None])[0], q.get("win", ["5"])[0]))
            if u.path == "/api/sector":
                sid = q.get("id", [""])[0]
                # est_date replays the consensus panel as of a past date
                # (engine validates; bad/future dates fall back to today)
                d = engine.sector_detail(sid, q.get("est_date", [None])[0])
                return self._json(d, 404 if d.get("error") else 200)
            if u.path == "/api/version":
                # What this PROCESS loaded, versus what is on disk right now.
                # build_frontend compares them; a mismatch means restart.
                now = fingerprint(REPO)
                return self._json({
                    "boot": BOOT_FINGERPRINT,
                    "disk": now,
                    "stale": now["newest_mtime"] > BOOT_FINGERPRINT["newest_mtime"],
                })
            if u.path == "/api/book":
                # the PM's actual positions, pair-wise (daily_review skill);
                # read-only — snapshots load via packages/book/book_io.py.
                # `date` replays a past snapshot (resolves to the latest
                # snapshot on or before it; engine.book_view documents why)
                return self._json(engine.book_view(q.get("date", [None])[0]))
            if u.path == "/api/book_index":
                # The book's equal-weighted long and short indices, from 2007
                # (PM, 2026-09-17). THIS REPLACED /api/book_ohlc and the first
                # /api/book_index; both are gone and neither should return.
                # Membership is frozen at specs/book.yaml index.freeze_before
                # and follows the snapshots after it — packages/book/
                # basket_index.py carries the rules and the selftest.
                d = engine.book_index(q.get("range", ["5y"])[0])
                return self._json(d, 404 if d.get("error") else 200)
            if u.path == "/api/book_analysis":
                # The Book's Analysis sub-tab (PM, 2026-10-10): per-stock
                # checklist + derived pairs. Read-only — entries arrive via
                # chat (packages/book/analysis.py --add), "chat first".
                d = engine.book_analysis()
                return self._json(d, 500 if d.get("error") else 200)
            if u.path == "/api/book_factors":
                # The Book's Factors sub-tab (2026-12-14): market / IT / metal /
                # size loadings, momentum and value tilts, their history at
                # every snapshot and the factor attribution since inception.
                d = engine.book_factors()
                return self._json(d, 500 if d.get("error") else 200)
            if u.path == "/api/book_model":
                # A stock's Excel model, rendered from its last save, for the
                # Analysis card (2026-11-02). `since` = the mtime the page
                # holds; an unchanged file answers {unchanged: true}.
                d = engine.book_model(q.get("entity", [""])[0], q.get("sheet", [""])[0] or None,
                                      q.get("since", [""])[0] or None)
                return self._json(d, 404 if d.get("error") else 200)
            if u.path == "/api/book_model_file":
                # The model file as last saved, as a download (2026-11-03).
                # Entity ids only (model_view.path_for), never a path.
                d = engine.book_model_file(q.get("entity", [""])[0])
                if d.get("error"):
                    return self._json(d, 404)
                self.send_response(200)
                self.send_header("Content-Type", "application/vnd.openxmlformats-"
                                 "officedocument.spreadsheetml.sheet")
                self.send_header("Content-Disposition", f'attachment; filename="{d["file"]}"')
                self.send_header("Content-Length", str(len(d["bytes"])))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(d["bytes"])
                return
            if u.path == "/api/guidance":
                return self._json(engine.guidance_rows())
            if u.path == "/api/cement_watch":
                return self._json(engine.cement_watch())
            if u.path == "/api/results":
                # The Results tab (2026-09-22): sector -> company -> quarter,
                # sell-side estimates vs the print. Both params optional;
                # engine falls back rather than erroring so a remembered
                # selection cannot render the tab empty.
                return self._json(engine.results_view(
                    q.get("sector", [""])[0] or None,
                    q.get("entity", [""])[0] or None))
            if u.path == "/api/results_board":
                # Results tab preview board (2026-10-10): one sector, one
                # quarter, every house side by side. Read-only.
                return self._json(engine.results_board(
                    q.get("sector", [""])[0] or None,
                    q.get("period", [""])[0] or None))
            if u.path == "/api/concall":
                # Results tab "Concall notes" sub-tab (2026-10-08): the vault's
                # AI Insights/<TICKER>_Concall/ notes for one name, read-only,
                # rendered the way the old vault dashboard rendered them.
                return self._json(engine.concall_notes(
                    q.get("entity", [""])[0] or None))
            return self._json({"error": "not found"}, 404)
        except Exception as exc:                    # surface, do not swallow
            import traceback
            traceback.print_exc()
            return self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)

    # ---------------- POST ----------------
    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "bad json"}, 400)

        try:
            if u.path == "/api/override":
                rid = engine.set_override(
                    body["entity_id"], body["scope"], body.get("item"),
                    body["field"], float(body["value"]),
                    body.get("note") or "", body.get("prev"))
                return self._json({"ok": True, "id": rid})
            if u.path == "/api/override/clear":
                engine.clear_override(int(body["id"]))
                return self._json({"ok": True})
            return self._json({"error": "not found"}, 404)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            return self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)


# ---------------- POST ----------------
# Write routes are narrow on purpose: this server is the book's research view
# and has no auth. The first, POST /api/kelly_edge (a Kelly edge typed on the
# Book tab), is GONE since 2026-10-22 — the edge is now the case agents' pair
# juice (packages/book/kelly.py agent_edges), so nothing on the page writes it.
#
# A write route, narrow (2026-10-05): the
# pair-grading call log — thesis, falsifier, conviction, expected 13w spread —
# appended to book_calls by packages/book/grading.py save_call, which refuses
# an empty thesis or falsifier. Append-only: a changed view is a new row.
#
# A THIRD (2026-10-06): an analyst's view on a quarter, typed on the Results
# tab — appended to results_analyst_views by results_io.save_view, which
# refuses an empty note, a number without a unit, or a unit that disagrees
# with the store. Append-only, withdrawals included.
#
# A FOURTH (2026-11-02), and it writes nothing: open a stock's Excel model in
# desktop Excel. It only ever opens a file model_view found under
# data/analysis/cases/, by entity id, and the server binds 127.0.0.1.
def _do_POST(self):
    u = urlparse(self.path)
    try:
        if u.path not in ("/api/book_call", "/api/analyst_view", "/api/book_model_open"):
            return self._json({"error": "not found"}, 404)
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 10_000:
            return self._json({"error": "bad body"}, 400)
        body = json.loads(self.rfile.read(n).decode("utf-8"))
        if u.path == "/api/book_model_open":
            d = engine.book_model_open(body.get("entity"))
            return self._json(d, 404 if d.get("error") else 200)
        if u.path == "/api/analyst_view":
            d = engine.results_save_view(body)
            return self._json(d, 400 if d.get("error") else 200)
        d = engine.book_save_call(body.get("pair"), body.get("thesis"),
                                  body.get("falsifier"), body.get("conviction"),
                                  body.get("exp_ret_pct"))
        return self._json(d, 400 if d.get("error") else 200)
    except Exception as exc:                      # noqa: BLE001
        import traceback
        traceback.print_exc()
        return self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)


Handler.do_POST = _do_POST


if __name__ == "__main__":
    import argparse
    import socket

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()

    try:
        srv = ThreadingHTTPServer((HOST, args.port), Handler)
    except OSError as exc:
        # Fail loudly. A silent bind failure here is genuinely dangerous: another
        # server keeps answering on the port and every request 404s, which reads
        # as broken routing rather than "this is not my server".
        print(f"cannot bind {HOST}:{args.port} — {exc}", file=sys.stderr)
        print(f"something else is already listening. Find it with:\n"
              f"  Get-NetTCPConnection -LocalPort {args.port} -State Listen\n"
              f"then re-run with --port <free port>.", file=sys.stderr)
        raise SystemExit(1)

    # Keep the Book tab's default payloads computed (engine.book_warm,
    # 2026-11-14): at boot, then every minute, recomputing only when an input
    # file or the DB moved. Without it the first click after any write waited
    # ~3s on VaR, Kelly and grading. A daemon thread, so ctrl-c still stops.
    import threading
    import time as _time

    def _warm_book():
        while True:
            engine.book_warm()
            _time.sleep(60)
    threading.Thread(target=_warm_book, name="book-warm", daemon=True).start()

    print(f"Investment Micro-System  ->  http://{HOST}:{args.port}")
    print("ctrl-c to stop")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")

# Investment Micro-System — read this first

Investment micro-system for a long/short book. Built from scratch starting
2026-08-15 for the PM (Rajvaibhav Yadav, PinPOINT Fund). Localhost only, no
hosting cost, no cloud.

```bash
cd C:\Users\rajvaibhav.yadav\Investment-micro-system
python packages/api/serve.py          # -> http://127.0.0.1:8770
python packages/pipeline.py           # dry run; --run to execute
python packages/score/run_scores.py   # compute + PERSIST all pillars
python packages/score/combined.py     # composite + pillar disagreement
python packages/core/db_state.py      # what is actually in the store
```

Remote: **https://github.com/rvy-pp/Investment-micro-system** — **PUBLIC**
(GitHub reports `visibility: PUBLIC`, checked 2026-10-23; this line said
"private" until then). Anything committed, commit messages included, is world-readable.
Push after any spec or override change — `data/` and `snapshots/` are ignored.

**`main` carries everything (PM, 2026-10-23: "from now on merge everything to
main").** After every `git push origin <branch>`, also `git push origin HEAD:main`;
if that is rejected as non-fast-forward, fetch, merge `origin/main` into the branch
and push both. Never force-push `main`. A side session or worktree is not done
until its branch is in `main` (`git rev-list --count origin/main..<branch>` = 0).
Why: on 2026-10-23 `main` was found stuck at 2026-09-07, 96 commits behind
`refresh/2026-09-07`. A fork of `main` had no `/concall` skill and no case agents,
and an `outlook_pack` fix from 7-Sep sat unmerged on a side branch.

**There is no `daily.py` and there must not be.** The deprecated vault system
has a `/daily` skill that ran for about a month; sharing that word would get the
two confused. The runner here is `pipeline.py`.

---

## THE OLD VAULT SYSTEM IS NOT THIS PROJECT

`OneDrive - PinPOINT\Obsidian Vault` contains a previous system — `/daily`,
knowledge cards, `Scoring/`, event-pipeline workflows. **The PM explicitly
called it trash and asked for a completely new system. Do not read it for
methodology, do not copy its scoring, do not run it.**

`Desktop\CLAUDE.md` documents that old system in detail and will auto-load if a
session starts from Desktop. **It is not relevant here.** Same for the two
memory entries about `/pm` and `Portfolio Management/`.

Three things from the vault ARE used, because they are *data*, not methodology:

| Path | Used for |
|---|---|
| `Broker Mails/*.md` | 44 dated digests — the extraction corpus |
| `Coverage/*/*/OI History.md` | futures OI, already computed daily |
| — | nothing else |

---

## The one inversion everything rests on

**The model extracts cited facts. Deterministic code scores them.**

The previous attempt had an LLM read broker prose and emit a score directly.
That produces numbers that are not reproducible, not decomposable and not
testable — which is why its output read as jargon rather than direction.

## Four pillars, deliberately not more

A ten-factor model overfits and goes rigid. The PM was explicit about this.

| | Question | Determines | State |
|---|---|---|---|
| **P1** ASP | What do they realise? | direction + size | scoring |
| **P2** Costs | What do they consume? | direction + size | scoring |
| **P3** Valuation | Is it already priced? | conviction | **scorer NOT built** |
| **P4** Guidance | Will they hit the quarter? | forward view | scoring |
| Gate | In flavour / out of flavour — can it express? | permission | schema only |

**Flows** is the fifth section, opened 2026-08-19 — investor sentiment, which
sectors are active, risk on / risk off, crowding. It is NOT a fifth pillar: it
never sets direction and never enters scoring. **F1 (the market-wide regime
read) is LIVE since 2026-09-02**: five Yahoo cross-asset series in the dedicated
`flow_series` table (never `prices`), 8 sign-pattern states + quiet + a windowed
flow-spell layer in `market_regime`, odds as empirical base rates over ten
years. **The tab leads with the ROLLING past week, updated every US session
(PM 2026-09-08: "update daily... show weekly trend but calculate past week on
a rolling basis")** — each session read as its own trailing 5-session window
on the weekly σ scale, superseding the 2026-09-03 Friday-week lead ("daily is
of no use"), which survives as the trend strip and the evidence base. The two
rulings agree: the unit is still a week, only the anchor moved off Friday.
Rolling states flip on 50% of sessions (median run 1) — the grade carries the
signal; forward evidence at this cadence samples STATE ENTRIES only (adjacent
readings share 4 of 5 sessions). India next-week evidence stays live
(`^NSEI`/`^CNXMETAL`/`^CNXIT` ride along in flow_series as evidence series,
never regime inputs). Daily still computes and persists (it feeds the spell
and the future review layer). Method frozen in `specs/flows.yaml`; evidence
via `regime.py --backtest` / `--weekly` / `--rolling-backtest`.
F2–F4 are still scoped only — read `docs/FLOWS.md` before touching
`sector_regime`.

P1+P2 is the margin bridge. `market_pct` is the field that does the work: a
captive input contributes ZERO to cost however far its market price moves.
That, not a coefficient, is why one alumina print moves NALCO up, VAML down and
Hindalco barely.

---

## Invariants — do not break these

1. **No number without a citation.** `observations.quote` and
   `guidance.quote` are NOT NULL with non-empty CHECKs.
2. **No intensity without provenance.** `economics.source_note` likewise.
3. **Silence changes nothing.** There is no decay anywhere. A quiet name shows
   rising `stale_days` and an unchanged score. Never add decay.
4. **Score the spread, do not spread the scores.** The curve is flat in the
   tails, so subtracting two scores understated a real 1.75pp gap as 0.09
   points. Pair score is `score(pct_long - pct_short)`.
5. **`base_ebitda` IS the beta.** If a modelled beta disagrees with the
   observed one, fix `base_ebitda` or accept the gap as a P3 effect. NEVER
   insert a fudge factor to make them agree.
6. **A proxy is never aliased to the thing it proxies.** SHFE zinc is
   `zinc_shfe`, never `lme_zinc`. Seaborne coal is `thermal_coal_seaborne`,
   never `thermal_coal_eauction`.
7. **Withhold rather than guess.** No score when `coverage_ok` is false; no
   broker action without a named broker; no row for a name not in F&O.

## Scoring

`score = 3.0 + 2.0 * sgn(x) * |x/k|^p / (1 + |x/k|^p)`, hill form, `p = 1.5`,
anchored so 5% of EBITDA reads 4.0 (hence `k = 0.05`). Config in
`specs/scoring.yaml`. Calibrate by moving the ANCHOR, not `k`.

P4 scores **linearly** (`1 + 4*confidence`) because a confidence is already a
bounded probability — squashing it again would distort it.

---

## The front end — built 2026-08-21, non-ferrous first

Double-click **`launch\Investment Micro-System.vbs`** (a Desktop shortcut points
at it). It refreshes the scores, starts the server on 8770 and opens the page —
about 18s cold. `launch\Stop.bat` frees the port; `launch\Update Now.bat` runs
the refresh where you can read it.

**A Claude Desktop scheduled task `daily-full-refresh` runs `/full-refresh` at
08:00 local daily (PM instruction 2026-09-11; it reversed the 2026-08-21 choice
of no scheduled task).** It is the desktop app's scheduler, not Windows Task
Scheduler — it fires only while the app is open (a missed run fires on next
launch) and needs the machine awake and logged in for Outlook. Its prompt lives
in `~/.claude/scheduled-tasks/daily-full-refresh/SKILL.md`; the skill files in
`.claude/skills/` stay the procedure. Known timing caveat: most broker mail and
the Kotak packs arrive 08:00–09:30 IST, so an 08:00 run leans on the
`outlook_pack.py --save` retry inside the skill and may brief on a thin sweep.
The launcher still refreshes on every double-click; `launch\Install Daily
Task.bat` (Windows Task Scheduler) remains written and unrun.
**`refresh.py`'s FIRST step starts the server if it is down or stale**
(`packages/api/ensure_server.py`, PM 2026-10-28, selftest 6). On 28-Oct the
page showed an error all day on healthy data: the server had last been
restarted from inside a Claude session, so it was a child of the desktop app,
and the app's 03:25 self-restart took it down. The step spawns `serve.py` through
WMI (`Win32_Process.Create`, parent WmiPrvSE.exe) so it lives outside the app's
process tree, never through Popen. **To restart the server by hand, run
`python packages/api/ensure_server.py`, not a bare `Start-Process`** — a server
started from a Claude shell dies at the next app restart. It never kills a
listener that does not answer `/api/version`. Output goes to
`data/refresh/serve_last.log`.

**And a Windows Task Scheduler watchdog runs it every 5 minutes and at logon**
(PM, same day: *"no manual intervention please"*). Task **`IMS API server
watchdog`**, registered by `ensure_server.py --install` under the PM's own
account, no admin, `pythonw` so nothing flashes. It covers what the refresh
step cannot: weekends (no `refresh.py`), a reboot, an app restart mid-day, and
an engine edit (a stale server is restarted within 5 minutes, so the "restart
the server after engine changes" chore is now automatic). It is NOT a Claude
Desktop task, because those fire only while the app is open. Healthy ticks
write nothing; every start, restart or failure appends one line to
`data/refresh/server_watch.log`. **`Stop.bat` now only stops the server for up
to 5 minutes**; to keep it down, `ensure_server.py --uninstall` first. The
spawn passes `ShowWindow 0`: without it the WMI-started cmd sat on the desktop
as a blank console, and closing that window killed the server.

**Weekends are MAIL ONLY (PM, 2026-10-27: *"only run mails"*).** On Saturday
and Sunday the 08:00 task runs mail-fetch and the morning brief (WITHOUT
`morning_markets.py`), re-exports the vault copy, commits the mail and brief
files and stops: no packs, no `refresh.py`, no scores. `engine.morning` treats
Friday's markets file as current on a weekend, so the Overview raises no
false warning. The procedure is the full-refresh skill's "Weekends: MAIL ONLY"
section. The day-end orchestrator also refuses weekends (see the orchestrator
section).

**RETIRED 2026-10-21 with the Auto tab — `vahan-afternoon` is PAUSED (not
deleted) and the Overview no longer reads `vahan_status.json`.** The paragraph
below is the history of what it did.

**A second task, `vahan-afternoon`, ran at 13:00 (+ jitter: 13:13) daily**
(PM, 2026-09-29: *"Lets do vahan update in the afternoon. Remove the process for
daily-refresh... Make sure the front-end gets updated again in the afternoon and
no error shows up in the morning"*). It only starts `packages/vahan_refresh.py
--detach`, which polls Vahan until filtered queries answer (every 15 min, up to
3h), then runs the Vahan share capture, SIAM wholesale and the vault-copy export,
and writes **`data/refresh/vahan_status.json`, never `status.json`**. Vahan
share and SIAM wholesale are OUT of `refresh.py` — four mornings running (26-29
Sep) Vahan refused every filtered query at ~08:10 and recovered by midday, so
the 08:00 run could only fail there. The Overview (`engine._vahan_run`) warns
only when TODAY's afternoon run failed, died mid-wait, or has not run by
`VAHAN_DUE` (17:00) — never in the morning. The desk page reads `vahan_share`
live and needs no refresh; the export is for the vault copy. A second start the
same day steps aside if a run succeeded or is still polling (`--force` overrides).

### Two halves of the API that must not be merged

| | reads | serves |
|---|---|---|
| `api/engine.py` | re-runs `bridge.py` in memory, **overrides applied** | Bridge, Inputs |
| `api/tape.py` | `pillar_scores` **as stored**, never recomputed | Pair |

They disagree whenever an override is active or `run_scores.py` is stale, and
that is correct rather than a bug: the pair chart must show numbers that were
actually persisted, or the chart and the backtest describe different systems.
The Inputs what-if loop needs the opposite, hence both.

### The pair chart scores the spread, and now so can P3

`specs/scoring.yaml` says the pair rule "will apply to the P3 and P4 scores too,
so do the same there." Nothing did until now. It needs each pillar's OWN k,
because each anchors on a different quantity — economics on 0.05 of EBITDA,
valuation on z = 1.0, mood on 2.0. Reusing k = 0.05 on a z-score would read a
1.4sd gap as a 28×-anchor move and pin the pair at 5.0. `tape.curves()` returns
them per pillar for exactly this reason.

Two pillars cannot be spread-scored, for different reasons the UI states
separately: **guidance** is linear (1 + 4·confidence) so the plain difference is
already exact, and **composite** stores `raw = NULL` so there is no single x to
difference at all.

**A correction to how invariant 4 is usually stated.** "The naive difference
understates" is true in the tails and false elsewhere — the relationship is not
one-directional:

| both legs at | naive | spread | |
|---|---|---|---|
| 11.0% / 9.25% | 0.100 | 0.343 | naive understates **3.4×** — the documented case |
| 5.0% / 3.25% | 0.312 | 0.343 | roughly agree |
| 3.0% / 1.25% | 0.412 | 0.343 | naive **overstates** |
| 4.65% / 4.33% | 0.053 | 0.032 | naive overstates 1.7× — hzl/vedl, today |

They agree exactly only when one leg sits at neutral. The honest statement is
the one the chart makes: **the naive difference depends on where the pair sits
on the curve; the pair score depends only on the gap.** That is the reason for
the rule, and it is stronger than "it understates". Both lines are drawn — solid
and faint-dashed — so the divergence is visible rather than asserted.

### What the chart refuses to draw through

A confirmed corporate action **breaks the price line**; each segment rebases to
its own start. Only VEDL 2026-04-30 is confirmed. The 15% jump scan finds eleven
more across the five names since 2011 and **all of them are real market moves** —
the COVID crash, the 2024 election result, the failed VEDL delisting. Those are
marked and drawn *through*. Auto-excluding them would erase exactly the relative
performance a pair chart exists to show; `CONFIRMED_ACTIONS` in `tape.py` is a
hand-verified allow-list and must stay one.

The break path **cannot fire on real data** — vedanta's scores begin 2026-05-01,
the day after the demerger — so it was verified by injecting a synthetic action
into a live window and checking the marker, the two segments and the rebase. Per
the GLOB lesson: a guard needs an acceptance test, not only a rejection test.

### Three things the UI says that the numbers cannot

- **Cross peer-group pairs are flagged.** `peer_group` is the scoring universe;
  the default pair is picked inside one group. Opening on hindalco/hindustan_zinc
  would have led with the comparison the schema exists to prevent.
- **hzl/vedanta on economics is flagged as degenerate**, per the standing finding
  that `pct_of_ebitda` divides the 63.4% stake straight back out. A flat line
  there is the arithmetic, not the absence of news.
- **The pair span shows which leg binds it.** economics advertises 1374 dates but
  a pair gets the intersection, and vedanta starts 2026-05-01 (post-demerger) and
  vaml at its 2026-06-15 listing. Without the note a five-year chart silently
  collapsing to three months reads as a broken query.

### The refresh light

`packages/refresh.py` writes `data/refresh/status.json`; the header renders it.
**A scheduled task that silently stops looks exactly like a quiet market** —
there is no decay here by design (invariant 3), so old scores and unchanged
scores are indistinguishable on the page. Staleness is counted in **trading
days**, or every Monday reads as two days old and the light gets ignored, which
is the only way an indicator can fail.

`refresh.py` is a strict subset of `pipeline.py`, and the subset is the point: it
does equity closes, corporate actions, preflight and score-and-persist, and it
**names the four things it did not do** on every run — Wind zinc, broker mail,
the metals pack and extraction, three of which no unattended process can do.

### The Book tab is cached; Positioning lives under Flows (2026-11-14)

PM: *"The frontend is too bulky to load, specially the book tab. Is it because
we have the excel loaded there?"* **It was not the Excel viewer** —
`/api/book_model` is fetched only on "View model", so the viewer STAYS (the
PM made removal conditional on it being the bottleneck). Measured in the
browser, the tab waited **3.3s on `/api/book`**, which recomputed VaR (46
snapshot replays), Kelly, grading and sector_rel on every visit and parsed
`specs/book.yaml` ~20 times with PyYAML's pure-Python parser. Two fixes in
`engine.py`, both commented at the site:
- **YAML:** inside the server process `yaml.safe_load` parses with libyaml's C
  parser, once per distinct text, and returns a deep copy (SafeLoader and
  CSafeLoader agreed on all 17 spec files before the switch).
- **`book_view` / `book_index` / `book_analysis` are cached on an input
  stamp** (`engine.book_inputs_stamp`): a hash of (path, mtime, size) for every
  file under `specs/`, `data/book/`, `data/analysis/`, plus `ims.db` and its
  WAL and today's date. A hash, not the newest mtime, so a DELETED file (Excel's
  `~$` lock file) still invalidates. `serve.py` re-warms the defaults at boot and
  every minute. Book tab 3,408ms → 70ms; Analysis 62ms; a touched spec
  recomputes on the next request (~2.7s), then caches again.
  **A new input that lives outside those roots must be added to
  `_BOOK_ROOTS`**, or the tab will serve a stale answer and nothing will raise.
  **The stamp reads the WAL by size and header, never its mtime, and a
  missing WAL counts as an empty one** (2026-12-14, PM: *"loading the book
  tab is taking too long"*). SQLite deletes `ims.db-wal` when the last
  connection closes and recreates it on the next open, so every read
  anywhere on the page changed the stamp. Each Book click then recomputed
  ~11s, and the minute-warmer re-ran ~25s (the Factors pane was 23s of it)
  holding the GIL against live requests. A real write still moves the stamp
  (tested both ways). `_book_memo` also holds a lock per key, so a click
  during a warm waits for that result rather than computing a second copy.
  The Factors pane itself went 23s -> ~6s with output byte-identical: one
  session grid per leg set, cut at each date, and the per-snapshot reads
  shared between history and attribution. Book tab after the fix: ~110ms,
  each sub-tab's data ~70ms.

Same day: *"remove the OI positioning from all sector tabs and just keep it in
the flows tab, make a sub tab called OI, the global flows in the second tab
(default open of flow tab will be OI page)"*. The sector bar's Positioning
button and `#s-pos` are gone. `loadPos(host)` renders into the Flows tab's
**OI** sub-tab, which is the default on every load (`FLOW_SUB` is deliberately
not stored in sessionStorage). The old Flows page is **Global flows**, rendered
on its first open because the bubble canvas measures its container and a hidden
pane measures zero. `/api/oi` is unchanged, so the vault copy needed nothing.

**The options chart is call/put OI BY STRIKE since 2026-11-15** (PM:
*"instead of the weighted average of the options OI, just simply have the
normal graph of call/put OI at each strike"*). The weighted-average-range
chart and its 60-session row mini are deleted from app.html. The row now
carries the front expiry's profile (calls above the line, puts below, futures
marked, strikes within 15%); the expanded chart is bars per strike within
20% of futures, with expiry tabs (front by default, or all pooled), PCR,
max-OI strikes and the IV line kept in its header, and the day's OI change on
hover. Data: **`fo_option_strikes`**, written by `fo_options.store` off the
same bhavcopy zip, **ROLLING at `STRIKE_KEEP` = 5 sessions** (~12k rows a
session; a year would be millions of rows to draw one chart). `fo_options`'
weighted columns still load and IV still comes from there. Both ride
`/api/oi` (`opt.strk`) and `/api/oi_history` (`strikes`), so the vault copy
needed no new route. `fo_options.py --selftest` covers the strike rows and
the prune (15 checks).

## The morning brief — the Overview's pre-market block (2026-08-30)

The Daily Overview opens with the overnight callout at the TOP (US, semis,
GIFT Nifty vs the Nifty close, Accenture/Cognizant with a reason) and closes
with broker-mail actionables at the BOTTOM, grouped by sector, every bullet
carrying its source so the mail is findable in Outlook. That ordering is the
PM's, set with the 2026-08-30 reskin (next section). Two dated files under
`data/morning/`, read by `/api/morning`, and the split is the mail-fetch/Wind
constraint again:

| file | written by | when |
|---|---|---|
| `markets_YYYY-MM-DD.json` | `adapters/morning_markets.py` — a refresh.py step | unattended, every launch |
| `brief_YYYY-MM-DD.json` | `.claude/skills/morning-brief` | agent-only — the mailbox is behind the M365 MCP; runs inside `full-refresh` as Step 1b |

**Neither writes to `prices` or anywhere in ims.db.** ACN or the SOX in
`prices` would become bridge-shockable — the same reason `estimates` exists
and cement_pack refuses its own Valuation sheet. Display only.

**GIFT Nifty is nseix.com's own site API** (`/api/market-rate?type=derivatives`,
plain urllib, no token — discovered by watching the SPA's XHR; the HTML is a
5KB shell). Rows arrive duplicated and carry two expiries: front contract =
**max volume, never first row** — on 2026-08-29 first-row was a 23-lot
back-month print against the Sep contract's 46,485. The pre-market number is
the GAP to the Nifty close (from `/api/nifty-market-rate`), and a >10%
gap fails a relative plausibility guard rather than rendering.

**The mail sweep is date-only** — `outlook_email_search` with no `query`
returns everything in the window (verified 2026-08-30), paged 25 at a time.
One agent per non-empty sector bucket summarizes actionables; quiet sectors
are LISTED, not omitted, and yesterday's files render as loud warnings via
`engine.morning()` — never as this morning's bullets. Bellwether "reasons"
need a dated on-entity source or they are `null`; the tab then falls back to
the top on-entity headline from the markets file, and an empty headline list
after the on-entity filter means NO SIGNAL, not "no move" (macro-fetch's
Yahoo-search lesson: the endpoint is entity-keyed, not a search engine).

### Results today — the first line of Broker mail (2026-10-28)

PM: *"something in the daily that prompts me the during market and post
market results for companies in our coverage ... It should be the first line
in daily mail report. Like: during market-a,b,c / post-market-c,d,e"*.
`packages/adapters/results_today.py` (selftest 24) writes
`data/morning/results_<date>.json`; `engine.morning` serves today's file only
(as `results`, warning when it is missing); app.html's `resultsTodayHtml`
puts it first under Broker mail; the morning-brief skill runs it every day,
weekends included, and leads its chat read with the same lines. Also a
refresh.py step, so a later double-click marks names that have filed.
- **The date** is NSE's event calendar (`/api/event-calendar`, plain urllib,
  no cookie), "Financial Results" purposes only, for the Futures-vs-cash
  coverage roster (grading's symbol map, 39 names) PLUS the PM's extended
  coverage (54 names, PM same day: "Add extended list"), 93 in all.
- **The extended list is READ LIVE from the desk spreadsheet**
  (`OneDrive - PinPOINT\Microsoft Teams Chat Files\Extended Paper Coverage
  1.xlsx`, sheet "Proposed Coverage"), never copied into the repo, because
  the remote is public. BBG tickers are not NSE symbols (KKC = CUMMINSIND),
  so each company NAME resolves against NSE's `EQUITY_L.csv`; an unmatched or
  ambiguous name is reported, never guessed (all 54 matched, all trade F&O).
  A missing or unreadable sheet is an error line; the core 39 still run.
  `GVT&D` must be URL-quoted or NSE reads `symbol=GVT`.
- **The timing is a habit, not a notice**: no source publishes it. It is the
  NSE times of the name's last four result filings: an "Outcome of Board
  Meeting" filed on one of the company's RESULTS meeting dates (NSE's
  per-symbol calendar), whatever its text says. JSW Energy, Supreme and UNO
  Minda word theirs generically ("outcome of the Board Meeting held on 22nd
  July"), and a text match missed half their prints. Text (financial results
  / Reg 33) is the fallback when that calendar fetch fails.
  Close is 15:30. Filings on non-sessions (fo_oi dates) are skipped: APL
  Apollo printed on two Saturdays. **A filing before 06:00 is the previous
  evening's meeting**, post-market: Amber's 00:40 and 02:26 read as
  "pre-market" until that was fixed. A tie prints "timing unclear". Today's
  habit is unclear for Hindalco, HZL, Jindal Stainless, NALCO, NMDC, Shree.
- Checked on its first day: KPIT, VAML and Vedanta were predicted during
  market and all three filed during market on 28-Oct.
- **The next session rides beneath** (PM, 2026-10-29: *"add tomorrow's
  result as well"*): `next` in the file, timed the same way on prints before
  that day, printed after today's lines and rendered under a rule as
  "Tomorrow · Fri 30 Oct". Friday's next session is Monday, so it also
  carries any weekend board meeting, labelled with its own day. Holidays are
  not known ahead, so "next session" is the next weekday.

## Futures vs cash — an Overview sub-tab (2026-10-25)

PM: *"In the daily tab, create a futures vs cash sub tab that updates daily at
day end for each stock in the coverage ... %premium/discount (in red) for this
month's future as well as the next and next to next."* The Overview now has two
`.btab` sub-tabs, **Morning read** (everything that was there, order untouched)
and **Futures vs cash**. `fo_basis` table ← `packages/adapters/fo_basis.py`
(8-check selftest) ← the same NSE bhavcopy zip fo_bhavcopy downloads (its
`store()` is hooked beside fo_options'); `engine.fo_basis_view` →
`/api/fo_basis`. Coverage is grading's sector + NSE-symbol map (30 F&O names);
the 9 coverage names without futures are listed under the table, not dropped.
Scores nothing, reaches neither `prices` nor `pillar_scores`.

- **CLOSE, never settle.** An untraded contract's settle is NSE's theoretical
  price: Kaynes, PGEL and APL Apollo's Dec all "printed" exactly +1.06% on
  23-Oct, the model rate. Zero volume renders `no trade`.
- **Thin is greyed** (< 100 contracts). Ambuja's Dec on 23-Oct traded 4 lots
  and printed below Nov; checked the same day, no record date or dividend
  before 29-Dec. The real Nov premium came from a ~42m-share Oct→Nov roll on
  22-23 Oct.
- **The glow** (PM, same day: *"just so that I remember to look"*): the
  Futures vs cash SUB-TAB pulses amber, and the cell is outlined, while any
  TRADED, non-thin contract sits at ≥ `fo_basis.GLOW_PCT` (3.0%) RAW premium.
  A thin or untraded print never lights it. The payload carries `alerts`.
  The top-level Daily Overview tab glowed too for an hour; the PM took it off
  ("make the sub tab glow only").
- **Day end:** NSE publishes ~18:00-19:00 IST, and fo_bhavcopy.load walks only
  to YESTERDAY, so `fo_basis.load` includes TODAY. The Claude Desktop task
  **`fo-basis-dayend`** runs it weekdays 20:00 and re-exports the vault copy;
  refresh.py's `F&O basis` step tops up whatever the evening missed. Its own
  step matters: on 2026-10-25 the `F&O bhavcopy` step died in `--map`
  (niftyindices HTTP 302, transient — 200 minutes later) before ever reaching
  `--load`. **Fixed the same day:** `--map` retries 3x, and a map that still
  fails keeps the stored map, runs `--load` anyway, and exits 1 with one line.
  A guard also refuses a map built off a 200-that-is-not-the-file (floors
  150 F&O / 400 N500 / 150 mapped), which would otherwise have rewritten every
  sector to `unmapped`. `fo_bhavcopy.py --selftest` covers both.

## The 2026-08-30 reskin — the vault dashboard's face on this system's data

PM instruction, verbatim intent: *"that front-end was way better and
sublime"* — meaning the OLD vault dashboard's LOOK, not its methodology
(which stays trash per the standing ruling). So the visual language of
`Obsidian Vault/Dashboard/index.html` was copied onto app.html; the data
layer did not move an inch.

- **The palette is the vault dashboard's, verbatim, and the page is
  DARK-ONLY** — GitHub-dark (#0d1117 / #161b22 / #30363d), applied by
  re-pointing the existing tokens. The light branch and both
  `prefers-color-scheme` blocks are deleted, not hidden; panels separate by
  1px border now, not shadow. The chart series palette keeps only its
  dark-stepped column — the ORDER is still the colourblind-separation
  safety mechanism, do not reorder it.
- **Component kit** (`.pgt`, `.meta-line`, `.panel`, `.callout`, `.pill`,
  `.plist` ▸ bullets, `.dwrap/.dbar` percentile bars, `.sechead`) matches the
  vault original's class behaviour and px values where they existed there.
- **Overview order is the PM's (re-cut twice, 2026-08-31):** title +
  meta-line, overnight callout, cement-watch line, broker mail, what-moved
  LAST (read the morning's words first, then the tape that should
  corroborate them). **Tiles, the Run panel and the Stale-feeds section are
  ALL GONE — "just warn me if something isn't executed."** The tab is
  EXCEPTION-ONLY on plumbing: a healthy run renders nothing about itself;
  failed steps (by name), stale feeds (by name and age), route problems and
  a yesterday's-run/brief date all collapse into one amber ⚠ line under the
  title. The full step record still lives in data/refresh/status.json — the
  page just stops re-printing it when it is green.
- **Mail bullets are INSIGHTS, not summaries (PM, 2026-08-31):** one
  sentence, ≤25 words, max 3 per sector, source line as the pointer into
  Outlook — the morning-brief skill carries the calibration example. The
  renderer does not truncate; the discipline lives at generation time.
  **Since 2026-09-18 each bullet also carries a `detail` block** — a
  ≤60-word summary plus 3–5 number-first points — and CLICKS OPEN into a
  drawer beneath itself, the what-moved commodity rows' grammar (PM: "similar
  functionality to a click and expand for the commodities below"). Native
  `<details>`, no fetch: unlike the price chart the payload is already on the
  page. **The collapsed bullet is unchanged, and that is the load-bearing
  part** — the drawer is a second layer, never licence to write a longer
  bullet, because the collapsed page is still the 08:00 read. A bullet with
  no `detail` renders flat and WITHOUT a caret (an empty drawer reads as a
  broken page; a missing caret reads as "the bullet is the whole mail"), and
  `detail.read` prints `snippet` when the drawer was built off the ~250-char
  preview rather than the body — provenance, not decoration. The sector
  agents now read the body of every mail they bullet (≤24 reads/run).
  `engine.morning()` needed no change: it passes the brief through verbatim
  and `_mark_repeated_bullets` only touches source/received/text. Run/brief staleness rides in the meta-line;
  frontend problems are a red hint line inside the Run panel; placeholder
  callouts live in the Book tab beside the numbers they qualify. The cement
  watch keeps a callout ONLY in its `live`-with-alerts state; `calibrating`
  stays one quiet line (an absent banner reads as "no move" — the one thing
  it does not mean).
- **The Book is its own top-level tab** ("The Book", between Daily Overview
  and Flows) — same `/api/overview` book block, new address. The PM plans to
  rework it; the Overview is the morning read.
- **Positioning is the vault's viewOI, ported, then cut to ONE horizon
  (PM, 2026-09-15):** tiles, buildup pill, percentile number-over-bar, the
  z+% Mag cell, per-sector grouping, status pills (OI is T-1 by design, so
  ≤2d = Live). `/api/oi` rows carry `sector` and `name` from the specs for
  the grouping. The 15d buildup, 15d percentile and the day OI/price delta
  columns are REMOVED — "adds no value", only the 3m read stays. **The 3m
  percentile is computed by `vault_oi.py` as the raw rank of today's OI over
  the last 63 table rows, NOT copied from the vault frontmatter.** The
  vault's `percentile_3m` is expiry-cycle-normalised (rank of OI / own-cycle
  median), which put Coforge at 95th while its OI sat 8.6% below the 3m
  median with a -0.7σ z-score in the same block, and 10 of 31 names on the
  wrong side of 50. The stored columns `oi_percentile_15d`, `oi_chg_pct`,
  `price_chg_pct` still load (data, cheap); they just are not rendered.
  **Dalmia is OUT of OI tracking (PM, 2026-09-15: no longer in F&O)** —
  unmapped in `vault_oi.NAMES`, its `oi` rows deleted; scoring untouched.
- **IT is OI-ONLY (added 2026-08-31, PM instruction):** 13 names mapped in
  `vault_oi.NAMES` (12 F&O + LTTS not_in_fno), no specs, no pillars, no
  Book rows — `vault_oi.UNMODELLED` ensure-inserts their `entities` rows
  (kind company, sector 'it', NO peer_group, so invariant 7 keeps them out
  of every scoring path) purely to satisfy the oi FK and give the
  Positioning tab a label. The vault fetcher was already pulling all 13
  daily; only the load-side map was missing. `engine.oi_snapshot` resolves
  sector/name as specs -> entities table -> "other".
  **Amended 2026-09-01 — IT still scores NOTHING, but it is no longer
  OI-only.** PM: "rather than scoring, we will look at 1 year forward p/e
  ratios." IT now has its own sector tab whose content is the consensus
  forward-P/E panel (scatter vs growth + table, with a 1-yr/2-yr horizon
  toggle — the 2-yr side is Bloomberg's blended 24-month multiple,
  hand-captured from terminal screenshots via `adapters/bbg_pe2y.py`, since
  no fetchable source carries FY29), fed by the same daily
  `yahoo_estimates` capture as EMS and by closes in `prices` (13 tickers in
  `yahoo_prices.CANDIDATES`; LTIMindtree is **LTM.NS** — the company renamed
  itself "LTM Limited", which is why every old-name search returned nothing;
  PM supplied the ticker 2026-09-02, cross-checked against BSE 540005.BO).
  Still no specs, no peer_group, no pillars — `consensus_panel` falls back
  to the `entities` table for the roster, and its display sub-groups
  (`est_groups` in the SECTORS entry) are the vault coverage convention,
  not scoring universes. `packages/review/it_forward_pe.py` is the
  standalone cross-section; the panel relaxes the PEG growth floor for
  display only (`compute_row(require_growth=False)`) because TCS, Infosys
  and Wipro all grow under 5% FY27→FY28 and their multiples are still the
  point.

**Preflight rule 2 was corrected the same day, and it was a real blocker:**
the morning refresh HALTED because the four EMS names carry a `peer_group`
and deliberately zero bridge lines, and the rule demanded a `base_ebitda`
that nothing divides by. It now requires base_ebitda only where lines exist
("bridged", not "scoreable"); the lineless state stays visible as a warn.
The halt had cost the whole day's scores for every sector — a guard written
for bridged sectors firing on the first unbridged one.

## The Book tab is the PM's ACTUAL book — `daily_review`, 2026-09-05

The promised rework landed: the tab now leads with the PM's real IMS
positions, pair-wise, and the model-scores table is demoted to a "model view"
section beneath. Driven by the **`daily_review` skill** — on demand, on days
the PM wants, entirely OUTSIDE `refresh.py`/`pipeline.py`. Flow: PM uploads
the day's IMS snapshot → the skill transcribes it into
`data/book/staging/YYYY-MM-DD.json` → `packages/book/book_io.py --load`
persists and computes → `/api/book` (engine.book_view) → the tab. Then the
review conversation: thesis / sizing / add / trim per pair, verdicts recorded
in `book_pair_reviews` + `data/book/reviews/`.

**The two things the company IMS cannot show, which is why this exists:**

1. **Pairs.** The IMS lists positions singly; the PM tags each with a pair
   name ("IT 5") and a tag can carry MORE than two legs. Display is one line
   per pair — inception, days on, legs, chained P&L, day P&L, gross MV.
2. **Rollovers.** Bloomberg contract tokens (`=U6`) reset at expiry and the
   IMS P&L column resets with them. `book_io` strips the token to a stable
   root and CHAINS P&L: contract change between snapshots freezes the old
   contract's last-seen P&L into `realized`; total = frozen + live.

**The input format is settled — it is `/pm`'s** (2026-09-06, first real
snapshot loaded the same day: 04-09-2026, 32 positions, 14 pairs, all legs
mapped). The export is the tab-separated IMS paste specified in the vault's
`Portfolio Management/IMS-Spec.md` (PM-confirmed 2026-08-09): sector
aggregate rows, position rows, the N.A. bucket (closed positions' realized
P&L + currency/rollover/fixed costs — the operation's cost of carry, zero MV
by construction), a book-total row. Numeric tail after LONG/SHORT is always
`MV% βMV% DTD DTD% DTD_trading MTD YTD MTD% YTD% GMV%` (USD; % of NAV). The
Cost column is being dropped from the export; the parser takes both shapes.
**NAV is derived per snapshot** (`DTD ÷ DTD%`, median), never hardcoded —
$3,000,965 on 04-09. `book_io.py --parse` stages and loads in one step, and
its **cross-foot against the export's own total row is the transcription
guard** (MV/GMV to 1e-9, P&L to 2¢) — a dropped or mangled line refuses.

**Invariants of the chain, each tested in `--selftest`:**

- **A snapshot is the FULL book.** Absence from a snapshot = closed. That is
  how re-entries are detected — so the skill must never load a partial
  paste (phantom exits are silent).
- **Segment splits key on STORED SNAPSHOT DATES, never calendar days.** The
  tool runs on demand; a quiet fortnight between runs must not split a
  continuously-held contract and double-count its P&L. The first draft used
  a 10-calendar-day rule and had exactly that bug.
- **The chain basis is the IMS's per-ticker YTD PNL column, never
  recomputed** — no lot sizes or multipliers exist here, per the
  silent-arithmetic rule. A YEAR BOUNDARY also splits a segment: YTD resets
  Jan 1 with no ticker change on cash lines (futures never span it).
- **`gap_risk`** flags a roll observed across a snapshot gap > 7 calendar
  days: the dying contract's final P&L may be under-captured. Flagged, not
  "corrected".
- **ASSUMED, VERIFY ON THE FIRST OBSERVED ROLL:** a fresh contract's YTD
  starts near zero (the old contract's realized P&L falls into N.A.). If the
  new ticker ever CARRIES the old P&L, the chain double-counts. Evidence so
  far: KAYNE opened in-window shows DTD == MTD == YTD exactly.
- Options (`XXXX IS MM/DD/YY C1000 Equity`) have no `=` token → each series
  its own root, matching the PM's no-delta-netting instruction in IMS-Spec.

### The money column is YTD, and it is OUR ledger — 2026-09-18

PM: *"instead of the Day $ that you directly pick from what I input, replace
it with YTD $, which you calculate daily. The input I give expires after
rolling."* So the Book tab's `day` column is GONE and `pnl_ytd` sits in its
place, computed by `book_io._ytd_leg`.

**It is seeded ONCE from the IMS YTD column and thereafter only ever advanced
by an INCREMENT.** That is the whole mechanism: a column that resets cannot
reset a number it is no longer being read into. Four increments, each chosen
against a specific failure:

| situation | increment | why that one |
|---|---|---|
| same contract | Δ of the cumulative YTD | cumulative, so it spans sessions never snapshotted |
| **roll** | the **DAY** figure | not a level, so it cannot reset — and cannot double count |
| reopen after an absence | the new ticker's YTD | its own accrual; covers more than one day |
| 1 January | **resets** | that is what YTD means |

**DO NOT "simplify" this by summing the day column.** Measured on the live
book the day-sum is **+4,124.78** against a true **+3,774.02** — a 350.75 hole
that is exactly **Monday 2026-09-14, an NSE session with no snapshot**. The
ledger absorbs such a session whole at the next paste; a day-sum loses it
permanently and silently. This is the SILENT_BUGS shape: the wrong number is
plausible and nothing raises.

**The roll bridge is the DAY figure specifically because of the standing
ASSUMED-AND-UNVERIFIED note above.** If a fresh ticker ever CARRIES the old
contract's P&L, `_chain_leg` freezes the old YTD and then adds a new YTD that
already contains it — a double count. A day figure cannot do that. The
selftest proves the divergence rather than asserting it: on a fixture where
V6 carries U6's 5,000, the chain says **10,200** and the ledger says **5,200**
and raises a flag. `pnl_total` (since inception) is left alone; the two are
IDENTICAL today (4,523.52, reconciling to the raw IMS YTD sum) and diverge
only at a roll or the year boundary.

**Flagged, never corrected.** A roll whose YTD and day figure disagree by more
than `YTD_ROLL_TOL`, or any year seam, lands in `ytd_flags` → a `ytd?` chip on
the pair and a printed line in `--report`.

**The `mtd` column is gone — it is now "60d vs sector" (PM, 2026-10-21: *"MTD
is useless. Put it in commas like: TCS: +xx.x%, INFY: -yy.y%"*).** One line per
pair, longs first: each leg's rolling 60-calendar-day move (90 for an hour,
then *"make it 2 instead of 3 months"*) minus β × the
equal-weighted move of the OTHER live F&O names in its sector (grading's
sector map and fo_oi universe, so "sector" means the same thing as in pair
grading). β comes from the 250 sessions BEFORE the window, so the move being
explained cannot set its own beta; under 60 sessions it defaults to 1.0,
flagged (VAML). The hover gives stock = sector + own, which sum exactly.
`packages/book/sector_rel.py` owns it (selftest 12). The live view runs to the
latest close, not the snapshot date; a replay runs to its own date. **Mining's
basket is ONE name** (COAL ↔ NMDC), so those two read each other back; the
hover flags any basket under 3. The strip's `mtd · ims` cell stays.

**Two silent bugs in the split, fixed 2026-10-22** (SILENT_BUGS entry 13).
First, the stock and the basket were paired day by day, so a session the
STOCK lacked dropped out of the basket. LTIMindtree has no 21-Oct close (a
Yahoo hole), so the IT rally that day vanished from its "sector": 7 days read
sector −0.0 / own +1.4 while every peer was up 5–9%, and the 60-day own move
read −3.4 against a true −6.4. Both sides now run between common dates of the
stock's closes and the basket's compounded LEVEL. Second, a basket day now
needs a quorum of half its members, the `basket_index` rule. With only the two
pair legs' intraday bars loaded, each leg's "sector" had been its own partner.

### Pair check — why did a leg move? (2026-10-22)

PM: *"Add these 5 + 2 blind spot checks. If I ever [ask about] a pair, this
should be checked and told."* The **`pair-check` skill** runs on any question
about a dictated pair, and inside daily_review for every pair discussed.
`packages/book/move_check.py <PAIR>` (selftest 19, read-only) runs five data
checks per leg over 7 and 30 calendar days:
- **sector:** `sector_rel.split`, own move vs sector;
- **consensus:** Yahoo FY+1/FY+2 EPS change;
- **mail:** brief bullets, staged mail, house estimates and analyst views naming the stock;
- **positioning:** OI change vs price, the four-way build-up read;
- **read-across:** ACN/CTSH for IT, the sector's top movers, peer result bullets.

It prints a reading: *moved with its sector* / *stock-specific, with information* /
*positioning only* / *unexplained so far*. It **never says noise**.

The two blind spots are not in the store and are done by hand each time:
**NSE block/bulk deals**, and **conference / analyst-meet commentary**
(company-specific mail search plus news). A skipped one is said to be skipped.

Both legs are measured to the SAME close. When a leg or its sector lacks the
latest bars, the pair is aligned to the last close all of them share, and the
report says so.

**The trap the name matcher carries:** "LTM" is LTIMindtree in the mail corpus
(10 of 10 measured hits). But TechM's own notes use "LTM TCV" for last twelve
months, so a metric-word disqualifier keeps TechM news from counting as
LTIMindtree's.

The rule it serves, agreed the same day: Kelly size ∝ (target ÷ price − 1),
floored at zero and capped per pair. **Re-mark the target only on information,
never on price.** The check is what tells you which one a move was.

**It advances only when a snapshot is loaded.** It recomputes from every
stored snapshot on each request, but `refresh.py`/`pipeline.py` never write a
`book_*` table, so on a day the PM pastes nothing the tab correctly shows the
last snapshot's YTD. Marking to market from `prices` instead was considered
and REJECTED: it needs a per-contract multiplier, which this system
deliberately does not have (see the chain-basis rule above).


**The Positions table is ONE ROW PER STOCK since 2026-12-14** (PM: *"the
book tab is not working out ... instead of pairs, do individual stocks now
with direction depicted as red and green for short long"*). `engine` builds
`stocks` from the book's own legs, WHOLE (never apportioned, so the rows sum
to the book: total ties to the IMS total row). The side is the HELD side.
Green = long, red = short. "since entry" is the POSITION's move (a falling
short reads positive). The sector heading is the group of the first pair in
force naming the stock. app.html's `stockSections()` draws it;
`bookSections()` (the pair table below) is kept only as the fallback for a
payload with no `stocks`. **Pairs still drive everything else**: Kelly, VaR,
Analysis, the case agents and grading read `view`, untouched. The pair text
below describes that layer.

**A stock row's ytd is IN PLAY only; booked profit is the "booked · closed"
row** (PM, same day: *"put the booked profit in the closed row and the active
in the normal list with whatever is made on the current gross, use average
costing"*). `book_io.booked_walk` (selftested) walks each instrument's lot
counts over this year's snapshots: the open P&L U rides with the lots, a cut
from n to m lots books U x (n-m)/n, an add or a roll books nothing, an exit
books all, a flip books the old side. No fill prices or lot sizes: only the
IMS P&L and the lots (MAX per day over contracts, because mid-roll the IMS
lists both). A cut is priced at the first snapshot showing fewer lots. P&L of
contracts closed before 04-Sep sits in play and is booked only in proportion
at a cut. Closed options on a held name are booked whole. The booked row opens
into one line per name: exited names plus what cuts booked on names still
held. Rows + hedges + booked + n.a. still tie to the IMS total row.
**Closed contracts attach to the live leg by ROOT across every tag** (was:
inside their own tag). The 24-Nov retag had left Coforge's rolled contracts
unmatched and, in the carried path, counted eight names' live Dec contracts
again at their 23-Nov YTD (+2,339 in closed, out of N.A.); the total still
tied, so only the split showed it.

**Pairs are DICTATED, not derived — `specs/book.yaml pairs` (PM, 06-09-2026,
names verbatim).** The IMS pair tags ("IT 5") are coarser clusters and stay
internal (the chain and the store still key on them); the page renders the
PM's 20 pairs under the PM's sector headings, in dictation order. A leg may
serve several pairs (TCS long backs the INFO, WPRO and HCLT shorts; DIXON
short backs three longs) — engine.book_view apportions a shared leg's
DOLLARS across its pairs by the gross of the OPPOSITE side of each pair, so
the pair dollars sum exactly to the book (verified: 749.5 vs 749.52).
Price-%s are never apportioned; the pair's % is SINCE ENTRY — mean(long
legs' price moves) − mean(short legs'), each leg anchored on **the OPEN of
its entry day** (PM rule 2026-09-07: "the purpose is to see if the pair has
worked out in thesis" — the IMS avg cost blends adds and pre-capture
history, so it answers a different question). Opens live in
`book_entry_anchors`, fetched once per streak by `book_io
--fetch-anchors` (auto-run after every load) from the same Yahoo chart
endpoint as the closes, and REFUSED unless the fetched close matches the
stored `prices` close to 0.5% — the wrong-symbol guard. Fallback when no
open could be fetched: IMS avg cost, then the entry-day close; the leg
hover names which. **The anchor date is fixed at the day entered and
survives resizes and pair-tag changes; it resets only on a direction flip
or a day out of the book** (same ruling — `book_io._entry_anchor`,
keyed on root across tags after the 09-07 IT retag silently re-anchored
MPHL and TELX to 0.0%). Every position event is logged at load time into
`book_anchor_log` (entered/reopened/flipped reset the anchor; retagged/
resized do not; closed ends a streak) — `--report` says the day's events
out loud, `--rebuild-log` replays history. A live position in no dictated
pair is never guessed into a pair — ask the PM. **The page no longer prints
either** (PM, 2026-10-06: the events line, the ytd-basis explainer and the
"in no dictated pair" callout came off Positions; the callout fired daily on
the option hedges, which are kept out of pair lines by design). `anchor_log`,
`ytd_basis` and `unassigned` stay in the payload. Reviews key on the
dictated name.

**The dictation decides which legs belong together; the BOOK decides which
way they are held** (PM, 2026-11-07: *"the book tab does not update properly
with the change in position direction"*). After MPHL (05-11), KPITT, JSTL and
TATA (06-11) flipped, every consumer still read sides from the yaml: JSTL_TATA
drew as long JSTL with its % the wrong sign, Analysis called MPHL long, and the
Kelly edge was long lean − short lean backwards. `book_io.reconcile_pair`
(selftested) sets each pair `as_dictated` / `reversed` (every leg the other way,
a long AND a short present: drawn as held, e.g. TATA_JSTL) / `broken` (e.g.
both legs long: % and Kelly edge WITHHELD, "not a pair" chip, never re-paired
by guess) / `off`. `book_view`, `analysis.roster`/`dictated_pairs` (so Kelly and
the case agents) and the Risk tab all use it; `label` stays the dictated key,
`display` is what prints. Analysis marks a flipped leg `flipped`. A broken pair
is the cue to ask the PM to re-dictate `specs/book.yaml pairs`. Grading is
untouched: its unit is the dictated direction, so a reversal ends the episode.

**The dictation is DATED since 2026-11-09** (PM: *"Dalmia is not a pair,
KPIT_TELX is a pair, JINDALSTEL_JSTL is pair, so is sail_jstl and tata_jstl.
fix it from the date it was taken"*). A pair may carry `since` / `until`,
both inclusive snapshot dates (`book_io.pair_in_force`). A re-cut pair is
never deleted: LTTS_KPITTECH, JSTL_TATA, JINDA_TATA, SAIL_TATA and JSTL_APAT
end 2026-11-05, DALBHARA_ACEM ends 2026-10-23 (the last snapshot with
Dalmia), and KPIT_TELX, JINDALSTEL_JSTL, SAIL_JSTL and TATA_JSTL start
2026-11-06. What follows from that:
- **Replays.** A replay shows the pairs in force on its own date.
- **Since-entry %.** A dated pair's % runs from its start. A leg held from
  before that day is measured from that day's OPEN, so Jindal's move since
  04-09 is not set against JSW's since 06-11. Undated pairs keep each leg's
  own anchor. HCLT_WPRO and SYRMA_DIXON still mix two windows, and Syrma's
  anchor reset at its 28-10 cash -> futures switch. Neither was moved
  unasked.
- **Grading.** Each unit is graded only inside its window. Past `until` it is
  RETIRED and takes no new call.
- **Lone legs.** A held leg whose pair retired and that no pair in force
  names (`book_io.unpaired_legs`: APAT, ACEM today) is drawn alone under its
  old group with a "no pair" chip and no %. It stays on the Analysis roster
  and is skipped by Kelly. It is never dropped, which would silently take a
  live position off the tab. **Superseded 2026-11-24 by tag pairing:** a held
  leg that no WORKING dictated pair covers (none in force, one broken, or one
  whose other side left the book) is paired by its IMS tag
  (`book_io.tag_pairs` / `effective_pairs`; PM: *"The tag like Power 1 should
  be enough for you to make pairs in the analysis subtab"*). Needing legs on
  both sides of a tag pair with each other (NTPC_PWGR, OFSS_MPHL), else with
  the tag's whole opposite side (TATA_APAT, ACEM_SRCM, SYRMA_KAYNE). `since`
  is the start of the unbroken run with every leg on its side. A broken
  dictated pair whose held legs are all paired elsewhere drops out of the
  view (KAYNES_DIXON, MPHL_PSYS). A one-sided tag (IT 1 = HCLT+INFO short,
  IT 3 = LTM+TECHM long) pairs nothing, so TECHM_LTM and HCLT_WPRO still show
  broken. The Book view, the Analysis roster, Kelly, VaR and the case agents
  read the tag pairs; **grading does not** (its units are the yaml's). The
  dictation still wins wherever it works. A tag pair's group is the tag's word
  when that is a group, else its legs' dictated group; a NEW group word needs
  a rota day or the orchestrator never reviews it.
  **Every scan checks the pairing** (PM, same day: *"make it a habit to scan
  tag 3"*, meaning the grid's `Tag Pair` column; its `Tag3` column is cap
  size): `book_io.py --tags` (`tag_check`, selftested), also printed by
  `--parse`/`--load`, and step 4b of the `daily-review-book` task.
- **Agent files.** The six case-agent files naming changed pairs were
  regenerated (`case_brief.py --scaffold <entity> --force`).

`specs/book.yaml` also holds `ticker_map` (ticker first token → entity_id,
joins each leg to its model composite — SEEDED from IMS-Spec's PM-confirmed
table, so it is sourced, not guessed; unrecognized tickers are flagged,
never guessed), `names` (print names) and `carry` (desk-stated pre-capture
P&L, displayed flagged, never mixed into the chain — inception can only be
the first STORED snapshot). Book tables are `book_*` only; nothing on this path writes to
`prices` or anything a pillar reads, and position data stays in gitignored
`data/`. The API server must be RESTARTED after engine changes (it imports
once — `/api/version` shows staleness); done for this change.

### The long/short index — rebuilt from scratch 2026-09-17, and it replaced TWO charts

PM: *"Let's rebuild the whole thing again. We get rid of both graph
methods."* Then the spec, verbatim: *"Create an equal weighted index for
longs, equal for shorts... Keep VAML out, use 2007 onwards. Once VAML starts
to exist, add VAML to the long index. Till 16th sep 2026, we keep the index
same. Post that, as and when the positions change, we change the index on a
daily basis."*

**`engine.book_ohlc` and the first `engine.book_index` ARE DELETED. Do not
reintroduce either.** The first was a portfolio-weighted back-cast of today's
roster over a chosen window — years long, survivorship-biased by
construction. The second read the roster straight off the stored snapshots, so
it was honest and **nine sessions long**, and with membership unchanged across
all eight snapshots it was a re-weighted copy of the first. Carrying both was
the problem; the reason they both existed is settled inside the replacement,
by freezing membership at a **spec date** instead of at today.

`packages/book/basket_index.py` owns the arithmetic, the guards and the
selftest. `engine.book_index(rng)` is a transport shim; `/api/book_index?range=`
serves it; one block on the Book tab renders three charts — long index, short
index, long ÷ short.

**Parameters live in `specs/book.yaml index`, not in code**, because each one
is a judgement that would otherwise have to be found again: `start:
2007-01-01`, `freeze_before: 2026-09-16`, `session_quorum: 0.5`.

**Membership has two regimes and the boundary is a CONSTANT.** On or before
the freeze, the roster is that snapshot's, held constant — the back-cast.
After it, the roster of the latest snapshot on or before the previous close,
so the index follows positions on and off. **Deriving the freeze from "the
latest snapshot" would advance it every morning and silently re-write the
whole back-cast to whatever the book looks like today**, which is exactly the
bias the split exists to bound.

**Thirteen of the thirty-two legs list after 2007**, so `n` grows from **9
longs / 10 shorts to 16 / 16** — VAML 2026-06-15, Kaynes, Syrma, KPIT, Dalmia,
Amber, Dixon, LTTS, LTIMindtree, APL Apollo, Coal India, Persistent, NMDC. The
PM's VAML rule generalises to all of them or the index cannot start in 2007 at
all. **This is NOT a constant-composition index** and the page says so: when a
leg joins, every other leg's weight falls. And a leg **never contributes a
return on its first day** — it joins at its first close and counts from the
next session, or a listing-day pop at a price nobody in the book paid enters
as performance.

**The index has ONE base (its first session, level 100); a CHART has a
window.** `window()` slices and rebases for display and never re-chains, so
two windows of the same index cannot disagree about what happened between two
dates — tested. Current levels: **long 2879.54, short 2448.88, ratio 117.59**.

| window | long | short | L/S % | pp apart |
|---|---|---|---|---|
| 1y | −0.88% | −9.55% | **+9.59%** | +8.67 |
| 5y | +94.46% | +58.60% | **+22.61%** | +35.86 |
| max (19.7y) | +2779.54% | +2348.88% | **+17.59%** | **+430.66** |

**That last row is the ratio-vs-pp distinction at the scale where it stops
being pedantry** — +17.59% against +430.66pp. The ruler makes the same point
live: a mid-window drag reads **+336.24% against +1,977.38pp**, and the two
agree *only* at the rebase date, where the level is 1.00 (verified: a drag
from the base gives +2465.48% and +2465.48pp exactly).

**Every window is CANDLES; the bar PERIOD is what changes** (PM, same day:
*"can you make candles since you have ohlc? It should be simple right?"* — it
shipped drawing a line above 260 bars, because a daily candle over 19.7 years
is 0.19px wide). Daily to 320 sessions, **weekly** to 1,600, **monthly**
beyond, which puts every window between 3.8 and 9.3px a candle:

**The windows are the PM's** (same day: *"Lets remove 10 and max, add 6 months,
3 months, 1 month"*) — **1M / 3M / 6M / 1Y / 2Y / 3Y / 5Y**, shortest first.
10Y and MAX are gone. **The INDEX still runs from 2007; only the VIEWS
changed** — `build()` chains the whole history regardless, the header keeps
printing the levels against their 2007 base, and the freeze logic is
untouched. Dropping a window is not dropping the data, and confusing the two
would move the base every time a button changed.

| window | sessions | bars | period |
|---|---|---|---|
| 1M | 21 | 21 | daily |
| 3M | 64 | 64 | daily |
| 6M | 123 | 123 | daily |
| 1Y | 246 | 246 | daily |
| 2Y | 494 | 105 | weekly |
| 3Y | 737 | 157 | weekly |
| 5Y | 1,234 | 262 | weekly |

Monthly is now unreachable from the UI but the code path stays: it is the
correct answer above 1,600 sessions and `--selftest` still covers it.

**The aggregation is EXACT, which is why it beats thinning**: open = the
period's first open, high = max, low = min, close = last close. Every session
still contributes — verified against the raw daily levels, 236 monthly bars,
**zero mismatches**, and the session counts add back to the window exactly.
Dropping every fifth bar would have been a silent lie about the path.

**The bound survives aggregation.** A daily high here is already an upper bound
on the index's true high; the max of upper bounds over a month is still an
upper bound, and likewise the min for the low. So the wick means exactly what
it meant daily — checked: the bound contains the body on 850/850 bars across
all windows and all three charts.

Two labelling traps came with it, both fixed at the site. The **rollup's open
falls back to the first bar's CLOSE, never the next bar's open** — only the
index's base bar lacks an open, and its close is the level the period started
at; falling through discarded the first session's move. The selftest caught it,
and it was the only thing that could have: on real data it shifts one monthly
candle out of 237 and the chart still looks sensible. And the **ruler's span is
BARS, not sessions** — it printed "90 sessions" on a monthly chart where 90
bars is 3,660 sessions, twenty times short. It now reads `178 months (3,660
sessions)`, summed from each bar's own count.

**There is no index table, deliberately.** The whole series recomputes from
`prices` and `book_positions` in well under a second, so persisting it would
only create a second thing that can be stale. **The daily review needs no step
for it**: a snapshot lands in `book_positions` and the index extends itself.

#### What counts as a session — measured over 4,867 dates, not assumed

Three independent filters, each reported separately on the page so one cannot
mask another:

- **QUORUM.** A date is a session only if ≥50% of the legs listed by then
  printed. 4,863 of 4,867 dates sit at 100%; the only two below 90% are
  **2010-02-06, a SATURDAY special session that just 1 of 20 listed names
  carries**, and 2026-09-16 at 75%. Nothing is near the threshold.
- **PHANTOM SESSIONS — 10 of them.** 2008-11-27, 2009-10-13, 2014-04-24,
  2014-10-15, 2025-03-18, 2026-01-15, 2026-05-01, 2026-05-28, 2026-06-26,
  2026-09-14. Yahoo answers for a day the exchange was shut with
  `open == high == low == close` and volume 0. The test is the tape's own,
  applied across members, so a single halted stock on a real session can never
  take the day out. A holiday calendar was rejected: another thing to maintain,
  wrong the first year nobody updates it. **The rows are still in `prices`** —
  this cleans only what the index reads.
- **ALL-OR-NOTHING.** A session yields a bar only if every LISTED member has a
  close at both ends; otherwise no bar and the chain runs on, so the interval
  widens but stays COMMON to every member. **It costs exactly one session in
  19.7 years** (2026-09-16). The bar that absorbs a gap is MARKED by the API
  (`skipped`) rather than inferred in the browser — a skipped session leaves no
  bar, so `span` is the previous bar's date either way and cannot reveal it.

**A correction to what this file said on 2026-09-16: that session was NOT a
fetch that failed.** Yahoo itself has no bar for those eight names on that
date — a hole in the source. Checked directly against the endpoint.

**The same hole shows up a second way on 2026-09-07, and the chart says so.**
Eight long legs (amber, dalmia, hindalco, jindal_steel, kaynes, ltts, mphasis,
syrma_sgs) carry a CLOSE for that date but no open/high/low, and the deep
backfill could not fill them because Yahoo now skips 09-07 for those names
entirely — it serves 09-04 then 09-08. The closes are genuine and distinct
(none repeats 09-04's), so **the chain uses them and the level is right**; what
cannot be drawn is the candle, because the range was never measured for half
the side. That bar renders as a labelled close TICK rather than a doji — a doji
would claim a range of zero, which is a measurement, where the truth is an
absence.

#### 2007, and why not 1996

The endpoint reaches 1996 for six of the legs, and **the deep history is
unusable**: Tata Steel −86.8% (2004-04-27) plus thirty >35% moves before it,
UltraTech −75.6% (2004-08-24, the Grasim cement demerger), Hindustan Zinc
**+5,575%** (2006-11-21), Ambuja +652% (2004-10-14), Wipro +400%
(1999-09-27), and five **identical** +949.6% jumps in Tata Steel between 1996
and 1999 — a magnitude that repeats to the decimal cannot be a market. From
2007 the only one-day move above 35% anywhere in the thirty-two is **VEDL's
real 2026-04-30 demerger**, which `core/corporate_actions` already carries;
it is dropped from that day's mean while the 2008 crash and the 2020 COVID
moves are drawn through, per tape.py's allow-list rule.

**Splits are adjusted; demergers are not.** Tata Steel's 1:10 (2022-07-28) is
smooth through the event, so the chart endpoint is split-adjusted. VEDL is
773.60 → 271.55 on **both** `close` and `adjclose` — Yahoo reports splits as
events but not demergers, so that break stays a hand-verified allow-list
problem.

#### The backfill, and the trap that would have poisoned it

`yahoo_prices.load("2007-01-01", only=<the 32 legs>)` wrote **123,768 OHLC
rows**; `prices` went 201,267 → 280,166. Every one of the 32 resolves, and
**not a single bar is missing open/high/low**.

**`range=max` SILENTLY OVERRIDES `interval=1d`, and `fetch_bars` never read
`meta.dataGranularity`.** Measured: `max` on TATASTEEL.NS returns
`dataGranularity: 1mo` — 370 **month-end** bars spanning 1996-2026 — and on
VAML.NS returns `1h`, 481 hourly bars collapsing to 69 distinct dates. Both
parse perfectly and both would have been stored as daily rows: monthly candles
written as sessions, or a date carrying five bars of which the last silently
wins. Nothing downstream could see it — the closes are real closes, of the
wrong period. That is the same shape as the `chartPreviousClose`/`range=5d`
warning already at the top of that file: **the numbers are right and the
PERIOD is wrong.**

`fetch_bars` now **verifies** the granularity and refuses anything but `1d`,
and `rng` accepts an **ISO date** that goes through `period1`/`period2` — the
only way to get daily bars past 20 years (31 years of `1d` for Tata Steel).
Range tokens hold `1d` up to and including `20y` and break at `max`. Tested
both directions: the date and `1mo`/`1y` accept, `max` is refused on both the
monthly and the hourly flavour.

### Kelly sizing — its own sub-tab on the Book tab, 2026-09-25

**Moved 2026-10-05 into a "Kelly sizing" sub-tab** beside "Positions" (PM:
*"move the whole kelly thing to a new sub-tab within the book tab"*). Both
panes render on each load and toggle by `hidden`; the sub-tabs use `.btab`,
NOT `.tab`, because `tab()` re-marks every `.tab` on each view change. On a
replayed date the pane says Kelly is today-only rather than sizing a past
book against today's edges.

PM: *"Let's start with applying kelly criterion to the book."* Then, the
same day: *"just put returns and comments then and there and the fraction
gets calculated there."* So **the edge is typed on the Book tab**. Each pair
gets an expected 13-week return (long minus short, %) and a comment, and
13 weeks is fixed as the horizon. **A return with no comment previews but
never saves.** Edges are stored append-only in **`book_kelly_edges`**
(latest row per pair is live, a NULL return is a clear, and history is
kept), via the one write route on the server, `POST /api/kelly_edge`.
**Edges do not live in `specs/book.yaml`**; they did for an hour, and a
non-empty `kelly.edges` key there is now reported rather than read.

**SUPERSEDED 2026-10-22 — the edge now comes from the CASE AGENTS** (PM:
*"Instead of my view in the kelly, we put the agents view from here. I will
change my view on this only. Remove all text from my side."*). A pair's edge
is its Analysis-tab pair juice, long lean − short lean (each stock's live
`price` entry `data.juice_pct`), read by `kelly.agent_edges()`. A pair gets an
edge only when BOTH legs carry a lean. The note names both leans and their
dates. **Since 2026-10-27, a leg with a case build and no PM lean takes its
live BASE juice as a DEFAULT lean** (PM: *"for stocks with no lean, put medium
by default"*, then "Lean = base case" and, for EV/EBITDA legs, "At the mean
anchor"). `analysis.default_lean` computes it at read time and never stores
it, so it moves with the price and with every re-strike. It is labelled
`juice_source: default_base` on the Analysis pane (italic, "base, default"),
in the Kelly edge note and in the orchestrator (`*`), and a PM lean always
wins. A blank case `confidence` reads `medium`, flagged as the default.
`case_brief.brief(pairs=False)` exists because `view()` calls `brief()` for
the default and `brief()` calls `view()` for its pair context. On 27-Oct the
edges are TECHM_LTM +2.3, HCLT_WPRO +7.2 and UTCEM_SRCM +14.1 (both legs on
the default; +12.9 after the same day's switch to the median anchor, which
lifted Shree's anchor 5.1% against UltraTech's 2.9%). At half Kelly that asks for about 25x gross on UTCEM_SRCM, the
usual scale finding. At today's gross budget it is 4.95% against 2.71% held. The leans run to the
next print, which falls inside the 13-week window; that equivalence is the
PM's, and the stock-case skill says to flag a lean whose print falls outside
it. **The Kelly table is READ-ONLY**: the return and comment inputs, the save
status, `kellySave()` and `POST /api/kelly_edge` (with `engine.kelly_save_edge`
and `kelly.save_edge`/`stored_edges`) are deleted. A view changes only through
a stock's agent. `book_kelly_edges` keeps its rows as history and nothing reads
it, so the PM's typed edges (e.g. TCS_INFO +9%) no longer size anything. The
leans are still the PM's own numbers, so "nothing the system computes is used as
an edge" below still holds.

**The risk is measured**: each pair's spread (mean long return − mean short
return) over `lookback_days`, plus the covariance across pairs shrunk toward
its diagonal (Schäfer–Strimmer δ, 0.12 today). The parameters (fraction ½,
lookback, min_sessions, horizon, shrink) stay in the spec.
`packages/book/kelly.py` is the tested reference (`--selftest`, 25 checks).
`engine.book_view` attaches it as `kelly`, including a full-precision
`calc` block (shrunk Σ, variances, today's sizes). **app.html's
`kellyCalc()` recomputes from that block on every keystroke and must mirror
`compute()`.** It was checked on four edges and matched to the displayed
digit (e.g. JSTL_TATA 409% / 391% / 2.88%, book 0.0037× Kelly). The vault
copy has no server: it previews and says it cannot save.

**Nothing the system computes is used as an edge.** The composite gap was
refused because no composite is validated, and the spread's own drift was
refused because it is a survivorship back-cast. Do not default the edge
from either.

The block gives three reads. The first is **implied edge**: what today's
size assumes you expect over 13w, which needs no edge. The second is **½K
alone vs joint**: joint splits a shared-leg bet (DIXON backs three longs),
and a negative joint weight is flagged `flip`, never clipped. The third is
**at today's gross**: the joint proportions scaled to today's combined gross
for the edged pairs.

**The scale finding, measured on the live book:** every implied edge comes
out at **+0.02% to +0.05% over 13 weeks**, while a +5%/13w edge on a 19%-vol
spread asks for ~270% of NAV per side at half Kelly. Absolute Kelly size is
never the binding constraint here, and the allocation column is the part to
read.

**The 13-week variance is MEASURED, not 65 × daily (PM, 2026-10-06: "yes,
fix the 13-week variance").** The spreads partly mean-revert inside a quarter,
so √time overstated quarterly risk. The Lo–MacKinlay variance ratio over each
pair's history since 2007 (`vr_lookback_days`) pools to **0.646** (13w σ =
0.80× √time); the σ LEVEL still comes from the 730-day lookback. It is ONE
pooled ratio because the per-pair ratios (0.41–1.13) differ by exactly
sampling noise (τ² = 0), so a pair keeps its own only when the measured shrink
says it is distinguishable. Effect: every absolute size ×1.55, every implied
edge ×0.65, **the "at today's gross" allocation unchanged**. The ratio scales
the `calc` block's var/cov, so `kellyCalc()` needed no change and still
matches the server to the 4th decimal. `horizon_variance: 1.0` in the spec
restores the old assumption. SILENT_BUGS entry 12.

**A saved edge reaches the vault copy at the next refresh**, not
immediately. An export per keystroke-save would be ~90s each, which is why
it was left out.

### Risk — Value at Risk, the Book's last sub-tab (2026-10-25)

PM: *"Can we calculate the VaR for our book?"*, then *"build VaR into the Book
tab as a tested module, recomputed from each snapshot"*. Sub-tab **Risk**,
after Kelly sizing. `packages/book/var.py` owns the method, the backtest and
the selftest (37 checks); `engine.book_view` attaches it as `var` (no new
route, so the vault copy needed nothing); parameters in `specs/book.yaml var:`.
`python packages/book/var.py` prints the report.

**What is measured:** today's book held constant in DOLLARS (IMS MV% x NAV per
leg) through the legs' own daily returns, one day, USD. MV is the true USD
exposure of a futures leg — the IMS day P&L over MV x the stored move has a
median of **0.96** across 116 legs. Every number comes from ONE series, the
book's daily P&L, because x'Σx IS that series' variance and the EWMA variance
is exactly Σw·pnl² — so there is no covariance matrix, and component VaR needs
one more pass per leg. Historical over 250 and 500 common sessions, EWMA
λ 0.94 (the **headline**: the only method that weights the current regime),
10-day both as overlapping windows and as √10 (the spreads mean-revert, so √10
overstates: $9,240 against $15,340 on 2026-10-23), stress replays of named
episodes, and contributions by dictated pair (Euler — they add up to the
headline exactly; the verifier checks that).

**First read, 2026-10-21 book, returns to 2026-10-23:** 1-day 99% EWMA
**$4,851 (0.16% of NAV)**, ES $5,557; historical 99% $3,534 (1y) / $4,010
(2y). Pairs alone add up to $33,899, so ~86% diversifies away. TECHM_LTM is the
largest contributor (22%), then HZ_VEDL (11%). Net β-adjusted exposure is
+$13.5k, about $135 per 1% on the Nifty.

**It REPLAYS, unlike Kelly:** a past snapshot is measured on prices up to its
own date, the VaR that could have been computed that day. **The backtest is
ex-ante for the same reason:** snapshot a's VaR against snapshot b's summed IMS
day P&L. 27 usable pairs: no 99% break on either method; EWMA 95% broke on
15-Sep and 06-Oct, against 1.35 expected. **15-Sep DOES break TODAY's 1y
historical 99% ($3,534)**, which was said in chat before the backtest existed.
Ex-ante, on 11-Sep, it was $4,163, so it was not a break. Only the ex-ante
number counts. Pastes on exchange holidays (02-Oct, 20-Oct) are skipped,
because a near-zero DTD is a free non-break. Snapshots whose legs share under
`min_sessions` (60) common sessions are skipped too (VAML, listed 2026-06-15,
was in the September book). Above that floor EWMA runs on what exists and the
1y historical is WITHHELD, never computed on fewer days.

**Session hygiene is basket_index's, imported:** phantom sessions out, quorum,
all-or-nothing. A CONFIRMED corporate action is a zero return; VEDL's
2026-04-30 demerger would otherwise be a +65% gain on today's short. VEDL's
pre-demerger history is flagged, not dropped (kelly.py's convention).
**Excluded and named:** option roots, tickers missing from `ticker_map`. FX is
not modelled: futures carry it only on P&L, and the cash lines are ~1.2% of
NAV.

**A bug in the pair attribution, fixed at the site:** a shared leg's share of
**0.0** is a share. NALCO sits in HNDL_NACL and VAML_NACL, and with VAML off
the book its VAML_NACL share is 0. `share or 1.0` counted a whole second
NALCO, and the contributions summed to $4,929 against $4,851. Caught by summing
them; `build_frontend.py` now checks the sum on every run.

**PGEL was missing from `ticker_map`** (on the book since 16-Oct, IMS tag EMS
2, long vs Amber short). It was added 2026-10-25 on the PM's instruction, and the
same day the PM dictated **PGEL_AMBER** (long PGEL / short Amber, *"Amber is
short everywhere"*). **AMBER_DIXON left the dictation.** It was real (long
Amber / short Dixon, 04-09 .. 30-09) and closed 01-10. Its exit grade is
frozen, and its 13-week grade is due 04-12. `grading.load_config` used to keep a
retired pair only if it carried a call, and this one has none, so that 13w grade
would silently never have been written. A retired pair with a STORED grade is
now a unit too. The Analysis roster is 33 legs: the hardcoded 32 in
`build_frontend.py` and the analysis selftest became `analysis.expected_legs()`,
counted from the dictation. **It is 31 since 2026-10-27: the cash names are
off** (PM: *"remove cash names from the analysis. i will remove LTTS entirely"*,
then *"let Syrma be there, it will come in fno"*). A cash name is a leg the IMS
prints with no futures contract (the `IN Equity` lines): DALBHARA, SYRMA and
LTTS. `specs/book.yaml analysis_exclude` lists DALBHARA and LTTS with reasons,
and `roster()` and `expected_legs()` both honour it. Syrma stays. Only the
Analysis roster changes (and so the case agents and the orchestrator).
**VAML joined `analysis_exclude` on 2026-11-12** (PM: *"In the analysis subtab,
remove VAML"*; 31 rows). The same day `roster()` began returning each group's
rows together: lone legs are appended after the pair legs, so Ambuja and APL
Apollo had each opened a second CEMENT / STEEL heading at the bottom. Their
pairs, P&L, the index, Kelly and VaR still carry them while they are on the book. **JINDA_SAIL retired the same way** (PM: *"Jindal
and SAIL are two different pairs with Tata steel as a short for now"*). SAIL was
short 04-09 .. 30-09 and came back LONG on 08-10. The dictation now has
**JINDA_TATA** and **SAIL_TATA**, so Tata's short backs three longs (JSTL,
JINDA, SAIL), split by the opposite-side gross as usual.

**99.9% and longer horizons (PM, same day: *"VaR for 1 week and 1 month as
well ... repeat this with a 99.9% interval"*).** Confidence is now
0.95/0.99/0.999. Horizons are 5/10/21 sessions, each estimated three ways:
- historical overlapping windows over up to `horizon_lookback` (1,250) common
  sessions;
- EWMA × √h;
- **EWMA × √(h·VR)**, where VR is the book's measured variance ratio. This one
  leads the strip: 1 week **$10,345**, 1 month **$20,739** at 99% (VR 0.91 /
  0.87).

**A historical 99.9% is the worst day in the window, not a quantile.** A year
holds a quarter of one observation beyond it, so a cell with fewer than one
observation beyond its level is flagged `thin` and greyed. The same goes for
a month's 99% from 46 independent windows.

**The normal understates the tail**, measured rather than assumed: scaled by
the EWMA vol known the day before, 0.33% of 907 days fell beyond the normal's
99.9% line, against 0.10% (excess kurtosis 0.96). So a **filtered historical**
method was added: today's EWMA sd × the book's own standardised tail. It
reads $7,371 at 1-day 99.9% against the normal's $6,444, and the strip shows
the filtered figure.

**The week and month now lead with a fat-tailed, regime-matched estimate
(2026-12-14, PM: *"If these numbers seem low, can we do something to make
them more realistic?"*).** They were low. Ex-ante over 939 days, the EWMA x
sqrt(h x VR) normal was exceeded on 0.43% of days and weeks at 99.9% (0.1%
expected) and ~1.4% at 99%. `var.fat_horizon`: every overlapping h-day window
of the held book's P&L, divided by the EWMA sd known when it started, gives
the book's own standardised h-day loss: fat tails, vol drift inside the
window and mean reversion all come from the data, not a normal. Only windows
that started in today's half of the vol range are used, because calm starts
run wider (11-Dec book: week 2.41 sd from a calm start against 2.11 from a
busy one, month 5.0 against 3.8). The quantile is Cornish-Fisher on those
windows' moments, since a 99.9% month cannot be read off 4 years. x today's
sd. `horizon_headline: fat` in the spec. On the 11-Dec book, 99.9%: week
$9,792 -> **$13,564**, month $19,112 -> **$22,891**; 99%: week $7,372 -> $9,031.
**Better, not cured, and the page says so:** out of sample since Oct-2024
(fitted only on what was known), the week at 99% was exceeded on 1.31% of
weeks (normal 1.68%) and at 99.9% on 0.75% (normal 0.93%), almost all in the
Jan-2025 small-cap fall. Read the 99.9% week and month as a floor. The
common history is only from 2022-11 (the latest-listed legs), so no COVID or
GFC is inside it; the stress replays cover those. The 1-day hero is unchanged
(its own backtest is clean, and regime-matching it over-predicted: 0.56% of
days beyond the 99% line out of sample). The tiles and the horizon table now
also say how rare a breach is ("about once every 20 years").

**The Risk tab was REDESIGNED on 2026-10-26** (PM: *"make it more sleek and
easier to comprehend ... more like those company websites like Apple. Try with
the risk sub tab first"*). It is the first tab to leave the page's
mono/gridded grammar, and it is a trial for the rest of the site. The layout:
- one question per section, in plain words;
- a 95 / 99 / 99.9% switch, so one confidence level shows at a time;
- one hero number with a sentence saying how often it should be exceeded;
- four cards, a centred bar list of each pair's share of the risk, and a
  backtest chart (daily IMS P&L against the VaR set the day before);
- the method tables folded under "Methods and assumptions".

The type is the system sans (SF / Segoe UI) with tabular figures. All styles
are scoped to `.rk`. Two traps from the page's global CSS:
- `section{display:none}` (tab views) hid every block until the sections
  became divs;
- the page-wide `.bar` (`min-width:70px`, pill radius) drew every small share
  at one length and pushed the hedges across the axis, so the risk bars are
  `.rkb`.

Both carry a comment at the site.

### The factor check — what a pod would have hedged, measured here (2026-10-30)

PM, after asking how pod PMs run 70-80% gross: *"do the factor check for our
portfolio"*. `packages/book/factors.py` (13-check selftest, read-only, no
table, no route yet) holds the latest snapshot constant in dollars (var.py's
exposure and common-session returns) and regresses its daily P&L over 250
sessions, and again over 60, on four factors from `flow_series`: Nifty 50,
Nifty IT − Nifty, Nifty Metal − Nifty, **Midcap 150 − Nifty** (the size leg,
`nifty_midcap150`, added to `specs/flows.yaml india_series` as evidence only,
daily from 2019-01; `^CNXSC` and `NIFTY200MOMENTM30.NS` answer one row on
Yahoo, so smallcap and momentum have no daily history). Beside it: per-leg
univariate betas that sum by dollars to the book's exactly (tested), sector
nets on grading's sector map scaled by each leg's beta to its own F&O basket
excluding itself, and a momentum tilt (dollar-weighted 12-1 return, longs vs
shorts vs the store universe's median), reported as a tilt and never
regressed because a factor built from the store's ~45 names would be mostly
the book's own legs. **Value is not measured** and the payload says so.

**First read, the 2026-10-29 book:** the four factors explain **3.5%** of
the daily P&L variance (R² 0.035; 3.7% over 60 sessions). Market, IT and
metal loadings sit inside one standard error. The only loading past |t| 2 is
**size, negative**: the book is short midcap against Nifty, carried by the
midcap shorts in non-ferrous and steel against large-cap longs. Sector nets
are within ±0.6% of NAV beta-adjusted, steel the largest net long and
non-ferrous the largest net short once the shorts' higher basket betas are
applied. The momentum tilt is wide: longs sit well above the universe median
and shorts well below, so a momentum reversal is the one unhedged style bet.
Book vol at today's gross annualises to **0.75% of NAV**, 0.73% residual.
Whatever "trouble at 40% gross" is, it is not factor exposure in this book.

**On the Book tab since 2026-12-14, as the "Factors" sub-tab after Risk** (PM:
*"can you show me a factor modelling in the book tab? Momentum, value etc
till date"*). `/api/book_factors` -> `engine.book_factors` (cached on the Book
inputs stamp, warmed with the others; ~12s cold) -> `factors.build(
with_history=True)`. Three additions:
- **Value, measured now.** Each leg's trailing multiple from screener (P/E for
  IT and EMS, EV/EBITDA elsewhere) as a z against its OWN last 104 weekly
  prints; negative is cheap. Own history, never a cross-section: ranking a 3x
  Coal India against a 15x UltraTech would be a sector bet called value. A
  tilt like momentum (longs vs shorts, dollar-weighted), not regressed.
  Withheld under 52 prints, on a stale print, and before a confirmed demerger
  (VEDL). Histories live in **`data/analysis/value_multiples/`**, a SEPARATE
  store from the case sigma files (`multiple_sigma.VALUE_STORE`), so a value
  fetch never overwrites a case's multiple. `factors.py --fetch-value`
  refreshes them (8s apart: screener answers 429 at ~1/s).
- **History.** The read re-run at every stored snapshot on prices up to its
  own date (loadings, R2, momentum and value of each side).
- **Attribution.** Every session since the first snapshot, the book held at
  the previous snapshot, split into each factor's slice (that snapshot's
  joint loading x the factor's move) and stock-specific. The IMS's reported
  YTD change is drawn beside it from the first snapshot that carries one.
- **A replay bug fixed on the way:** `build(as_of=...)` loaded prices to TODAY,
  so a past snapshot was measured on later returns. The grid now stops at
  the date read.
First read, 11-Dec book: R2 5%; size the only significant loading (+$605 per
1%, t 3.1); momentum longs +1.6% vs shorts -12.1% (12-1); value longs -0.71
sigma vs shorts -0.80 (both cheap vs their own two years, no tilt). Since
04-Sep the modelled P&L is +$21,955, of which stock-specific +$12,460.

### Analysis — a Book sub-tab, per STOCK, chat-first (2026-10-10)

PM: *"I think we analyze individually. Pairs can change"* and *"start with the
32 stocks, chat first"*. Sub-tab **Analysis**, between Positions and Kelly
sizing. One row per stock (the 32 legs dictated in `specs/book.yaml pairs`,
side and group from that same dictation), five checks each, a `<details>` card
with the numbers and a dated log. **Pairs are only derived** — long juice minus
short juice, a number only when BOTH legs have juice — and ride in the payload
as `pairs`, but are NOT rendered: the PM removed the pair table and the
explainer line the same day (*"Remove the top description and the whole pair
table"*). The tab is the stock list alone.
`packages/book/analysis.py` owns the roster, the log, the automatic read and
the selftest (14 checks); `engine.book_analysis` is a transport shim;
`/api/book_analysis` serves it; the exporter and `build_frontend.py` know the
route (the verifier flags any roster other than 32).

**The method is the PM's, plain investing logic — no fitted parameters.** Price
= forward P/E × consensus EPS; the PM's price = today's P/E (or a NAMED anchor:
own history with a reason, or a named peer's P/E) × the PM's EPS; EPS built
quarter by quarter (actuals, the PM's view of the visible quarter, later
quarters checked against what the street has already assumed). A statistical
version (revision β, timing haircuts, a closure fraction) was built and the PM
rejected it the same week — *"why hide behind statistics when we are talking
about investing logic"* — do not reintroduce it. The five checks: **priced**
(AUTOMATIC from `estimates` for the 16 legs with a daily Yahoo consensus — IT
and EMS — else a chat entry), **qbuild**, **h2**, **price** (the juice lives
here as `data.juice_pct`, optional `juice_low/high/horizon`; a range with no
lean is shown as a range and gives the pair no juice), **rerate** (is a P/E
move earnings or multiple; re-rating = a relative-P/E shift with a nameable
reason that survives the next print).

**`book_analysis` is APPEND-ONLY**: the latest row per (stock, step) is live, a
note is NOT NULL non-empty, and every revision stays for the "where was I
right" review. Entries arrive via `python packages/book/analysis.py --add
'<json>'` from chat; the pane is read-only. Like daily_review, **a chat entry
owes the vault copy an export** (`export_static.py`). Writes `book_analysis`
only — nothing a pillar reads. Noted for later, build only when asked: a view
of the PM's estimates vs brokers vs consensus vs management guidance.

### Case agents — one Claude Code agent per stock (2026-10-11)

PM: *"agents per company that track and work on that specific analysis only
... start with TCS."* `.claude/agents/<token>-agent.md` (PM, 2026-10-13: "use
tcs-agent" — the IMS ticker token, lowercased) is a thin per-stock agent; the shared method is the **`stock-case` skill**; the arithmetic is
**`packages/book/case_brief.py`** (24-check selftest) — the scripts-do-the-
arithmetic / agent-does-the-reading split. Each stock's memory lives in
gitignored `data/analysis/cases/<entity>/`: `case.md` (prose, rewritten each
run), `build.json` (the quarter-by-quarter EPS build — actuals need a source,
forecast rows carry revenue / EBIT margin / PAT-to-EBIT drivers and the EPS is
derived, scenarios override drivers), `brief.json`. The brief computes priced
in, consensus revisions, the exact 90-day EPS-vs-P/E split, each house's
preview and median, what consensus leaves per remaining quarter, and
base/bear/bull juice at today's P/E (an anchor P/E is refused without
`anchor_why`). **It never computes a lean and the agent never writes
`juice_pct`, a Kelly edge or a call** — `--price-entry` emits the range only.
Draft quarters are `kind: draft` until the PM states a view (`pm`).
**Since 2026-10-18 bear and bull are GENERATED, never hand-drawn** (PM: *"I
will have nearly 100 companies at maturity, I simply can not create cases for
each company"*). Only the base is written; bear/bull are the base moved by the
sector band in `specs/book.yaml case_bands` (IT: ±50bps margin, ±0.5pp QoQ
growth on every forecast quarter), and later years are CARRIED at the forecast
quarters' EPS ratio. Growing FY28 off a moved FY27 would dilute the move with
two unmoved actuals: ±0.10pp per 10bps against ±0.41pp. A hand-drawn bear/bull
in a banded sector is refused. The PM's input per name is two numbers a
quarter, which the agent proposes with anchors, and ONLY for the visible
quarter. Every later quarter is `kind: street` (consensus's per-quarter rest,
carried by the view's gap), and a later year is consensus × the same carry, so
no growth rate is ever picked (PM: *"what is the point of doing Q4 with no
credible information"*). Builds are always constant
currency (`fx_basis`), and `confidence` is low / medium / high.
`--scaffold <entity>` makes a new stock's agent; it refuses anything outside
the 32 legs and never overwrites a case file. TCS is the first: FY28 juice
−3.0% / +0.3% / +4.3% on the first hand-drawn cases, −2.65% / +0.17% / +3.01%
on the IT band around the PM's Q3 (0.5% cc, 24.2%; 2026-10-18), no lean; the open question it raised is that the
TCS_INFO Kelly edge (+9%/13w) needs Infosys to fall ~5–9% on its own, and
Infosys has no case yet. Agent log entries carry `via: agent:<token>-agent`
(the first TCS rows say `agent:case-tcs`, the pre-rename name; the table is
append-only) and owe the vault copy an export like any chat entry.

**Cement agents run on EV/EBITDA, not P/E (PM, 2026-10-25: "get latest
valuations, select mean, draft earnings").** `specs/book.yaml case_valuation:
{CEMENT: ev_ebitda}`. The build is quarterly EBITDA (volume x EBITDA/t), and
consensus EBITDA, shares and net debt are written into build.json, sourced,
because no feed carries them. Juice = (M x EBITDA − net debt) / market cap −
1. The anchor M is computed by the brief from `house_tps`: the MEAN of each
house's implied (TP x shares + net debt) / consensus EBITDA, which round-trips
exactly to the mean TP. The same `anchor: mean|median` works on P/E legs. P/E
output is unchanged, checked against TCS's brief and agent file. UltraTech
(`utcem-agent`) is the first: 14 TPs, mean implied FY28 18.52x vs 15.68x
today, base +19.4%, all multiple. CEMENT band (PM, same day): EBITDA/t ±Rs50, volume
growth ±1pp; range +12.1% / +26.7%. Q3 is the PM's (Nomura's 40.9mt / Rs1,050/t).

**The anchor is the MEDIAN, for IT and cement, since 2026-10-27** (PM: *"make
all IT and cement as median"*, replacing "select mean" above). The rule lives in
`specs/book.yaml case_anchor` (`case_brief.case_anchor()`), and the brief REFUSES
a build whose base `anchor` disagrees. The reason: the mean was 3–5% off the
median on six of the nine cases, each time because of one or two houses far out.
Kotak's SELL FV of 8,900 on UltraTech sits about 2,100 below the next-lowest
house. Under the daily re-strike, the mean would also move on every house's
roll-forward. IT's hand-set `anchor_pe` values were already medians, and they
move to `house_tps` + `"anchor": "median"` on their first re-strike. The brief
still prints the mean beside the median: a gap over ~3% means a house worth
reading.

**Bear/bull is the σ RANGE for IT and cement since 2026-10-28, not the driver
band.** PM, after the band edges were written in as a Q3 view and swung
TCS_INFO's Kelly edge 5.4pp (*"that was a random range"*, reverted the same
day): *"How about using standard deviation on the multiples, 1 sigma back for
bear, 1 sigma up for bull? This will minimize random broker bias"*, then
*"trailing 90 weeks is fine"* and *"lets do 13 week then"*. Bear and bull are
the BASE earnings at the anchor × e^−σ / e^+σ. σ is the sd of the stock's own
13-week log moves in its trailing multiple (P/E; EV/EBITDA for cement) over 90
weekly prints, from screener.in, cached in `data/analysis/multiples/` by
**`packages/book/multiple_sigma.py`** (10-check selftest; `--fetch`). The
spec is `specs/book.yaml case_bands: {IT|CEMENT: {multiple_sigma:
{window_weeks: 90, change_weeks: 13}}}`; case_brief injects each leg's σ and
**withholds** bear/bull (with the reason) when the history is missing or over
35 days old. It never falls back to the old band. The orchestrator's sector
day refetches the day's legs.
- **13-week moves, not the level.** Over these 90 weeks the IT large caps
  halved their trailing P/E (TCS 29.2x → 13.9x low). The level's σ (TCS
  21.4%, Infosys 22.0%) measured that trend; the 13-week σ was 11.1% / 12.5%.
  Where nothing trended the two agree (HCL Tech 13.9% / 13.9%), which is the
  check. First σs: TCS 11.1, Infosys 12.5, Wipro 10.7, HCL 13.9, TechM 12.9,
  LTIMindtree 18.0, Persistent 16.0, UltraTech 6.3, Shree 9.7 (%).
- **The range is the multiple alone.** The earnings never move between bear,
  base and bull, so the PM's two Q3 numbers stay the only earnings input. IT
  ranges came out 3–5× wider than the band (Infosys −11.2 / +13.9% against
  −2.4 / +3.5%); cement's barely moved (UltraTech's 6.3% ≈ the old ±Rs50/t).
  A lean at a range edge is therefore a much bigger bet than it was.
- **Trailing history, forward anchor.** No free source has a forward-P/E
  history, so only the σ (a percentage) is taken from the trailing series.
  Trailing EPS carries one-offs (TCS's charges); stated, not adjusted.
  LTIMindtree is **LTM** on screener (LTIM 404s).
- The driver-band code path stays in case_brief for a sector that wants one;
  the selftest still covers it. A band is a range, never a view: never write
  its numbers into a quarter as the PM's.

**IT agents also keep a deal LIST** (PM, 2026-10-13: "what major deals were
active, what were scheduled ... are they delayed, have the older ones gone",
then "just a list is fine, can be cross checked once quarter is near").
`data/analysis/cases/<entity>/deals.json` → **`packages/book/it_deals.py`**
(12-check selftest): reported TCV per quarter with its exclusions and
book-to-bill; each named deal with its value AS REPORTED, signed quarter,
status and a dated, sourced history; OVERDUE / PAST_END calendar flags; and
from 21 days before `next_result`, a CROSS-CHECK DUE list of every unfinished
deal to re-confirm. **A straight-line run-rate and revenue bridge was built
first and removed the same day** — its inputs were mostly assumed tenures and
start quarters. Do not rebuild it; deals do not feed build.json.

### Steel quarterly model in Excel — `steel_model.py` (2026-11-02)

PM, after reading JPM's JSW model (*"very complex"*): *"construct an excel of
our own, create a basic model for quarters which can be updated on a regular
basis ... use it in other steel models as well."* `packages/book/steel_model.py`
(10-check selftest) builds `data/analysis/cases/<entity>/<Name>_model.xlsx`
ONCE from `model_config.json` beside it (gitignored), with live formulas;
`--recalc` drives Excel over COM (no LibreOffice here). After that the
workbook is the working surface: each sheet opens with a block of typed
actuals, model rows read `IF(status="A", actual, forecast)`, so a new quarter
is typing plus flipping its status cell on Inputs. **A rebuild overwrites the
PM's yellow cells**; `--out` refuses an existing file without `--force`.
- **Drivers:** India capacity x utilisation -> production -> sales; NSR/t
  moves 1.0 x the HRC change, same quarter (fit 0.95 over seven changes);
  cost/t moves with lagged coal and ore in rupees at `steel.yaml`'s
  intensities, market shares and pass-throughs. Commodities hold SPOT unless
  overridden. Overseas = EBITDA in own currency x FX, trailing four quarters.
  D&A scales with effective capacity; finance cost = rate x OPENING gross debt
  (no circularity). The PM's visible-quarter sales and EBITDA/t go in yellow
  override rows, and the next quarter rolls from the overridden cost.
- **The JV is below EBITDA and valued as a stake** (JSW: JFE's price for 50%
  of JSW JFE Steel, Rs15,750cr). It also comes OUT of today's EV, or the
  default multiple carries it and the target adds it again (~Rs64/share of
  upside from nothing; caught on the first build).
- **The config cross-foots before anything is written**: PBT from its
  components and PAT = PBT - tax on every actual quarter, so a mistyped deck
  number refuses rather than becoming a plausible price.
- **JSW's history:** FY26 quarters are the company's proforma ex-BPSL;
  Q3FY26 PF is derived from FY26 PF less the other three (EBITDA agrees with
  reported-less-BPSL to Rs2cr); Q3/Q4FY25 India = India Ops less BPSL's
  standalone figures, with BPSL as its own line so consolidated still ties.
  No broker model's numbers are in the file; every actual is from JSW's decks.
- The valuation sheet is for the PM's eye. The juice stays with
  `case_brief.py`; a reader that checks the two agree is the next step.
- **Debt is JPM's method (PM, 2026-11-04: "like them, dividends and all").**
  Gross debt is held flat at the last reported figure and cash is the plug, so
  interest is constant. Net debt rolls from FCF less working capital
  (`WC_days` = 58, JPM's FY26 inventories + debtors - creditors on sales,
  times the change in annualised revenue) and less dividends (`Payout` = 15%
  of the previous FY's PAT, paid in Q2 after the July AGM). **A 1.0x
  leverage target was tried and reverted the same day:** it made debt
  proportional to EBITDA, so HRC at 60k in one quarter RAISED the target
  Rs11.70.
- **Two targets on the Valuation sheet (PM, 2026-11-05: "Make a second
  block").** The FIXED block values at a fiscal year-end: B4 valuation year
  (FY28) with B5 net debt one year earlier (Q4FY27), so FY27's cash is in net
  debt and FY28 is in EBITDA. Its horizon shrinks every month and jumps a year
  when B4/B5 are retyped, which is manual. The ROLLING block (row ~40, quarter
  table in G..N) always values 12 months after `CMP_date`. It takes each
  quarter's EBITDA times the share of its DAYS inside the window, uses net debt
  interpolated between the quarter-ends on either side, and links the fixed
  block's core multiple. It also shows dividends paid before that date and
  the total return including them. Every quarter's cash still lands in one
  place. `model_view.valuation` and the Analysis card read the FIXED block
  only. `steel_model.py --add-rolling <entity>` writes the block into a live
  workbook through Excel and keeps the yellow cells. It refuses if the fixed
  block's rows have moved. The builder writes it on a rebuild. On the first
  day JSW read Rs1,776 rolling against Rs1,458 fixed. Most of that gap was the
  PM's 61k HRC override ending at Q3FY28, so the Nov-27 to Nov-28 window runs
  on spot of ~64k. It was not the date arithmetic: Tata read 280 against 279.
- **A house-implied multiple carries the JV** ((TP x shares + net debt) /
  consensus EBITDA, with the JV inside the TP). The Valuation sheet's
  "EBITDA that multiple was struck on" row strips it (JSW: 15,750 / 39,877 =
  0.39x, so 9.85x -> 9.46x core) before the JV is added back once. Adding it
  on top of 9.85x had overstated the target by Rs76.

**Tata Steel is the second model (2026-11-04), and it generalised the builder.**
JSW's text and structure were config-driven where they had been hardcoded, and
a JSW rebuild is cell-for-cell identical (checked after recalc). The changes:
- **`cc_market_pct`** (default 1.0): Tata buys ~78% of its coking coal at
  seaborne prices, and the captive West Bokaro and Jharia supply is cost-based.
- **Any number of overseas currencies** from `fx_history` (the Netherlands in
  EUR, the UK in GBP), and consolidated sales sums every overseas segment.
- **Company-specific comments and README text** come from the config's
  `notes` / `readme_history`.
- **A quarter that has ended but not printed** (Tata's Q2FY27 on 4-Nov) holds
  its own commodity averages as prefilled overrides, not the running
  quarter's. Selftest covers acceptance and rejection.

**Tata's Netherlands is volume x price since 2026-11-05** (PM: *"In the EU
segment, can we start with volume*price instead of direct forecast of revenue?
Add rows for EU's iron ore, HRC etc"*). A config's overseas segment with a
`driven` block gets deck rows for its price series, its own drivers in local
currency on Inputs, and Segments rows NSR/t, cost/t, EBITDA/t, sales x NSR.
No `driven` block builds exactly as before (JSW is cell-identical).
- **Price:** German HRC (`hrc_germany`, metals pack, USD) in EUR at EURINR /
  USDINR, lagged one quarter. Pass-through is 1.2: the fit over seven changes
  gave 1.23, r 0.80. Same-quarter r was −0.02.
- **Cost:** iron ore (62% CFR China as a PROXY for the move; label says so)
  1.48 t/t, and coking coal 0.84 t/t. Both are worldsteel BF-BOF norms × NL
  production/deliveries, not Tata disclosures, and both lag one quarter.
  Tata's own NL ore-cost statements match the lagged benchmark within $1–3/t.
  Its coal statements are smoother than the benchmark.
- **Bases, not the last quarter:** NSR and cost move from the average of the
  last four reported quarters, against the drivers' average over the same
  quarters. NL's Q1FY27 (EUR4mn on 1.40mt, the DSP outage) would otherwise
  sit inside every forecast cost per tonne.
- Q2FY27's published deliveries (1.30mt) are prefilled as an ended quarter.
  UK still rolls its trailing four: it has no steelmaking, so its cost is
  bought substrate, a different structure.
- **The effect is large.** NL goes from ~EUR40mn a quarter to EUR170–230mn,
  because German HRC sits ~23% above its four-quarter base in EUR. FY28 EBITDA
  moves from 44,669 to 52,660 on the PM's 61k India HRC.

Two Tata facts to keep in mind:
- **Headline vs filed EBITDA.** Tata's headline EBITDA runs Rs50–210cr a
  quarter above the EBITDA rebuilt from the filed P&L, in all eight quarters,
  unexplained. P&L uses the rebuilt figure so PBT and PAT foot.
- **Q2/Q3FY25 Netherlands figures were printed in GBP.** They are converted
  at the quarter's average cross, flagged.

**The model lives on the Analysis card (same day).** PM: *"the live excel on
the analysis tab beside each company. I want to open and view it at whim, ask
you here to edit it and it updates there."* `packages/book/model_view.py`
(25-check selftest) finds any `data/analysis/cases/<entity>/*_model.xlsx`
(a file, never a code change), and the stock's row gets a `▦ model` chip.
The card has View model (the workbook's LAST SAVE, rendered with its own
formats and colours, sheet tabs, formulas on hover) and Open in Excel
(`POST /api/book_model_open` -> `os.startfile`, entity ids only, localhost).
While the viewer is open the page polls `/api/book_model?since=<mtime>`
every 4s, so any save re-renders it.
- **Edits from chat go through Excel over COM, never openpyxl:**
  `python packages/book/model_view.py jsw_steel --set "Segments!L18=7.3"`
  (`--get` reads). If the PM has the workbook open, the edit goes into that
  window and saves there. Otherwise a hidden Excel opens, recalculates, saves
  and closes. openpyxl would drop every cached value, and the PM's next save
  in Excel would silently overwrite the edit.
- **A silent bug on day one:** in PowerShell 5.1 a single `Where-Object`
  match is not an array and has no `.Count`, so a one-cell edit skipped the
  save. Excel still echoed the new value, then `Close($false)` discarded it.
  The fix is `@(...)`, and `excel()` now checks the FILE's mtime moved after
  any set, because Excel's echo is not evidence.
- **The model's own upside sits beside the juice (PM, 2026-11-04).**
  `model_view.valuation()` reads the Valuation sheet's "Expected price (Rs)"
  by LABEL from the last save. `engine.book_analysis` sets it against the same
  latest close the juice uses. The row shows `▦ +x% ₹TP`, and the card names
  the multiple and the net-debt date. The orchestrator's live `--day` writes
  the day's close into each model's `CMP` through Excel
  (`model_view.set_cmp`), so the workbook's own Upside row agrees, and it
  prints a MODELS block. A moved model TARGET is flagged: price never moves
  it, so the workbook changed. A replay (`--date`) only reads. The write
  saves the PM's open window, unsaved edits included.
- The vault copy bakes every sheet of every model; it cannot poll or open
  Excel, and the button says so. `build_frontend.py` flags a model that
  fails to render, or that has never been recalculated (formulas with no
  saved values would show as blanks).

### The orchestrator — day-end watch over the case agents (2026-10-26)

PM: *"an orchestrator agent that monitors all company-agents. It will update
all prices on a daily basis, check each sector periodically for updates (say
IT on tuesday, steel on wednesday etc; look at mails, news, give feedback at
market end)."* The **`orchestrator` skill** is the procedure;
**`packages/book/orchestrator.py`** (15-check selftest) does the arithmetic
and the flags; the Claude Desktop task **`case-orchestrator`** runs it weekdays
at 16:15 IST. It is a skill run by the main session rather than a file in
`.claude/agents`, because a subagent cannot start another subagent and its job
is to dispatch the case agents.

- **Every weekday:** `--prices` (every Yahoo candidate, 1mo, ~40s), then
  `--day`. For every watched leg it prints the 1-day stock / sector / own split and,
  for a leg with a case, the bear/base/bull juice at today's price and the PM's
  lean. It writes `data/orchestrator/day_<date>.json`. Flags compare with the
  previous day-end file: own move ≥ 3pp, base juice moved ≥ 1pp, headline
  consensus moved ≥ 1%, a print within 7 days, a refused build, a deal
  cross-check due. **An own-move flag gets a pair-check, never a re-mark.**
  Only a check that finds information sends the leg's agent back to its case,
  off-rota.
- **The rota** (`specs/book.yaml orchestrator:`): Mon cement, Tue IT (PM),
  Wed ferrous & mining (PM), Thu non-ferrous and power, Fri EMS. The book's
  headings are the PM's IMS tags since 2026-12-02: STEEL + MINING became
  FERROUS & MINING, ZINC + ALUMINIUM became NON-FERROUS (`case_bands`,
  `case_valuation` and `case_anchor` moved with STEEL). **Every dictated group
  must sit on exactly one weekday**, and each run refuses it otherwise. A group
  added to `pairs` and missing from the rota would never be reviewed.
- **Sector day:** `--sector today` builds the pack: the window since the
  group's last review (`--mark`, `data/orchestrator/state.json`) and the
  search terms. The skill sweeps those names' mail (sanctioned for this
  sweep, read-only) and news, checks every hit is the right company, writes
  `data/orchestrator/material/<date>/<entity>.md`, dispatches the sector's
  case agents in parallel and runs move_check on every pair. The agents read
  the material file as PM-supplied and still never sweep Outlook themselves.
  The report goes to `data/orchestrator/reports/<date>.md`, in prose.
- **Only legs with a case agent are watched** (PM, same day: *"do not create
  anything for stocks with no agents build yet"*). `orchestrator.watched()`
  filters on the agent file, so a leg without one gets no sweep, no flag, no
  material file and no summary, and joins the watch the day its agent exists.
  A sector with no agent (steel, metals, mining, EMS today) has no sector day:
  the pack says so and nothing is marked. Never scaffold unasked. On
  2026-10-26, 7 of 33 legs had an agent (5 IT largecap, Persistent, UltraTech).

**A silent bug it found on day one:** six of the seven case agents never loaded.
`case_brief.AGENT_TEMPLATE` wrote the description as a plain YAML scalar, and
the IT agents' "the deal list: reported TCV" contains ": ". The front-matter
failed to parse, and Claude Code listed only `utcem-agent` as a subagent. The
description is now JSON-quoted, all seven files were regenerated (only that
line changed), and the case_brief selftest parses every generated
front-matter.

**Watches: a named risk to one pair, checked every day-end (2026-10-27).**
PM, on UTCEM_SRCM: *"It loses if the market decides Shree deserves
UltraTech's multiple, or if petcoke normalises quickly. Watch for both through
Q3: the November dealer price checks, Shree's trade share, and petcoke. On a
daily basis."* Thresholds live in `specs/book.yaml orchestrator.watches`, and
each watch carries `since`/`until` (this one runs to 2027-01-31, through both
Q3 prints). `--day` prints a WATCH block per watch and writes it into
`day_<date>.json`.
- **The multiple gap:** the short's FY28 EV/EBITDA over the long's, at the
  day's closes, on each build's consensus. It was −10.9% on 27-Oct (Shree
  14.02x vs UltraTech 15.75x). WARN at −5%, ALERT at par (I-Sec's 16x/16x), and
  a flag on any 2pp move in a day.
- **Petcoke:** `cp_coke` level and its 4-week change. WARN at $170 (about what
  Brent $127 implies), ALERT at $150 (back to the Q2 cargoes Q3 burns), and a
  flag on a 15% fall in 4 weeks.
- **The Kotak pack's monthly price:** weighted to each leg's regions and set
  against each build's own Q3 `price_path_rs_bag` (UltraTech Oct/Nov/Dec
  Rs373.4/371.5/365.0 all-India; Shree Rs372.7/371.9/370.7 on its mix). It
  fires when a new month lands, and warns 1% or more below the path.
  `build_path()` skips `Sep_exit` and `Q2_avg`, because `"Sep_exit"[:3]` would
  read as September; the selftest proves it.
- **Trade share** is quarterly (Shree 61% in Q2; ≥63% works against the pair),
  so it is printed as a reminder.

The skill (step 4b) runs the watch's narrow `mail_terms` search daily: Nomura's
monthly "Cement channel checks", Kotak's "Construction Materials", dealer
checks, and Shree trade share. It sets the numbers against the build paths. A
watch flag is a prompt to read, never a re-mark. The `case-orchestrator` task
prompt carries the step.

**Targets: a daily search for new house TPs (2026-10-27).** PM: *"Add a daily
narrow mail search for rating/TP changes on every watched leg to the
orchestrator; a new TP goes to that leg's material file and its agent
re-strikes the anchor."* Every case anchors on the houses' targets (the median
implied P/E on IT, and the median implied EV/EBITDA on cement since 27-Oct). Before this, only the
weekly sector day looked, so a target changed on a Wednesday went unseen until
the next rota day. The pieces:
- **The TARGETS block.** `--day` prints, per watched leg, the search terms (one
  `search_terms()` shared with the sector pack), the window since the previous
  day-end, and the targets the anchor HOLDS. `known_tps()` reads them from
  build.json `house_tps`, else `valuation.json`, else the houses named in
  `anchor_why`.
- **The search (skill step 4c).** It keeps only TP and rating mails and reads up
  to 3 bodies per leg. A house at a price not held is new. Each new one goes to
  the material file, and that leg's agent re-strikes off-rota. Under the
  stock-case "Re-striking" rule, a hand-set `anchor_pe` moves to `house_tps` +
  `"anchor"` on its first re-strike, so the brief computes the multiple.
- **The record.** The next `--day` compares held targets day-end to day-end
  and flags `targets RE-STRUCK: House a -> b; anchor x -> y`.

**A silent bug it would have tripped, fixed first** (`analysis.pm_lean`). The
lean was read off the LATEST `price` entry. Agents log the range only, so a
re-strike logged after the PM's lean would have dropped Wipro's −20.6% to the
default base, and moved the Kelly edge with it. Nothing would have raised,
because a default lean is a valid state. The lean is now the latest entry that
CARRIES a `juice_pct`, and `{"clear_lean": true}` clears it explicitly. No lean
had been lost: every leg's last price entry still carried its lean.
orchestrator selftest 43, analysis 20.

**Never on a weekend** (PM, same day: *"do not run it on weekends, at least
the prices part"*). The task is Mon–Fri, but a missed Friday run fires on the
next app launch, which can be a Saturday. So `--prices` and `--day` refuse a
Saturday or Sunday and write nothing, because a Saturday day-end file would
become the next run's "previous". `--force` overrides, and
`--day --date <Friday>` replays a missed Friday.

### Pair grading — the forward record of SELECTION, 2026-10-05

PM, after the sizing backtests found no timing edge: *"Can I assume that making
pairs due to the close fundamental tracking I do for companies is the edge I
can work on?"* The answer was "not from back-casts" — the pairs were formed
after the research, so any back-test of them is partly hindsight — and the
plan was a forward record. *"go ahead, grade at exit and 13w, 1 to 1 pair."*
`packages/book/grading.py` owns every rule and the selftest (22 checks);
`refresh.py` step `pair grading` and daily_review Step 2b' freeze grades.
**BACKEND ONLY since 2026-10-22** (PM: *"keep the pair grading ... in the
backend. remove from front end"*): the "Pair grading — is the selection
working?" block and its Log-a-call form are deleted from app.html
(`gradingBlock`/`wireGrading`). `bk.grading` stays in the `/api/book` payload,
`POST /api/book_call` still records calls, `grading.py --report` prints the
scoreboard, and grades still freeze. It used to sit above the Kelly table on
the Kelly sizing sub-tab, which now holds Kelly alone.

- **Unit:** each dictated pair as ONE long vs ONE short. An episode is a run
  of stored snapshots holding the long long and the short short; a flip or a
  day out ends it (book_io's anchor convention, on stored snapshot dates).
- **Grades:** at **13 weeks** (entry + 91 days, held or not — the thesis) and
  **at exit** (the exit-day open — the exit decision). Entry is the entry-day
  OPEN. Spread is TOTAL return (dividends from `equity_dividends`, Yahoo
  events; an ex-date ON the entry day is not owed). **β-strip** subtracts beta
  x Nifty, beta from the 250 sessions BEFORE entry (≥60 or withheld); **HIT =
  β-strip > 0**. **Rank** = percentile among every ordered long/short pair
  from the sector's F&O names (fo_oi within 30 days) on the same open, same
  window.
- **Rank > 50 exactly when the spread > 0, by construction** — the set holds
  every pair and its reverse. It does not decide hit or miss; it measures how
  much of the sector's opportunity the pick captured, on one scale across
  sectors. Withheld under 4 names: **mining (COAL, NMDC) always withholds.**
  Non-ferrous ranks across zinc AND aluminium names (the tab's grouping).
- **Frozen once, never revised** (INSERT OR IGNORE into `book_pair_grades`).
  Open pairs show a PROVISIONAL to-date grade stored nowhere. A >25% one-day
  leg move inside a window WITHHOLDS the grade — stored closes are split-
  adjusted only as of fetch time, so a split would read as a crash.
- **The call log** (`book_calls`, append-only): thesis, falsifier, conviction,
  expected 13w spread — typed on the Book tab (POST `/api/book_call`; until
  2026-10-22 it also set the Kelly edge, which now comes from the agents'
  leans) or recorded in the daily review. A call more than 3 days after entry is **LATE** and reported
  apart. **The September cohort is all `pre_capture` and has no at-entry
  call — it is graded on price only and cannot be anything else.** The real
  record starts with the first pair entered after 2026-10-05.
- First 13-week grades fall due **2026-12-04**. The scoreboard prints a Wilson
  interval on the hit rate because at n = 2 it is 9.5–90.5%. ~100 graded
  outcomes before it says anything; do not read a fortnight as a verdict.
- Writes `book_calls`, `book_pair_grades`, `equity_dividends` only — nothing
  a pillar reads. Neither the desk page nor the vault copy shows the grading
  since 2026-10-22.

## Price sources have a precedence order — read before adding a feed

Added 2026-08-21. Four adapters wrote `prices` with `INSERT OR REPLACE` and no
`source` column, so the last one to run owned every overlapping date and nothing
recorded who that was. `prices.source` now exists and every adapter writes
through **`packages/core/prices_io.py`**:

| rank | source | |
|---|---|---|
| 40 | `metals_pack` | licensed, hand-dropped, the desk's own reference |
| 40 | `cement_pack` | same broker, same mail, same provenance — cannot collide, it owns only `cement_price_*` |
| 30 | `westmetall` | real LME cash-settlement, free, day-delayed |
| 20 | `wind` | Wind terminal |
| 10 | `fred` | monthly fallback |
| 5 | `yahoo` | equities and exchange proxies |

A write is **refused** when a higher-ranked source already holds that cell, and
the refusal is reported. Equal rank overwrites, so Yahoo can still improve its
own close intraday. A legacy row with `source IS NULL` ranks 0 — anything may
replace it, which is right, because those are the rows of unknown provenance.

**`lme_aluminium` was CME, not LME, and had been for months.** `yahoo_prices.py`
loaded `ALI=F` — a documented proxy that embeds a Midwest premium — into a series
named for the LME. That is invariant 6 exactly, the rule the same file honours
for zinc (`zinc_shfe`, never `lme_zinc`). The gap is not cosmetic: **+142 USD/t,
+4.5%** against real LME cash on 2026-08-20, and across 161 overlapping dates the
store was a **bimodal mixture** — 70 dates within 30 USD/t of LME cash, 65 beyond
80 — depending on whether Yahoo or the pack wrote last. `ALI=F` is now removed
from `CANDIDATES`; do not re-add it.

**Correcting it moved the aluminium scores hard.** The 30-day shock went
−10.09% (CME) to **−15.35%** (LME cash), and economics fell hindalco 3.82→2.51,
nalco 3.97→2.65, vaml 4.03→2.23. The zinc names did not move, which is the
control that says the change is real rather than a bug.

### The correction was invisible until the endpoints were cleaned

Loading 161 rows of LME cash changed **nothing** at first, and looked like it
had worked. The bridge's window resolved to two leftover CME rows:

```
start 2026-05-23  3,720.28  source NULL   <- a SATURDAY
end   2026-08-21  3,344.75  source NULL   <- Yahoo CME, written that morning
```

**A partially-corrected series is worse than an uncorrected one, because it looks
fixed.** `packages/core/clean_lme_aluminium.py` removed 71 rows: 66 weekends (the
LME does not settle on a Saturday, and score dates DO land on them — `as_of` runs
on calendar days) and 5 orphaned CME weekdays. Only aluminium. `lme_zinc` has 66
weekend rows too and they are deliberately kept: those came from the pack, which
carries a full calendar and forward-fills its own LME cash, so its weekends are
the *same measure* as its weekdays. Aluminium's were a different one.

**Still mixed, and known:** `lme_zinc`'s window spans `metals_pack` → `westmetall`
(both LME cash, ~22 USD/t apart) and `alumina_index` spans NULL → `yahoo`. Both
are one measure, so neither is urgent; a shock whose endpoints have different
`source` values is worth checking before trusting it.

**Pre-2026 aluminium is untouched** — ~4,493 rows, still a pack/CME mixture. No
LME cash source reaches back that far, so removing them would leave a hole
rather than a correction.

## Getting LME, alumina and iron ore — search first, then a fetchable mirror

`lme.com` returns **HTTP 403** to automated fetching and its prices are licensed,
which is why `yahoo_prices.RESEARCH_SOURCED` concluded "no live free feed found".
That conclusion was reached by trying `WebFetch` on lme.com alone. **Search finds
both the price and a fetchable mirror**, and `WebFetch` itself works fine here.

| want | route | note |
|---|---|---|
| LME Al/Zn **cash** + 3-month | `westmetall.com/en/markdaten.php?action=table&field=LME_Al_cash` | dated table, ~161 rows, free, **T-1** |
| LME 3-month | Wind `AH.LME`, `ZS.LME` | agrees with westmetall's 3M to ~3 USD/t |
| SHFE aluminium / alumina | Wind `AL.SHF`, `AO.SHF` | current to **T**, CNY/t, VAT-inclusive |
| Dalian iron ore | Wind `I.DCE` | current to **T**, CNY/t |

**Cash and 3-month are different instruments and the gap is not small** —
westmetall's own zinc basis averaged **+84 USD/t** backwardation. The specs price
off cash. Wind's `AH.LME`/`ZS.LME` are the **3-month** (identified by matching
westmetall's 3M column), so they are NOT loaded. No Wind cash code resolves
(`AHC/ZSC/AHS/ZSS` all empty).

**SHFE/DCE are Chinese domestic, not seaborne.** Per invariant 6 they would be
`alumina_shfe` and `iron_ore_dce`, never `alumina_index` or `iron_ore`.

**It does NOT need an agent — corrected 2026-08-21, same day.** The line above
originally said it did. That was inferred from lme.com's 403 without testing the
mirror: **westmetall answers plain stdlib `urllib` with HTTP 200 in ~1.5s.**
`adapters/westmetall.py` fetches and parses directly and is an ordinary cron
step, now in `refresh.py`.

The distinction that was blurred: Wind and M365 are **interactively-authenticated
MCP servers** and genuinely can fail unattended — the vault's own
`daily-morning-orchestrator` carries a KNOWN CAVEAT saying exactly that about
`/mail-read`. `WebSearch`/`WebFetch` are built-in and need no login, and
westmetall needs neither. Three different things.

It also removed a real hazard: the agent version had a model transcribe 161 rows
per metal out of a rendered table. Nothing in the validator catches 3,182 read as
3,812 — in range, weekday, not future. (Cross-checked afterwards: that capture
was byte-accurate on 322/322 rows. The risk was real, the instance was clean.)

**The column guard is the load-bearing part.** Cash vs 3-month is a genuine
instrument difference — westmetall's own zinc basis averages +84 USD/t — so the
cash column is found by matching its header text AND asserting its position.
Tested against four page mutations; the header check alone caught three, and a
header/data desync silently returned the 3-month, which is why the position pin
exists. All four now refuse.

**Day-delayed, and the date must not be moved.** The newest LME row is T-1.
Dating it T would be a look-ahead bug of exactly the kind the `effective_from`
rule warns about. `westmetall.py` validates and refuses a future date, a weekend,
or a value outside 500–20,000 USD/t.

## The silent-arithmetic bug class — read `docs/SILENT_BUGS.md`

**One failure shape has produced every serious bug here.** Not a crash: a lookup
or a divisor quietly wrong, returning a PLAUSIBLE number, raising nothing,
`coverage_ok` still true. Five entries so far — the GLOB date guard that rejected
every valid date, a hardcoded FX rate 9.7% off, an unregistered unit that dropped
an FX leg (95x), an annualisation by elapsed time that read -52.7% for -5.5%, and
a real price move misclassified as a contract roll.

**Nothing in the test suite caught any of them.** Four of five were caught by a
person thinking "that magnitude is not plausible".

**THE STANDING RULE: fix it AND leave a disclaimer at the site** — a comment
naming the wrong value, the right value, and how it was caught. This class needs
it because the corrected code looks identical to the broken code: nothing about
`n_reported` reads as more correct than `n_elapsed`, so without the note the fix
is invisible and any tidy-up can revert it.

Before shipping new arithmetic, the one question that matters: **if this divisor
were wrong by 2x, would anything complain?** For entries 3 and 4 the answer was
no.

## Gotchas that already cost time

- **Port 8765 is the vault's node dashboard** (running since 13 Aug). We use
  **8770**. A bind clash does not error visibly — the other server answers and
  every request 404s as if routing were broken.
- **FRED rejects a browser User-Agent** (`ECONNRESET`); use `curl/8.0`. Yahoo
  requires the opposite. Do not unify them.
- **SQLite GLOB: `_` is a LITERAL underscore**, not a wildcard (that is LIKE).
  `GLOB '____-__-__'` rejected every valid date and passed every test, because
  the tests only checked that bad rows are REJECTED. Every guard needs an
  ACCEPTANCE test too.
- **Digest filenames are `DD-MM-YYYY.md`** — plain `sorted()` orders by day of
  month. Always sort on the parsed ISO date.
- **Yahoo's `range=max` is NOT daily, whatever `interval=1d` says.** It returns
  `dataGranularity: 1mo` for a long history (370 month-END bars for
  TATASTEEL.NS, 1996-2026) and `1h` for a short one (VAML.NS: 481 hourly bars
  over 69 dates). Both parse cleanly and would store as daily rows. Use an ISO
  date — `fetch_bars` routes it through `period1`/`period2`, which holds `1d`
  out to 31 years — and never trust the interval you asked for: `fetch_bars`
  asserts `meta.dataGranularity` now. Range tokens are daily up to `20y`.
- **Yahoo split-adjusts an equity's WHOLE history; the daily load rewrites
  only its window.** Tech Mahindra's 1:1 bonus (ex 30-Nov-2026) left the store
  raw before 27-Aug and halved after it: a −49.6% day that never traded, the
  book's worst VaR day, and a −43.5% since-entry reading for +13.0%.
  `yahoo_prices.load` now detects the re-basing on the oldest overlapping
  dates and re-fetches the whole history. `book_io --fetch-anchors`
  re-checks stored entry anchors against the stored open. A split is NOT a
  `CONFIRMED_ACTIONS` entry: that list is for demergers, which Yahoo leaves
  unadjusted. SILENT_BUGS entry 18. **Yahoo's CONSENSUS does not re-base with
  the closes** (30-Nov capture: TTM EPS halved, FY27/FY28 not), and TechM's
  case read bear +81.9% / bull +128.9% off a halved P/E. So once the closes
  carry a bonus or split, register it in `core/corporate_actions.SHARE_ACTIONS`:
  every Yahoo per-share read (case brief, Analysis, IT panel, Results,
  move_check) moves onto the closes' basis and prints a BASIS note; the brief
  REFUSES a case build whose `per_share_basis.actions` does not list it (re-base
  shares x f; EPS, street pins and house TPs / f); the orchestrator compares
  day-ends across it at / f; multiple_sigma withholds a σ that steps across it.
- **Verify a Yahoo symbol by NAME, not instrumentType.** `ZN=F` is the 10-Year
  T-Note. `ZNC=F` is a dead 2019 contract returning a frozen price. `ALA=F`
  reports `ALTSYMBOL` and is perfectly live. Resolve tickers with
  `packages/adapters/yahoo_search.py` — do not guess (VAML.NS cost three wrong
  guesses).
- **VEDL's price history has an unadjusted demerger**: 773.60 → 271.55 on
  2026-04-30, −64.9%. Anything crossing that date compares two different
  companies. `check_corporate_actions.py` scans for this.
- **Windows are CALENDAR DAYS, not row counts.** The store mixes daily equities
  with monthly IMF series; N rows back is N *months* on a monthly series.
- **`.gitignore` needs `data/*` not `data/`** — git will not descend into an
  excluded directory, so a negation can never re-include the staging file.
- **Write commit messages with the Write tool to a file, then `git commit -F`.**
  PowerShell here-strings mangle quotes and `-Encoding utf8` adds a BOM.
- **`.bat` files need CRLF.** Written with LF they fail as `'M' is not
  recognized as an internal or external command` — cmd mis-tokenises `REM`.
  `.vbs` tolerates LF; batch does not. Convert before testing.
- **An unescaped `)` inside a batch `do ( ... )` block closes it early.**
  `echo Stopping (PID %%p)...` dies with `... was unexpected at this time.`
  The vault's `Stop Dashboard.bat` carries this bug. Use `^(` `^)` or no brackets.
- **git-bash's `/usr/bin/timeout` shadows Windows `timeout.exe`** when cmd
  inherits a POSIX PATH, so a `.bat` that works on a double-click throws a usage
  error when tested from bash. The launch scripts call it by absolute path.

## Where valuation inputs come from

| Input | Source | Note |
|---|---|---|
| price | Yahoo `.NS` | daily |
| shares outstanding | Wind `total_shares`, **BSE numeric codes** (`500440.BO`) | validated: computed mcap matches screener to the rupee for all five names |
| net debt | **screener.in**, Borrowings − Investments | agent-fetched, like Wind |
| EBITDA base | cited 1QFY27 prints ×4 | annualises a peak quarter, so runs high |

Wind covers Indian **prices and share counts only** — `pe_ttm`, `pb_lf`,
`mkt_cap_ard` and every balance-sheet field return empty for `.BO` tickers
while a Chinese control works normally. And Wind's `ev` field for Indian names
is **market cap with no debt** — a plausible number that is not what it claims.
Do not use it.

## Wind MCP

The Wind MCP is callable by the **agent**, not by a Python process. So fetch
and load are separate by necessity: the agent calls
`get_wind_historical_data(ZN.SHF, ...)`, writes the result to
`data/staging/`, and an adapter converts and loads it. Staging files are
version-controlled — they are the dated record of what Wind returned.

---

## Where the reasoning lives

**`git log` is the real record.** Every commit message states what was found,
what was fixed, what was deliberately NOT fixed, and why. Read it before
changing anything — many decisions look arbitrary until you see what they
prevent.

```bash
git log --format='%h %s' | head -30
git log -1 --format=%B <sha>       # full reasoning for one change
```

## Current state (2026-08-17, 29 commits)

**All four pillars score and PERSIST.** `pillar_scores` holds 1,000 rows over 40
dates (2026-06-18 .. 2026-08-14), each stamped with spec_version + code_sha.

| pillar | what | state |
|---|---|---|
| P1+P2 economics | margin bridge, EWMA half-life 10d | live |
| P3 valuation | **spot** EV/EBITDA re-marked at current prices, scored on z | live |
| P3 mood | broker actions + policy, gated by breadth | live |
| P4 guidance | commitments + evidence, linear score | live, one entity only |
| composite | 0.45 / 0.25 / 0.15 / 0.15, renormalised over what scored | live |

Latest composite: vedanta 3.90 > hzl 3.62 > nalco 2.73 > vaml 2.37 ≈ hindalco 2.37.
VAML carries the widest pillar spread (mood 3.77 vs valuation 2.03) — which is
why `combined.py` reports spread and not just the average.

**Not built:** `signals` (no directional call with a falsifier is emitted),
`outcomes` (nothing grades them), the in-flavour/out-of-flavour regime gate
(scoped as Flows — `docs/FLOWS.md`), OI as a conviction modifier, book ingestion,
cement's, mining's and EMS's P4 guidance ledgers, and IT / Autos. **Steel IS
built as of 2026-08-25**, **Cement as of 2026-08-28**, **Mining as of
2026-08-29** and **EMS as of 2026-08-30** — see the sections below.

**The gate that still stands.** The backtest exists now
(`python packages/review/backtest.py`) and has been run. It does NOT pass the
gate and does not fail it either — the sample cannot answer the question:

- composite IC vs forward 5-day RELATIVE move: **−0.17**, |t_adj| < 1
- ~7 non-overlapping windows over 5 names in one correlated complex
- leave-one-out: dropping **vedanta** flips every horizon positive
  (h=1/3/5/10 → +0.04 / +0.01 / +0.07 / +0.35); dropping any other name leaves
  it negative

So the negative headline is one name over one two-month window, not a broken
model. Read the CONCENTRATION table before the IC table — that ordering is
enforced in the output because the IC alone reads as a wholesale sign error.

The live hypothesis it produced, which is falsifiable and worth carrying:
**VEDL's valuation pillar may be scoring a holdco discount as cheapness.** It is
the highest valuation score (3.84 mean) while being a holdco whose principal
asset is a 63.4% HZL stake; `holdco_discount_pct` is specified in `zinc.yaml`
as a `market_layer` column that nothing computes. Do not "fix" this on 40 days
of data — it is a hypothesis, not a finding.

**More dates, not more pillars.** The binding constraint is sample size, which
only time supplies.

**This line used to read "the gate stays shut on extending to a second sector".
It was opened by the PM on 2026-08-25 and steel was built.** The sentence is
corrected rather than deleted, because the gate is still UNANSWERED and a reader
needs to know the extension happened without it being cleared. Steel is a
structurally independent replication rather than a bet on an unvalidated model,
and it adds seven names in a less-correlated complex — which is the only thing
that actually shortens the wait for a decidable backtest. But nothing about steel
makes the aluminium IC decidable. **Do not read any composite in this system as
validated.**

## Steel — built 2026-08-25, and what is load-bearing in it

Seven names from the vault's `Coverage/Steel` roster, four peer groups. The split
is per-cost-stack, not per-label, and it was the PM's call:

| peer group | names | economics |
|---|---|---|
| `steel_integrated` | tata_steel, jsw_steel, jindal_steel, sail | live |
| `steel_converter` | apl_apollo | live but uninformative, see below |
| `steel_stainless` | jindal_stainless | **withheld** |
| `steel_secondary` | shyam_metalics | **withheld** |

**THE STRUCTURAL CLAIM, and it is tested rather than asserted.** Iron ore
captivity sets the DISPERSION; coking coal sets the LEVEL. Nobody in India holds
captive coking coal of steel grade, so a seaborne coal move hits all four mills
and separates them only by EBITDA/t — the thin-margin name takes the bigger
percentage hit. Iron ore is the opposite. Run the three shocks in
`specs/sectors/steel.yaml` `validation.test_1_result`:

    iron ore +$20/t   jindal_steel -9.44%  jsw_steel -7.58%   <- material
                      sail         -0.77%  tata_steel -0.42%  <- immaterial
    coking coal +$20  all four material and negative, ordered by EBITDA/t alone
    HRC +Rs2,000/t    mills all positive; SAIL +0.00%, correctly — it is
                      priced off REBAR, not HRC

**THE GATE ON ALL OF IT IS `market_pct` ON THE ORE LINES, AND IT IS MOSTLY
UNSOURCED.** Those numbers produce the entire test_1 result and only ONE of four
is cited in the 48 digests — Jindal Steel's "captive iron ore targeted ~40% by
FY27-end", a forward target rather than today's share. JSW has a 2030 target.
Tata and SAIL have nothing but sector knowledge. **test_1 confirms the arithmetic,
not the inputs.** `tata 0.05` vs `jsw 0.75` IS the flagship pair; if the true gap
is narrower the pair has far less ore content than the spec claims.

**Iron ore carries a `basis_pass_through`, and it must.** Indian mills buy
domestic ore from NMDC at administered prices, not seaborne. The digests show the
two diverging inside one quarter — "costlier iron ore (NMDC hikes +18% QoQ)"
against "Iron ore 62% Fe stable ~$93/t" in the same fortnight. Applying a CFR
China delta at face value would have read ~nothing in a quarter when domestic ore
rose sharply. Currently 0.50 and provisional, like aluminium's coal 0.35.

**THE FX ASYMMETRY RUNS OPPOSITE TO ALUMINIUM.** Steel revenue is quoted in
RUPEES (`hrc_india_inr`, `rebar_india_primary_inr`) while the two biggest cost
lines are in DOLLARS, so in this bridge a weaker INR is pure cost inflation with
no offsetting revenue leg. That OVERSTATES the real exposure — Indian HRC is
priced off import parity and does lift with a weak rupee, with a lag. Do NOT
"fix" it by repointing the output at `hrc_india_usd`; that creates the opposite
error, a full instant pass-through. Handle it on the input side.

**Two things left deliberately broken, both named in the specs rather than
patched:**

- **APL Apollo nets to -0.73% on an HRC shock.** Output and input are both linked
  to `hrc_india_inr` at ~1:1, so the bridge calls it HRC-neutral when the digests
  plainly say rising coil hurt it. That is the correct output of a wrong
  structure: a converter earns the tube/coil SPREAD and no tube price series
  exists. Same gap that put Novelis on a placeholder. Its valuation and mood are
  real.
- **SAIL's whole 16.64mt sits on one rebar line**, making it the highest-beta name
  by construction (+35.6% of EBITDA on the live window). SAIL is roughly half
  flat product. Fix by SPLITTING the line at the true flat/long ratio, both legs
  summing to 16.64mt — cutting the tonnage instead breaks the volume/base_ebitda
  basis rule. The ratio is a PM number; no digest gives it.

**The denominators are more trustworthy here than in non-ferrous**, because steel
brokers quote EBITDA/t against a disclosed tonnage, so the absolute print is
independently checkable. It reconciles on all five names where both were cited
(e.g. SAIL 4.16mt x Rs9,974 = Rs4,149 cr vs cited Rs41.5bn). The computed
multiple also lands on the sell-side's own: SAIL 6.26x against Avendus quoting
"6x EV/EBITDA".

**VOLUME AND `base_ebitda` MUST STAY ON THE SAME BASIS.** Every steel volume is
the cited quarterly tonnage x4, matching its x4 denominator. SAIL is the trap:
the digests cite an "FY27 volume guide 22-22.5mt" which is 34% above its
Q1-annualised 16.64mt and is probably crude steel PRODUCTION rather than saleable
SALES. Swapping the guide into the volume field while leaving the denominator at
Q1-annualised inflates every `pct_of_ebitda` by 1.34x with nothing raising.

**net_debt does NOT use the screener convention here.** See `SILENT_BUGS.md`
entry 7 — `Borrowings - Investments` overstates it on every steel name with a
cited figure and flips the sign on APL Apollo. Steel uses digest-cited 1QFY27
figures. SAIL is the exception with no cross-check, flagged
`convention_upper_bound`; read its 6.26x as a ceiling.

**Two dead columns in the metals pack, both visible on the Steel tab.**
`scrap_turkey` last printed 2020-12-03 and `coking_coal_contract_qtr` 2022-06-27.
Neither is an adapter bug — `read()` correctly drops `#N/A` strings and
non-positive values, so the zeros that follow never loaded. They are columns the
broker stopped populating. `scrap_turkey` is why a stainless bridge is not
possible. `coking_coal_spot_aus` (col 10) is live and is the one that matters.

## Cement — LIVE 2026-08-28: four scored names, three pillars

The spec landed the day after the prices did: `specs/entities/cement.yaml` +
`specs/sectors/cement.yaml`, zero new engine code except one generic line (see
below). Four scored of nine — ultratech, ambuja, shree, dalmia are the F&O
names; jk_cement, ramco, nuvoco, star_cement, jsw_cement are `peer_group: null`
per invariant 7 (the vault's OI fetch records `status: not_in_fno` for all
five). ONE peer group where steel needed two: the four share a cost stack and
differ by REVENUE REGION, which lives on the entity output lines.

**THE STRUCTURAL CLAIM, tested not asserted (validation in the sector yaml):
regional mix sets the dispersion; fuel sets the level.** A petcoke +$20 shock
hits all four, ordered by EBITDA/t (ambuja -12.3%, shree -5.6%); an EAST-only
-Rs200/t reaches shree at 0.35 of volumes and dalmia at 0.45 while ultratech
and ambuja correctly read ZERO through all-India links. Every denominator is a
cited Q1FY27 print that reconciles to the rupee against volumes x EBITDA/t
(e.g. UltraTech 41.3mt x Rs1,214/t = Rs50.14bn vs the cited Rs50.2bn).

**The bridge grew ONE generic knob for this: outputs now honour
`basis_pass_through`** (default 1.0 — steel regression-verified bit-identical
before anything else was built). Cement's only output series is RETAIL incl.
GST while EBITDA earns NSR (~0.74x the level, empirically and by GST
arithmetic), so every cement output line carries 0.75. The Oct-2025 -9.4%
retail print is the Sep-2025 GST cut (28->18%) passing through — the mechanism
behind the move the PM confirmed as genuine.

**The fuel intensities are DERIVED but double-anchored**: ~750 kcal/kg clinker
x 0.65 clinker factor / 8,200 kcal/kg petcoke GCV = 0.060 t/t, and the check
that makes it believable is that Shree's cited "fuel cost to Rs1.95/kcal (from
Rs1.6)" reconciles exactly with Nomura's cited petcoke USD147/t (= Rs1.59 per
1,000 kcal). Per-company deviations only where cited: UltraTech's green power
47% halves its coal line; Shree's petcoke-to-domestic-coal switch (West Asia
disruption) halves its petcoke and adds a 0.50-basis domestic coal line —
TRANSIENT by management's own framing, restore when contracted petcoke resumes.

**What is NOT live: P4 guidance** — no cement guidance ledger exists, so it
withholds for all four, honestly. The raw material is in the digests (Ambuja
"FY27 vol +8%", UltraTech "cost +Rs130-140/t qoq peaking 2Q", Dalmia "~67mtpa
by 3QFY28"); building `specs/extracted/cement_guidance.json` is the next step,
steel's playbook. Ambuja's volume guide is the SAIL-class trap-in-waiting: it
guides +8% while running -7% on a deliberate "value over volume" share cession.

**Mood carries a known bias worth a PM decision**: the extractor classifies
"maintains SELL, FV raised (rollover)" as tp_change/+1 at half weight. Kotak
rates the ENTIRE cement pack SELL/SELL/SELL/REDUCE while rolling FVs forward,
so cement mood reads more positive than the house view it summarises
(ultratech +17/-1). Same calculus steel lives with — changing it changes
steel's stored mood too, so it is flagged rather than patched.

**Extraction traps recorded in the extractor itself**: #JKCement bullets that
are actually about JK LAKSHMI (guarded in named_in), "ambuja" resolving to
GUJARAT AMBUJA EXPORTS and "dalmia bharat" to DALMIA BHARAT SUGAR on Yahoo
(the search-first rule paid twice), and no bare #Cement tag (sector, not
entity).

## Cement prices — the feed underneath (landed 2026-08-27)

`adapters/cement_pack.py` reads the **Daily Cement Pack**, the second attachment
on the same Kotak mail that carries the metals pack. Six regional series —
North / Central / East / West / South / all-India — **monthly, 2014-04 to
current, in Rs per TONNE**, source `cement_pack`. The Cement tab is 11/11 priced:
those six plus `cp_coke`, `thermal_coal_seaborne`,
`thermal_coal_indonesia_6322`, `brent`, `usdinr`, which were already landing.

**THE OCTOBER 2025 DROP IS GENUINE. DO NOT "CORRECT" IT.** PM ruling
2026-08-28. All-India fell **−9.37%** in one month, every region −8.0% to
−11.4%, and it is by a wide margin the largest monthly move in 149 months — the
next-worst is −4.43%, and October's own seasonal mean is −0.16%. Every property
that normally marks a rebasing is present, which is exactly why this note
exists: **it was a real price collapse.** No cleaning, no exclusion window, no
allow-list entry. A P1 window spanning Sep→Oct 2025 SHOULD book it. Treat this
the way `tape.py`'s `CONFIRMED_ACTIONS` treats the eleven 15% equity jumps that
are real market moves — marked, understood, and drawn through.

**"Daily" is the MAIL, not the prices — and the distinction is the whole shape
of this feed.** Region-wise: yes, five regions plus all-India. Daily: **no.** The
2026-08-27 and 2026-08-28 captures were diffed and the price sheet is identical
to the fourth decimal — all six regions, all 149 months, the in-progress August
column included. Cement is the only sector here whose OUTPUT price is monthly
while its whole cost stack is daily, which is why the pack is worth re-reading
each morning anyway: **the cost side moves every day and the price side does
not.** Consequence for the load: an unchanged current-month value is left on its
stored date rather than re-stamped, per `series.py` rule 2 and invariant 3. The
current-month column's true update cadence is still unknown — two adjacent
captures cannot separate weekly from month-end — and the load does not need to
know, because it keys on the value rather than a predicted schedule.

**The M365 connector works for THIS pack and not for the metals pack.** Worth
stating plainly because `outlook_pack.py` exists entirely to route around that
connector, and a reader who knows why will assume the same is needed here. The
metals pack is TALL — ~4,760 dated rows — so the ~200k-character cap truncates it
to the oldest ~830 and it never contains today. The cement pack is **WIDE**:
dates run across the columns, the whole four-sheet workbook is 336 lines and
~70k characters, and the connector returns all of it, current to the morning.
One `read_resource`, ~18k tokens, no Outlook automation.

**Rs/TONNE, and the 20x is done in the adapter on purpose.** The sheet prints
Rs per 50 kg bag. `bridge.py` multiplies an ABSOLUTE delta by a tonnage, so a
Rs/bag delta against a tonnage basis understates the revenue leg by exactly 20x
with nothing raising. Rs/t also matches steel's `hrc_india_inr`. The staging
`.tsv` keeps the source's own Rs/bag numbers; divide by 20 to get back.

**Three traps in the sheet, all live, all guarded:**

- The **date convention changes mid-series** at 2019-10-01 -> 2019-11-30: the
  first 67 columns label a month by its first day, the rest by its last. Every
  column is normalised to (year, month).
- The **current month is a month-to-date average**, so stamping it at month end
  writes a FUTURE row — which moves `bridge.py`'s default `as_of` for every
  pillar, silently. This one actually happened; it is entry 8 in
  `SILENT_BUGS.md`. Stamp is `min(month_end, capture_date)`, capture date read
  from the staging filename, future dates refused.
- The **six region labels appear three times** — levels, then mom change, then
  yoy change. A naive label match loads DELTAS as levels. Guarded twice: first
  block only, plus a Rs/bag plausibility range a delta block cannot pass.

### The pack's numbers arrive a week early, in Kotak's own note (2026-10-01)

PM, after September's column moved every cement score ~2.5 points in one
session on 30-Sep: *"This cement pack is ass."* A sweep of September's broker
mail found that **Kotak's monthly "[Kotak] Construction Materials" channel-check
note (23-Sep) carried the pack's September numbers exactly**:
+3.5/+3.0/+2.1/+1.3/+1.0% E/S/W/N/C, +2.2% all-India. Rebuilt levels match the
pack to 0.04%. `adapters/cement_check.py` loads that note as an EARLY print of
the same `cement_price_*` ids, with source **`kotak_check`** (rank 35, below
`cement_pack`). It is not a proxy, so invariant 6 does not bite, but the
source tag keeps provenance visible. It is staged by full-refresh Step 2b'
and loaded by the `cement check (staged)` step.

**The pack supersedes it twice over.** The loader skips any month the pack
already carries. `cement_pack.py --load` DELETES `kotak_check` rows for every
month it carries, or the 23rd and the 30th would stand as two prints of one
month. Replayed on September: the economics flip would have landed on
**23-Sep instead of 30-Sep** (dalmia 1.77 → 4.44), and the pack's arrival
replaced all six rows.

**The other houses are deliberately NOT loaded, and the reason is measured.**
Early-month notes are ANNOUNCED hikes (Nuvama 03-Sep: Central +Rs35–40/bag,
realised +Rs3; Nomura 08-Sep roughly 2x). Late-month notes agree on all-India
(Kotak +Rs8, IIFL +10, Elara +7) and DISAGREE on regions: East is +3.5% on
Kotak, flat on JPM and IIFL. That East print is what puts Dalmia and Shree at
the top of the cement table. Nomura quotes trade prices (~Rs330, against
Kotak's ~359), a different basis. Only Kotak's note IS the pack's number. A
cross-house check shown beside it is the scoped next step, not yet built.
The IndiaMART watch got September wrong in every region (South −0.6% and West
−0.8% against +3.0/+2.1%).

### The pack lands ~15 days late — hence the IndiaMART watch

PM figure, 2026-08-28: the pack's prints are about a **fortnight** behind. Cement
takes its hikes at the start of a month, so by the time the priced series carries
a move it is no longer tradeable. `adapters/indiamart_cement.py` exists only to
close that gap, and its scope is deliberately narrow: **a warning on the Overview
tab when several regions move together.** Nothing else.

**IT WRITES TO `cement_watch*`, NEVER TO `prices`, AND NO PILLAR READS IT.** Three
reasons; the third is the one that would actually bite. These are marketplace
ASKS, not transactions. They carry no date, so they fail the citation standard.
And `prices` is where the CLOCK comes from — a daily-printing scrape would let
`latest_daily_date()` hand an IndiaMART ask the as_of for the whole book, which
is SILENT_BUGS 8b invited back in through the front door.

**The signal is a MATCHED-PAIR median, not a median.** Listings carry stable
product ids in their URLs, so the reported move is the median % change across
only the ids present in BOTH captures. A plain median of a marketplace page moves
when the PANEL churns, which it does all day for commercial reasons that have
nothing to do with cement. `n_matched` is printed beside every figure: 0.0%
across 40 matched listings and across 4 are different statements.

**Two limits that are not fixable by better parsing.** Every rupee figure on the
page comes from the promoted "Best Sellers" rails — the visible result grid says
"Request a quote" and carries no price — so this samples PROMOTED inventory, a
selection the tool cannot see around. And there is **no date anywhere in the
HTML**, so there is no history: the series starts the day capture started
(2026-08-28, 1,032 listings across 5 regions) and can never be backfilled.

**Thresholds are UNCALIBRATED on purpose and the page says so.** With no history
the panel's own day-to-day noise floor is unknown, and a number guessed now would
either scream every morning or never fire. `--report` stays in CALIBRATING mode
for 15 captures, printing moves and refusing to alert; the Overview renders that
state as a quiet line rather than nothing, because an absent banner would read as
"no move" — the one thing it does not mean. `python packages/adapters/
indiamart_cement.py --selftest` covers eight alert scenarios including the
non-firing ones.

### The store clock changed because of this, and it is not a cement detail

**`as_of` is `series.latest_daily_date()`, never `MAX(date) FROM prices`.** PM
decision 2026-08-27: **a coarse series contributes its SHOCK but must not set the
CLOCK.** Removing cement's future dates fixed the symptom and left the cause —
even correctly stamped, the in-progress month sits on the capture date, so
`MAX(date)` runs a day ahead of every equity close and `run_scores.py` would
stamp a score a day after the prices it is built from, against 1,407 stored
dates where the two agree. Five call sites now go through the helper:
`run_scores`, `bridge`, `mood`, `mood_bias`, `whatif`. `iron_ore` (FRED monthly)
was always coarse too and had simply never been the max.

**Cadence is MEASURED, not listed** — an explicit list of monthly ids is right
today and silently wrong the first time somebody adds one without reading this,
the same maintenance failure as an unregistered unit or price source. And it is
the **median** gap over the last 8 prints, not the last gap: on 1 September the
cement series holds 2026-08-31 and 2026-09-01, one day apart, so a last-gap test
calls it daily on exactly the month seam. `python packages/core/series.py
--selftest` tests both directions — the seam and a daily series with a long
holiday break that must NOT be demoted.

**The level disagrees with Nomura's and it is NOT resolved.** Kotak reads ~353
Rs/bag all-India in Jul-Aug 2026; Nomura's channel checks in the digests read
~321-326 and say explicitly "trade prices". ~9% apart, so they are probably
trade versus a trade/non-trade blend. Deltas are what reach a score, so a
constant offset is harmless — a divergence in the CHANGES would not be. The ids
claim no basis (`cement_price_<region>_inr`), per invariant 6.

**What the spec still needs, and one thing it must decide.** Peer groups,
volumes, `base_ebitda`, intensities, `market_pct`. The decision with no default:
**which regional price each company sells into.** Cement is a regional market in
a way steel is not — a South-heavy name and a North-heavy name do not share an
output price, and the pack gives all five regions precisely so that can be a spec
choice rather than an all-India fudge. The digests support it: on the August
print East ran -2.25% m/m and North +0.36%.

**Three sheets are captured but NOT loaded**, listed so "read" is never mistaken
for "loaded": `Volumes` (DIPP all-India monthly production, '000 t, back to
2004 — a demand indicator, and putting a tonnage in `prices.close` would let the
bridge shock it), `Valuation` (Kotak's comparative table incl. **EV/ton of
capacity** and EV/EBITDA — real P3 inputs, and valuable because Wind returns
empty for every Indian fundamental field), and `Stock`. Unlike the metals pack
there is no urgency: the connector returns the full history every morning, so
"a series you are not capturing today is history you cannot recover" does not
apply here.

## Mining — LIVE 2026-08-29: three scored names, volumes as a driver

PM instruction verbatim: NMDC, Coal India, Hindustan Copper; leave Lloyds
Metals; NMDC gets the effect of volumes every month; Coal India gets volumes
plus e-auction premiums in economics; Hindustan Copper is normal. Two peer
groups — `mining_bulk` (nmdc, coal_india) and `mining_copper`
(hindustan_copper, a singleton). **Hindustan Copper is NOT in F&O and is
scored anyway — that is the PM's explicit invariant-7 exception, recorded in
`specs/sectors/mining.yaml`. Cash-only expression: long/avoid signal, never a
pair leg.** Zero new engine code, zero placeholders.

**THE STRUCTURAL CLAIM, tested not asserted: THE DRIVER SETS THE NAME.** The
inverse of steel/cement — these three sell on three unrelated mechanisms
(NMDC's own circulars, CIL's SWMA auction premium, LME copper), and the
validation runs in the sector yaml show every shock reaching exactly one
name. The interesting spread is cross-sector: an NMDC cut is NMDC-negative
and JSW/JSPL-positive on external ore.

**VOLUMES ARE A SCORED DRIVER — the first sector where they are.** Both PSU
miners file monthly. The mechanism costs no engine code: a `volume_effect`
output line links a trailing-12M volume series and carries EBITDA-per-mt in
its `volume` field, so the ordinary volume x delta arithmetic yields
EBITDA/t x d(TTM tonnes). TTM is what makes monthly prints meaningful — its
MoM delta is exactly the YoY monthly increment, so monsoon seasonality
cancels. And the TTM needs NO history chain: every filing carries this-year
AND last-year, monthly AND FYTD, so `TTM = FY_prev_total + (FYTD − FYTD_LY)`
comes out of ONE document; gaps cost a point, never the months after it.
Scale: the 60-vs-55mt NMDC FY27 guidance debate is worth ~10.7% of its
EBITDA through this line; CIL's July print alone stepped TTM offtake
751.5 → 761.5mt (+17.4% YoY month).

**E-auction premiums enter as a REALISATION SERIES, and they are material.**
`coal_eauction_realisation_inr` = notified base Rs1,614/t x (1 + the SWMA
filing's CIL-total monthly premium). The base is derived (Kotak's cited Q1
auction realisation Rs2,321/t / 1.438) and the 1.438 is CROSS-VALIDATED: the
SWMA Q1 volume-weighted premium computes to 43.8% against UBS's independently
cited "avg 44% in Q1". A 10pp premium month = ±3.4% of CIL EBITDA; the
observed 2026 range (33%..51%) spans ~6%. The FSA leg (87% of tonnes) sits on
a derived Rs1,487/t series that moves only on a notified hike — deliberately
near-static, `kind: manual` in freshness so it never false-alarms.

**THE NMDC BASIS BREAK — the catch that would have been a fake price crash.**
NMDC's circulars changed basis on 2026-01-09: through Nov-2025 the FOR prices
are INCLUSIVE of Royalty+DMF+NMET, from Jan-2026 EXCLUSIVE. Naively loading
the sequence books a ~Rs1,000/t January "cut" (5,600 → 4,600 lumps) that is
~18% basis redefinition — consistent with 15% royalty x 1.32 gross-up.
`mining_filings.py` parses the basis SENTENCE of every circular and refuses
anything not `ex_royalty`; the series therefore starts 2026-01-09 and the
eight older circulars are recorded-and-refused, not loaded. Corollary: the
royalty input lines (intensity 0.25 of the price move, both legs) are
anchored by the same wedge plus JPM's royalty/t prints.

**Data plumbing, and where the upkeep seam is.** `adapters/mining_filings.py`
(--fetch/--load/--selftest, both steps in refresh.py) parses coalindia.in's
monthly production/offtake and SWMA pages — timely, ~1st of the month — and
NMDC's CMS API (the Angular bundle's own public read key). **The NMDC website
lags ~6 months**, so NMDC's recent months and price changes are hand-entered
into `specs/extracted/mining_prints.json` from the digests, every row
source-noted; the fetch picks the site back up whenever it catches up, and
identical months overwrite at equal rank ("filing", 40, registered in
prices_io). Two CIL months (May/Jun-26) are OCR scans the parser refuses —
hand-verified into staging with digest corroboration recorded. THE MONTHLY
CHORE: when a digest carries NMDC's monthly print (~2nd-4th) or a circular,
add the row to mining_prints.json; CIL needs nothing.

**Extraction traps, both measured live in the corpus before writing the
patterns:** bare `\bHCL\b` is HCL TECHNOLOGIES all 11 times (the bare-JSW
class — Hindustan Copper matches full name and tag only), and `\bNMDC\b`
matches inside "NMDC Steel" (NSLNISP, the demerged plant — also the "NSL"
whose receivables sit on NMDC's book), guarded by a named_in() sentence
disqualifier, the JK Lakshmi mechanism. Yahoo search paid again too: a bare
"NMDC" query returns NMDC STEEL first, so the CANDIDATES pattern requires
"nmdc ltd".

**Financials are primary-sourced** (HC has ZERO broker coverage in 47
digests — 7 mentions, all tags): BSE-filed results/AR/decks, all three share
counts cross-checked to BSE's MktCapFull to the rupee, net debt on the
borrowings-minus-cash convention (all three are NET CASH; CIL by Rs38.5k cr,
the biggest in the book). Three caveats that will bite if forgotten: NMDC's
base quarter is ~10% flattered by a Rs10.9bn inventory build (Elara adj
24.7bn vs Kotak 27.4bn — the volume line watching the sales ramp is also
watching this unwind); CIL's FY27 EBITDA prints are basis-fights after an
accounting-policy change (anchor on EBITDA/t ~Rs610 and volumes); HC's
2,032 cr base annualises a 54%-OPM quarter at record LME copper, and a
fund-raising intimation (BSE 27-08-2026) may dilute the share count.

**P4 withholds for all three** (cement-consistent; weight 0.00). The next P4
step writes itself: NMDC's 60mt guide and Emkay's 815mt CIL model graded
MONTHLY against the TTM series. Mining's mood: NMDC scores (fresh mid-Aug
actions), CIL's results-week actions have decayed past the half-life, HC has
nothing to extract — all three states honest.

## EMS — LIVE 2026-08-30: the first non-commodity sector, forward P/E leads

PM instruction verbatim: "Dixon, amber, kaynes, PGEL. Find a method to score
them, they are harder to track btw ... along the lines of 1 year fwd P/E
valuations majorly and maybe some commodity prices. Self-valuation score is
fine, other economics is difficult, if you can, figure something out." One
peer group — `ems_assemblers`, all four F&O — plus syrma_sgs and avalon at
`peer_group: null` (not_in_fno), tracked not scored. Zero schema changes.

**THE METHOD: P3 forward P/E is the lead pillar; economics and guidance
withhold by construction.** These are converters (the APL Apollo finding at
sector scale) whose binding cost drivers per the digests — copper-clad
laminate, resin — have NO price series at all, so a margin bridge would run
on unsourced intensities and carry economics' 0.50 composite weight. The
composite renormalises to valuation 0.60 / mood 0.40 effective. "Maybe some
commodity prices" landed as the tab's context panel (copper, aluminium, HRC,
brent, USDINR), linked from no spec.

**THE DENOMINATOR IS DATED CONSENSUS, NOT A YAML CONSTANT.**
`adapters/yahoo_estimates.py` captures Yahoo's earningsTrend daily (crumb
dance, stdlib-only, unattended-safe) into `estimates` — the table that had
the right shape and zero rows since the schema was written. NOT into
`prices`: anything there becomes bridge-shockable (`_series_in_store()`),
the reason cement_pack refuses to load its own Valuation sheet. The feed was
cross-validated against the digests before being trusted: PhillipCapital
"35x FY28E EPS of Rs16" vs Yahoo PGEL FY28 16.56; CLSA "52x FY28 PE" vs
Dixon FY28 281.6 at CMP. Both agree.

**THE SCORE: since 2026-09-05, a 50/50 BLEND of the peer PEG ratio and an
own-recent z.** raw = 0.5·ln(PEG/group median)/ln(1.5) + 0.5·z_own, in
anchor units (1.0 = the act threshold on either component), hill k = 1.0.
The original raw was the peer ratio alone, and its first week demonstrated
its blind spot: the four names sold off -2.6%..-8.8% as a block, every
common move cancelled out of ln(PEG/median), and the PM saw "4 straight
lines". z_own is each name's fwd P/E against its OWN last 60 days
(OWN_WINDOW_DAYS), sd floored at 0.5% of the window mean so a quiet window
reads "no signal" rather than z=30; a window under 15 points falls back to
the peer ratio alone, flagged in detail.raw_basis. W_REL/W_OWN in
valuation_pe.py is the PM's volatility knob.

**Where z_own's history comes from — the reason it is honest.** Long
own-history is still IMPOSSIBLE (no free source carries historical
consensus; realised-EPS reconstruction is look-ahead), but every capture
carries Yahoo's own 7/30/60/90-days-ago estimate values — point-in-time
records, dated by offsetting the capture date. Those anchors plus the daily
captures give a stepwise forward-EPS series reaching ~90 days before the
first capture; closes over it give the daily fwd P/E window. **The blend
RE-RANKED the group on day one, and that is the design speaking:** Dixon's
upgrade cycle (+10% estimates, 90d) makes it CHEAP against its own window,
lifting it from the group floor (2.29 old raw) to mid-pack (~3.5); Kaynes,
which de-rated after its cuts, took the floor. PEG = (close/FY2 EPS)/growth
per the 2026-09-03 desk convention (numerator and denominator describe the
same year). The full own-history variant at ~120 captures remains the
recorded intent in `specs/sectors/ems.yaml pillar_3.reference`.

**`pillar_3.metrics` FINALLY HAS A READER.** It was written in all five
sector specs and consulted by nothing (the `effective_from` shape).
`run_scores.py` now dispatches on it: `pe_forward_peg` routes to
`valuation_pe.scores_for_group()` (group-at-once, memoised — a relative
score does not exist name-by-name); everything else takes the EV/EBITDA
path untouched.

**Consequences to expect, stated before they are noticed:** a name's score
can move on a PEER's revision with no news of its own (peg_median and
n_group ride in detail); the strict capture<=as_of rule (westmetall T-1
logic) means the live score uses a consensus ~1 trading day behind the
close, and the first scored date was the first capture date (2026-08-29);
and PEG treats consensus growth as deliverable — Kaynes reads mid-group
partly BECAUSE its E was cut 19% in 90 days. That is why **rev_90d
(estimate-revision momentum) rides beside the score everywhere but inside
it nowhere** — Yahoo's own 90-days-ago fields make it computable from one
capture. First cross-section, 2026-08-29: amber P3 3.87 (PEG 0.66, revisions
-5%), pgel 3.40 (0.79, -19%), kaynes 2.67 (1.07, -19%), dixon 2.29 (1.22,
**+10% — the only name being upgraded**, the Vivo JV). The score and the
momentum disagree on Dixon by construction; hiding either half would make
the other read as a verdict.

**Gates (withhold rather than guess):** capture older than 30d (the feed is
daily; older means it broke), fewer than 5 analysts on FY1 (PGEL sits at 7 —
the floor is under it deliberately), FY1/blended EPS <= 0, growth < 5%
(PEG explodes as g->0), fewer than 3 computable names (a median of two is
just the other name — one gated name can therefore withhold the GROUP).

**Extraction traps, measured live before writing patterns:** bare \bDixon\b
(65), \bAmber\b (53), \bKaynes\b (32), \bSyrma\b (7) are all clean in the
corpus; "PG Electroplast" appears ZERO times — #PGEL is the entity's only
handle. The "Avalon" in aviation bullets is the AIRCRAFT LESSOR (the
18-08-2026 digest flags it itself) — named_in() disqualifier on
leaseback/lessor/Akasa/aircraft. "amber flag/light" is guarded pre-emptively
(re.I matching; zero corpus hits today). #EMS (33) is a sector tag, never an
entity.

**Two registries were already one sector stale when found** — mining had
been added to neither `mail_watch.KEYWORDS` nor `valuation_pairs.GROUPS`.
Both fixed with the EMS pass; ems is deliberately ABSENT from
valuation_pairs (it replays EV/EBITDA z-history, which EMS does not use).

## What P1 is — settled 2026-08-18

**P1 is an isolated SHORT-TERM score. It is not a forecast and must not be
presented as one.** The PM's decision after the test below. Treat it as the
standing definition, not an open question.

Tested per company against its OWN price — no pairs, no ranking — weekly over
268 observations, 2021-2026:

| | corr. with move ALREADY PAST | corr. with move STILL AHEAD |
|---|---|---|
| nalco | +0.40 | +0.14 |
| hindalco | +0.50 | +0.16 |
| hindustan_zinc | +0.39 | +0.11 |

Forward correlation decays to ~0 by 13 weeks (hindalco +0.006). Bucketing
forward 13-week returns by score level is non-monotonic: the TOP bucket is never
the best of four for any name, and for hindustan_zinc it was the worst.

**Nothing in the bridge needs fixing.** P1 is built from PUBLISHED commodity
prices; the shares are priced off the same prices and react within days. A score
derived from public data can be faithful but never early. **Do not try to lift
P1's predictive power by retuning the curve, the EWMA, the anchor or the
weights** — the ceiling is informational, not parametric.

Two fixes that made the score MORE CORRECT without making it more predictive
(which is itself the evidence): repricing zinc off LME, and pricing cp_coke at
all. HZL's score dispersion doubled, sd 0.293 -> 0.588, and its lead/lag ratio
did not move.

### Where a forecast could come from instead

The part of the model that is genuinely private is the part that never varies:
tonnage volumes, contracted realisations against spot, when cost positions were
locked, captive-supply share shifting. All four sit in the specs as fixed
`verify: pending` constants.

They are one change, not four: **turn a static parameter into a dated, sourced
series and have the bridge read it as-of.** `effective_from` is written in every
spec and read by NO scoring code today.

**The data does not arrive as a feed.** Every automated source here is a price
feed; these four come from disclosures — quarterly production filings, concalls,
capex announcements — at quarterly cadence, event-driven. That is the extraction
layer doing the job it was designed for, not a new adapter.

**They belong in the `economics` table, not in YAML.** It already has
`effective_from`, `source_note NOT NULL`, and a CHECK rejecting an intensity with
no provenance. `db_state.py` labelled it "superseded" — that was wrong and is now
corrected; the label held only for STATIC intensities. YAML keeps the structure
that never changes (which lines exist, what each is priced off); the DB holds
what the value was, when, and who said so.

**The rule that decides whether any of it is honest: a dated value carries the
date the market COULD HAVE KNOWN it, not the date it physically happened.** Q2
production is about July-September and knowable in October. Utkal starting in
October but announced in July dates from July. Get this backwards and the
backtest improves beautifully and means nothing. `source_note NOT NULL` is what
forces it to be written down.

### Testing decisions, so they are not relitigated

- **Weekly beats monthly, and take the week's CLOSING print, not its average.**
  Averaging lost on every row (13w hold, 1:1 MV: 53% / +0.86% vs 55% / +1.29%) —
  a weekly mean is centred on Wednesday, adding lag to a signal already built
  from a difference of levels.
- **13 weeks is the horizon.** 2-week holds are below a coin flip (48% at 1:1);
  the edge peaks at 13w and decays past 18w.
- **Always report 1:1 market value beside 2:1.** A 2:1 book is 33% NET LONG. In
  a rising tape it flatters everything: across every cut, 2:1 lands 60-65% and
  1:1 lands 52-56%. The gap is market exposure, not skill.
- **Only 2021+ is testable.** Every spec is `effective_from: 2026-04-01`.
  Hindalco's Mahan/Aditya smelters ramped 2013-16 and tripled its Indian
  capacity; nalco-on-hindalco beta ran 0.28 (2015) to 1.14 (2026), r2 0.10 to
  0.60. Earlier tests measure a structure that did not exist.
- **The vault's four-regime model does not survive.** 74% came from testing
  inside one aluminium bull market; over 170 months it is 52% at 2:1, ~50% at
  1:1. Ported as `packages/review/regime_pairs.py`.
- **The zinc pair has no P1 signal by construction.** hindustan_zinc and vedanta
  score within 0.001 of each other (sd 0.041) — same two revenue lines, VEDL's
  scaled by the 63.4% stake, which `pct_of_ebitda` divides straight back out.
  What separates them is holdco discount, i.e. P3. Do not rank them on
  economics.

**Numbers still provisional** (`verify:` in the specs): all intensities, NALCO's
alumina surplus tonnage, VAML's alumina `market_pct`, the coal
`basis_pass_through` of 0.35, Hindalco's `base_ebitda` (the only unsourced
denominator), VAML's derived share count, and VEDL's **pre-demerger** net debt —
which makes VEDL read dearer than it is, so its cheapness survives its own bias.

## The Company tab — transcript-only coverage, added 2026-09-14

PM instruction: *"a 'company' tab in the frontend, an option to select
companies, put avalon in it... The end goal is to have a past coverage and
analysis of the stocks in such a manner that I can read and get done with the
company in depth."* First name: **Avalon Technologies (AVALON)**.

**It scores NOTHING and must not.** Avalon already sits in `specs/entities/
ems.yaml` with `peer_group: null` (not in F&O, invariant 7). This tab is a
READ surface: `data/companies/<slug>/dossier.json` → `engine.company_view()` →
`/api/company` → `#s-company`. No adapter writes to it, no pillar reads it,
nothing here reaches `pillar_scores`. Putting a transcript-derived revenue
number anywhere a bridge could shock it is the `estimates`-vs-`prices` lesson
again.

**The universe is the folder list**, deliberately — `company_list()` globs
`data/companies/*/dossier.json`. Adding a company is a directory, never a code
change, and a sector shows the sub-tab only when it has a dossier. The
one hardcoded company list in this system is the thing that would rot first.

**Since 2026-09-16 it is NOT a top-level tab.** PM: *"The company analysis
sits out like a sore spot. Keep it within the sectors only, add a tab within
each sector that says company historical analysis."* So each sector's
sub-view bar carries a **Company historical analysis** tab, shown only where
that sector has at least one dossier, and the picker offers that sector's
names alone. Every dossier carries a top-level **`sector`** key (an
`engine.SECTORS` id) — the skill writes it; `_company_sector()` falls back to
the entity spec matching `tickers.nse`, then the `entities` table, and an
unresolved dossier is reported as `company_unplaced` on the nav and on every
Company sub-tab rather than dropped. Coforge needed the explicit key: IT has
no specs and the `entities` table holds no NSE symbols. `/api/company` takes
`sector=`; a slug outside that sector falls back to the sector's first name.
A non-scoring sector (IT) used to hide the sub-view bar entirely; with a
dossier it now shows the bar with the three scoring tabs hidden and its panel
reachable as Prices & Watch. Three dossiers today: Tata Steel → Steel, Avalon
→ EMS, Coforge → IT.

### What 14 transcripts actually produce

Q4FY23 (29-May-2023, the inaugural call) through Q1FY27 — **14 consecutive
quarters, no gaps, and that is the entire history**: Avalon listed in April
2023, so 14 is not a sample, it is the population. Downloaded from
screener.in's concall list, which links the company's own IR PDFs; plain
`urllib` with a browser UA, no login, ~122k words, all digital (no OCR).

Ten of fifteen module keys populate from transcripts alone. **Five cannot and
are rendered as named holes with the document that closes each** —
shareholding (needs the pattern filing), market share (needs peer revenues),
ratios and valuation (need a screener export), stock (needs prices). An
absent module reading as "nothing happened" is the one thing it must not do.

### The guidance ledger is the product, and it leads the page

20 commitments harvested and graded: **7 miss, 6 beat, 1 met, 6 pending.**
Sorted misses-first, because a scoreboard that opens on the wins is a
brochure.

**A revised commitment is graded against the ORIGINAL.** FY24 was guided at
+25-30% revenue and 12-13% margins, cut to 15-25% one quarter later, then to
"lower end with a negative bias", then replaced with a **degrowth** forecast of
8-10%. It landed at **-8.2%**. That is a MISS, and the note says so explicitly:
*miss against the original commitment; met against the guidance as reset.* A
company that resets guidance does not get to launder the first promise.

The mirror image is FY26: guided 18-20%, **raised four times in four
consecutive quarters** (23-25 → 28-30 → ~40) and still beaten at +46%. Same
management, same disclosure habit, opposite sign. Both rows are on the page
and neither is smoothed.

### The finding that no single call contains

**US manufacturing share went 28% → 11% → 28%.** Management drove it down
deliberately (stated target 85:15 India:US, ~55-60% of US customers approved
for transfer to India), reached 11% by Q2FY25 — and then it climbed back to
28% by Q1FY27 as new US wins landed. **At Q1FY27 the target was quietly
restated as "naturally settle at around 20%".** The reversal is never named as
a change of plan on any call; it is only visible as a series. That is exactly
what a 14-quarter dossier is for, and it renders as an amber callout above the
table rather than as a row you have to notice.

### Flags are rendered, never resolved

Three unreconciled conflicts are carried on the page rather than silently
picked, per the silent-arithmetic rule:

- **FY23 revenue is PRINTED in the transcript as "INR44.7 crores"** against a
  Q4 of 272 and an FY23 gross margin of 338 — impossible. Reconstructed as
  ~944.7cr and flagged; module 9 must take it from a filed statement. A second
  instance on the same call prints FY25 capex guidance as "FY'20".
- **Q1FY24 gross profit is 77cr on its own call and 80.0cr when the Q1FY25
  call restates it** (32.8% vs 34.0%).
- **June-24 net working capital is 156 days on the Q1FY25 call and 163 days
  when Q1FY26 restates it.**

None is large enough to change a view. All three are the shape that is.

### Plumbing

`/data/companies/...` is a read-only passthrough in `serve.py` so a citation
links AT the filed PDF and its long-form note; it is confined to
`data/companies/` **after** normalisation, and `.md` is served as `text/plain`
so a note opens in the tab instead of landing in Downloads. Refusal and
acceptance are both tested (200 on the pdf and the note, 404 on a traversal
and on a missing file) — per the GLOB lesson, a guard needs both.

Company data lives under gitignored `data/`, like the book. The 14 PDFs are
7.2MB and are not in git; the dossier is regenerable from them.

**`engine.REPO`, not `ROOT`** — there is no `ROOT` in engine.py, and the first
draft of this used it. Caught immediately because the module would not import;
noted because the two names are interchangeable everywhere else in the repo.

### The narrative layer — added same day, and it changed what the tab is for

PM, on seeing the module dossier: *"I wanted some sort of a backward looking
company analysis over the history of the company. Any relevant news and
earnings or raw material change can look to somehow explain the share price
movement."* So the **price became the spine** and the modules were demoted to
reference beneath it. `narrative` in the dossier; `companyNarrative()` renders
first.

Avalon listed 2023-04-18 at INR398 and closed INR2,264.50 on 2026-09-11 —
**+468.9% over 846 sessions**, high INR2,373.30 on 2026-08-31. The history is
cut into **eight chapters bounded by turning points in the price**, never by
the calendar, each carrying what happened, what the market did, and an
explicit **attribution grade**.

**THE FINDING THAT ORGANISES EVERYTHING: the stock tracks the change in
expectation, not the level of delivery.**

| | revenue growth | share return |
|---|---|---|
| FY24 | **−8.2%** | **+24.1%** |
| FY25 | +26.6% | +49.6% |
| FY26 | **+46.0%** | **+20.5%** |
| FY27 YTD | one quarter | **+141.7%** |

The business shrank and the stock rose a quarter; three years later the best
operating year in its history produced the worst full-year return of the
three. Three of fourteen earnings days moved it ±20% — a guidance CUT
(−20.3%, the worst on record), a delivered inflection (+34.5%, the best) and a
beaten year (+20.5%) — **and none of the three was about the quarter being
reported.**

**RAW MATERIALS WERE TESTED AND THEY EXPLAIN NOTHING.** 21-day return
correlations: copper +0.00, HRC −0.06, aluminium −0.11, brent −0.16, USDINR
−0.26, cp_coke −0.26. The regime test settles it — FY24 inputs flat-to-down
with revenue −8.2%, FY26 inputs up 27-64% with revenue +46%, gross margin
36.3% → 34.3% across the whole span. Avalon is a converter with pass-through
pricing, demonstrated under the hardest test available: through the tariff
period it paid **over 50 distinct tariff rates and recovered more than 99%**
from customers. The two mild negatives are risk-off proxies for Indian small
caps, not cost channels. **This is why the EMS spec was right to withhold
economics for these names** — a margin bridge here would have carried a 0.50
composite weight on a linkage that measures zero.

**Two honesty rules are rendered on the page, and both cost something:**

- **Seven of eighteen 8%+ sessions have NO explanation in this archive** and
  are listed as unattributed. Calls happen four times a year; news flow,
  initiations and blocks do not. Inventing a reason for those seven would
  make the eleven real attributions worthless.
- **The deepest drawdown in the history carried ZERO company information.**
  −39.7% peak-to-trough between 2024-12-27 and 2025-01-28, inside the
  January-2025 Indian small-cap correction, with no call, no filing and no
  guidance change — and the Q3FY25 print six days after the trough was
  excellent. A dossier that reads only company documents would have read that
  trough as a signal. It is labelled `attribution: none — market factor`.

**The most instructive single event is Q2FY26 (2025-11-06): guidance was
RAISED to 28-30% and the stock fell 9.6% on the day, −22.1% over twenty
sessions.** It had run 34% into the print, and the reported margin was
optically compressed ~110bps because the tariff pass-through grossed up both
revenue and cost — a mechanism stated plainly on the call and invisible in the
headline. A raise already in the price is not a catalyst, and a margin you have
not read the accounting for is not a margin.

### `/company-analysis` — the skill, added 2026-09-14

PM: *"can we create a skill that creates a company analysis like this? Takes
in earnings calls or searches for them on screener, bifurcates everything, does
the analysis, creates price explanation."* So Avalon's run was generalised into
`.claude/skills/company-analysis/` plus two scripts, keeping the repo's split —
**the scripts do the arithmetic, the agent does the reading.**

| | |
|---|---|
| `packages/company/fetch_transcripts.py` | screener Concalls block → deduped, dated PDFs → page-marked text + a boilerplate-stripped copy |
| `packages/company/price_story.py` | reactions, drawdowns, 8%+ sessions, chapter candidates, and the commodity test |

Both carry `--selftest` with acceptance AND rejection cases per the GLOB
lesson. `price_story --selftest` caught a bug on its first run — and it was the
TEST that was wrong: the synthetic fixture started its recovery the session
after the crash, so `d1` correctly read −24.5% rather than −25.0%. The fixture
was fixed and a comment left at the site saying so, because the next reader
will otherwise "fix" the code.

**Four traps are encoded in the fetcher**, all met on the first real run:
screener rows duplicate (dedupe on URL, not date); the quarter is NOT in the
link and is derived from the call month (Aug→Q1 … May/Jun→Q4, fiscal year
rolling with it); some transcripts are broker-hosted (MOFSL, JM) — same call,
different provenance, recorded; and page 1 is often the covering letter to the
exchanges, flagged and skipped. A scanned PDF is REFUSED, never OCR'd.

**The fetcher reports whether the quarter sequence is contiguous**, because
*"all 14 calls that exist"* and *"a sample of 14"* are different claims and the
dossier has to make the right one.

**`price_story.commodity_test` exists to say NO.** It ran zero on every input
for Avalon and prints `no usable linkage — do NOT build a cost overlay` below
|0.35|. Its docstring carries the reason the threshold is not a significance
test: a converter with pass-through pricing reads ~0 *because the economics
work*, so the regime check (did margin survive a period when inputs moved
hard?) has to be run by hand before concluding either way.

**Two script outputs the skill forbids swallowing.** `unattributed` — sessions
that moved 8%+ with no call within two days; ten of Avalon's eighteen, and the
skill says to render them as unexplained because inventing a reason for each
would devalue the eight that are real. And `market_factor` on a drawdown — no
call inside the fall, so nothing the company said caused it; the flag fires
automatically on Avalon's deepest drawdown, which was the January-2025
small-cap correction.

Verified end-to-end: `fetch_transcripts.py AVALON --list` returns the same 14
calls with correct quarter labels, and `price_story.py avalon --calls …`
reproduces the published reactions, the three drawdown episodes and the
commodity verdict exactly.

## Auto — a READ tab, added 2026-09-19 with Ather Energy — REMOVED 2026-10-21

**PM, 2026-10-21: *"auto is no longer in coverage, remove auto tab and any link
to coverage".*** Everything from here through the SIAM/Inventory section below
describes a tab that no longer exists; it is kept for the findings, not as a
description of the system. What was removed, and where it went:

- `engine.SECTORS` `auto` entry, `engine.auto_share()`, `engine.auto_inventory()`,
  `engine._vahan_run()`/`VAHAN_DUE` and the Overview's `vahan` warning; the
  `/api/auto_share` and `/api/auto_inventory` routes (serve.py, the exporter,
  its parity set, build_frontend); app.html's Inventory sub-tab, the Vahan
  maker-share charts, the day-share flag and the channel-inventory bars.
- `ather` and `eicher` are out of `yahoo_prices.CANDIDATES`/`EQUITIES` (no
  fetch; stored closes stay in `prices`) and set `active = 0` in `entities`,
  which is what keeps them off the Results roster. **Reactivate, don't
  re-insert** — `INSERT OR IGNORE` will not flip `active` back.
- The two dossiers MOVED to `data/companies_archive/` (not deleted). The
  folder-list universe is `data/companies/*/dossier.json`, so moving a folder
  is what takes a company off every sector's Company sub-tab.
- The Claude Desktop task `vahan-afternoon` is PAUSED. `vahan.py`,
  `vahan_share.py`, `siam_wholesale.py` and `vahan_refresh.py` stay on disk,
  linked from nothing, and their tables keep their rows.
- NOT removed, deliberately: `nifty_auto` in `flow_series` (a Flows India
  evidence series, not Auto coverage) and `ATHERENERG-BL.NS` in
  `yahoo_prices.REJECTED` (a note that stops a re-add).

PM instruction: cover "Aether (the ev company)" and "create an auto tab also".
The company is **Ather Energy (ATHERENERG, NSE; 544397, BSE)** — "Aether" is
not an EV maker, and the spelling was corrected before anything was fetched.

**The tab scores NOTHING and must not start to.** `auto` is in
`engine.SECTORS` with `peer_groups: []` — the same shape IT had on
2026-08-31, and honest for the same reason: no spec has been written, no cost
stack tested, no peer group defined. `ather` reaches `entities` only through
`yahoo_prices.EQUITIES`, which inserts with peer_group NULL, so invariant 7
keeps it out of every pillar, every pair and every backtest. `run_scores.py`
was re-run after the change and still writes 106 rows across the same five
sectors. **Do not give `auto` a peer group to make the tab look finished.**

**The chart is BRENT, and that is a deliberate refusal.** For an ICE maker
crude is a cost; for an electric two-wheeler maker it sits on the REVENUE
side, and it is the driver management names first — the Q1FY27 call lists
petrol *availability* fears and rising pump prices among four structural
tailwinds. Charting a cost series there would assert the cost story the
evidence below refuses. The caption carries the caveat: brent is +102% over
Ather's listed life against the stock's +442%, but the 21-day correlation is
**−0.149**, the generic risk-off sign. Level evidence, no short-horizon
evidence, and the page says both.

`ATHERENERG-BL.NS` is recorded in `yahoo_prices.REJECTED`: Yahoo returns it
beside the ordinary line under the same `longName`, so the name pattern cannot
separate them and the symbol is pinned instead. It is a thin parallel
(block/trade-for-trade) book, not the tape.

### Ather's dossier — six calls, and that is the whole population

Listed 06-May-2025, so Q4FY25 was its first call as a listed company. Six
transcripts, contiguous, none scanned, ~53,400 words. **Five and a bit
quarters is a record, not a track record**, and the coverage note says so
before the ledger does.

**THE CENTRAL FINDING: one line explains the whole chart, and it is the
EBITDA margin.** Listed at −23%, first positive EBITDA quarter five prints
later, +442.5% on the share price. The ladder is almost monotone against the
close before each call — and it has exactly one exception, which is also the
only drawdown in the history:

| | EBITDA margin | cum. share return at the print |
|---|---|---|
| Q4FY25 | −23.0% | −0.7% |
| Q1FY26 | −16.0% | +14.9% |
| Q2FY26 | −10.0% | +107.0% |
| Q3FY26 | −3.0% | **+105.5%** ← the exception |
| Q4FY26 | −2.0% | +209.2% |
| Q1FY27 | **+0.8%** | +316.9% |

**The stock paid for a SIGN, not a SIZE.** +INR9cr of EBITDA on roughly
INR1,300cr of quarterly revenue produced the largest single-day reaction in
the history (+15.1%), in the worst commodity quarter on record. The best
operating year the company ever had produced +0.3% over twenty sessions,
because management spent that call warning about commodities instead.
**Every one of the six reactions is positive on all three horizons** — there
is no negative earnings reaction anywhere in this company's listed life,
which is the clearest single sign of how short the sample is.

### The commodity test returns zero, and it means the OPPOSITE of Avalon's zero

This is the finding worth carrying to the next name. Avalon's inputs were
**tested and measured zero**, because a pass-through converter has no cost
channel. **Ather's binding input is simply ABSENT from the store.**

In Q1FY27 management booked a **5.6pp hit to gross margin** from commodity
inflation — the largest input shock in its listed life — and in that exact
quarter every tradeable series this system carries **FELL**: aluminium
−12.8%, nickel −4.9%, Indian HRC −2.2%, brent −43.7%, lead −1.9%, USDINR
flat, only copper up (+8.9%). **A cost overlay on those series would have
read the worst commodity quarter on record as a TAILWIND.** The inputs that
actually moved are lithium ($8/kg → $24/kg), the NMC cathode complex, cells
(+30-50%) and DRAM — none has a series here and none is backfillable from a
free source. Management's own number is a company commodity index **+46% over
five quarters**.

**So a null correlation has two opposite readings and they must be told
apart:** either the business has no cost channel, or the channel is real and
the series does not exist. `price_story.commodity_test` cannot distinguish
them — only the regime check by hand can, which is exactly what its docstring
warns.

### The drawdown was NOT the market, and that had to be checked

Ather's deepest drawdown (−21.5%, 2025-10-21 → 2026-01-29) landed while the
**Nifty fell 1.7% and Nifty Auto 2.5%** — so it was entirely the stock's own
de-rating. That is the mirror image of Avalon's deepest drawdown, which was
the January-2025 small-cap correction. `price_story` already flagged
`market_factor: false`; the benchmark check confirmed it rather than assuming
it. **The transferable thing is the test, not the answer.** The benchmarks
live in `flow_series` (`nifty`, `nifty_auto`), not `prices`, so
`price_story --benchmark` cannot reach them — it was computed directly.

**Two of the five `unattributed` 8%+ sessions ARE explained by this archive**,
because the script's rule only knows about earnings calls: 01-Sep-2025 (+8.1%)
is the first session after Ather Community Day 2025 (Stack 7 + EL unveil, a
Saturday), though Nifty Auto rose 2.80% that day so the attribution is
partial; and 28-Aug-2026 (+8.1%) is the Friday before Community Day 2026,
where EL launched, with Nifty Auto at −0.11%. Three remain genuinely
unexplained — 09-Sep-2025, 16-Oct-2025 and 29-Jun-2026, the last being +8.5%
on a day Nifty Auto fell 2.08%.

### The ledger — 22 commitments, 2 miss / 3 beat / 8 met / 9 pending

Two rows carry more than their verdict:

- **The qualifier moved before the date did.** "The full 42,000 should be
  operationalized before end of this FY **for sure**" (Q4FY26) became "could
  spill over into the first few months of FY2028" **one call later**. The
  plant is tracking; the certainty went first.
- **The motorcycle horizon has receded faster than time has passed.** Fifteen
  months took Zenith from "we have begun platform level work" to "more than a
  year away for sure. Probably two years plus" and "Ather may not be the
  pioneer this time." That is disclosure rather than the silence Avalon's
  aerospace programme went quiet in, but it is the same shape. Every EL date,
  from the same management in the same archive, was met.

**The one hard number the company has ever given was 700 stores, and it landed
on it** — then it declined to repeat the exercise for FY27 and, in Q1FY27,
gave no store count at all for the first time since listing. A company that
refuses guidance tells you something when it stops refusing.

### Flags rendered, never resolved

- **Q4FY26 volume is 83,000 on p3 and 81,000 on p5 of the same call.** 83,000
  reconciles with the separately-stated +23% QoQ on Q3's 67,800; 81,000 does
  not.
- **The Q4FY26 price hike is "INR3,000" on the Q3FY26 call and "roughly about
  INR1,000 to INR1,500" on the Q4FY26 call.** Roughly 2x apart, never
  reconciled.
- **FY26's EBITDA margin is DERIVED, never printed** (~−7%, from two
  independent routes), and the four stated quarterly wholesale figures sum to
  ~262,900 against the ~257,300 that "+66%" on FY25's 155,000 implies — ~2%,
  all of it verbal rounding. Both must come off a filed statement.
- **Market shares were restated upward between calls** (Q1FY25 7.4%→7.6%,
  Q4FY25 13.3%→13.6%). Vahan back-dates registrations, which would explain it;
  no call ever says so.

**F&O membership is NOT established by this archive** and is listed as an open
hole. Ather has no `oi` row and is in no spec, so nothing here says whether it
can be a pair leg. Check the NSE list before treating it as one.
**CLOSED 2026-09-23: ATHERENERG IS in F&O**, first contract 2026-08-26,
confirmed from `fo_oi` — the loaded NSE bhavcopy, not the transcripts. The
sentence above stands as written because the point it makes is still right:
the ARCHIVE could not answer it, and the answer came from somewhere else. It
still has no `oi` row and no spec, so invariant 7 keeps it out of scoring
regardless; what changed is that it is now eligible to be a pair leg.

**The transcript long-form notes were NOT written** — the Document Archive
shows `no note yet` against all six PDFs, which is the honest state. The
dossier does not depend on them.

**`fetch_transcripts.py` reported `cover_letter: false` on all six and page 1
of every one IS the covering letter to NSE/BSE.** Harmless here (the reader
skips it) but the flag is not firing on this issuer's filing format, and a
future run on a scanned or differently-laid-out filing should not be trusted
to catch it either.

### Eicher Motors — the Auto tab's second dossier, 2026-09-20

PM: *"now do for eicher motors"*. `EICHERMOT` / BSE 505200, added to
`yahoo_prices.CANDIDATES` and loaded from 2007-01-01 (4,867 rows). **The 2020
1:10 split is smooth through the event** — the >15% jump scan finds eight
moves, all 2007-2010, all GFC-era market moves, so no allow-list entry is
needed. Scores nothing; `peer_group` NULL; `run_scores.py` still writes 106
rows.

**SEVENTEEN CALLS IS A SAMPLE, NOT THE POPULATION — the opposite of Ather and
Avalon, and it changes the tooling.** Screener's concall block starts at
Q1FY23 (Aug-2022) against nearly twenty years of loaded price. Run unbounded,
`price_story` reports **45 unexplained 8%+ sessions of which 44 predate the
first transcript** — which does not make the dossier honest, it makes the
unexplained list meaningless. Hence `--since`.

#### THE CENTRAL FINDING: most of it is the sector, and the alpha is one tax change

| chapter | Eicher | Nifty Auto | vs sector | sessions |
|---|---|---|---|---|
| 1 Aug–Oct 2022 | +24.7% | +3.3% | **+21.4pp** | 60 |
| 2 Oct 2022–Mar 2023 | −25.9% | −10.9% | −15.0pp | 103 |
| 3 Mar–Dec 2023 | +46.6% | +48.4% | −1.9pp | 167 |
| 4 Dec 2023–Jul 2025 | +28.8% | +34.0% | −5.1pp | 407 |
| 5 **Jul 2025–Feb 2026** | **+52.1%** | +21.1% | **+31.0pp** | 146 |
| 6 Feb–Sep 2026 | −8.2% | −5.5% | −2.8pp | 141 |

Over the window Eicher did **+143.4% against Nifty Auto's +109.4%** — ~34pp of
outperformance. **Chapters 3 and 4 are 574 of the 1,025 sessions (56%) and
Eicher LOST to its sector in both.** Every point of the relative gain and more
came in chapter 5, on the **22-Sep-2025 GST reform** that cut sub-350cc to 18%
— and roughly nine in ten Royal Enfields are 350cc. Q2FY26 revenue +45%,
Bullet +70%, Hunter +41%, enquiry-to-booking 20-21% → 29-30%.

**The uncomfortable read: the market paid Eicher almost nothing for four years
of strategy and everything for the exogenous rate cut that made the strategy
pay.** The refreshed Classic/Bullet/Hunter that caught the cut existed because
of the FY25 spending the market had already marked down — the Feb-2025 print
(record volumes, margin 24.2% vs 26.1%) is the **worst reaction in the
archive at −7.4%**.

**Nifty Auto lives in `flow_series`, not `prices`, so `price_story
--benchmark` cannot reach it.** Computed directly. Worth fixing if a third
sector-heavy name lands.

#### Two bugs found and fixed, both SILENT_BUGS shape

**1. `fetch_transcripts` silently de-spaced three filings.** PyMuPDF's default
`get_text()` reads inter-word spacing from the PDF's own encoding. Eicher's
Q1/Q2/Q3 FY25 (Google-Docs exports) wrap every word in U+202D…U+202C with **no
space between runs**, so the extractor returned
`Ourtotalsalesstoodatabout2,27,736motorcyclesinthisquarteras`. Nothing raised:
the file existed, `scanned` was correctly False, **every number survived
intact**, and the only symptom was a word count **55% low** (4,353 against a
real ~9,700) — which reads as "that was a short call", not "the extractor is
broken". `_page_text()` now falls back to `get_text("words")`, which derives
boundaries from GLYPH POSITIONS, **only where the default is materially worse**
(words-mode reorders multi-column pages, so it must not become the default),
and reports `respaced:Np` per file. The fourteen healthy filings came back
byte-identical in word count.

**2. `price_story` anchored a non-trading call date BACKWARD.** Eicher's Q4FY24
was **Saturday 11-May-2024**. The walk-back draft anchored on Thursday's close
and reported the reaction as **+2.0% — every point of which happened on the
Friday, BEFORE the call.** Monday, the first session that could have reacted,
was −0.01%. In range, correctly signed for a good quarter, entirely
pre-announcement noise. Now resolves forward, so base = Friday's close, same
treatment a Thursday-evening result already gets. Fixed in **both** sites —
`reactions()` and `benchmark_test()` — because the plain reaction and its
sector/idio split must describe the same window.

Both carry acceptance AND rejection tests. **The respacing fixture's rejection
case is the load-bearing one**: firing on a healthy page would corrupt fourteen
files to repair three. And the Saturday fixture was wrong on its first run and
the CODE was right — it put the reaction on the Tuesday and asserted d1 == 0,
forgetting d1 spans the resolved call day plus one. Comment left at the site,
per the drawdown-fixture precedent.

#### The commodity test returns zero for a THIRD different reason

Three companies, three near-identical correlation tables, three different
mechanisms — which is why the regime check is not optional:

| | what zero meant |
|---|---|
| Avalon | inputs tested, **measured zero** — pass-through converter, no cost channel |
| Ather | the binding input (lithium, NMC, DRAM) **has no series in the store** |
| **Eicher** | the inputs **are** in the store, the cost line **is** large — and management re-prices it quarterly |

Steel, aluminium and copper are genuinely Eicher's stack and all three are in
`prices`. Over the window HRC +21.1%, aluminium +36.8%, copper +48.6% while
the EBITDA margin went 23.4% → 24.0%. **Q1FY27 is the proof**: a 4-4.5% input
shock — the largest in the archive — moved the margin 10bps, because a 1.75%
price rise and 0.4% of value engineering absorbed it. Royal Enfield took **no
price increase at all across FY25** and then four tranches in fifteen months.
A cost line re-priced every quarter cannot show up at 21 days. **Track the
basis-point bridge management gives; do not rebuild it from LME.**

#### The ledger — 19 commitments, 4 miss / 3 beat / 6 met / 6 pending

- **International was the miss that matters.** *"it will mimic what we saw in
  India a few years back"* (Q1FY23). Four years later: 100k → 120,634 units,
  FY24 **went backwards** to 77,209, and midsize share outside India is still
  the same 8-9% band quoted in 2022. The CKD network built underneath it is
  real; the growth curve did not travel.
- **The concession that never had to be made.** Siddhartha Lal wrote midsize
  share down to *"80%-85%"* in Aug-2023 against Harley, Triumph, Bajaj and
  Hero entering. Exit share Q3FY26: **88.9%**. It dipped to 84% for exactly
  one quarter, on the GST slab change, not on competition.
- **The replacement cycle is the receding-horizon row.** *"it will kick in"*
  (Q3FY24) → *"we are waiting for that moment"* (Q3FY25) → *"it is yet to kick
  in"* (Q4FY26), while the installed base went 6m → 8m+. Q1FY27 finally
  quantified it: **RE-to-RE upgraders are 5-6% of buyers**; ~70% are conquest
  from other brands. Thirteen quarters, horizon unmoved. Ask whether it is
  late or wrong.
- **VECV is the row nobody asks about and it compounded hardest** — EBITDA
  margin 7.5% → 9.5% across four years, two with a flat-to-down industry, and
  past 100,000 units in FY26. It is **equity-accounted**, so it reaches EML's
  P&L only as ₹135-183cr a quarter of share-of-profit and never as revenue.
  Structure decides attention; attention is not value.

**The capacity date will not sit still.** ₹958cr Cheyyar brownfield to 2m
units has been stated as FY27-28, then "beginning of fiscal 29" (accepted
without correction in the same call), then Q2 FY28, then FY27-28 again — three
different answers in three consecutive calls. Plus ₹1,225cr greenfield at Tada
(261 acres) for 2.45m by FY29-30, and a **50-50 vehicle-financing JV with
Volvo** (₹750cr) — the first non-vehicle business in the archive.

#### Flags rendered, never resolved

- **Q4FY24 EBITDA is CORRECTED, not as stated.** The call says *"₹829 crores,
  up 21%"* — which is DOWN on Q4FY23's ₹934cr, contradicts the 26.5% margin
  stated in the same breath, and breaks the stated FY24 total. The three
  earlier quarters sum to ₹3,198cr of ₹4,327cr, leaving **₹1,129cr = 26.5% of
  ₹4,256cr exactly**. A transcription error — and identifiable as one *only*
  because **every one of the four complete years in this archive cross-foots
  to the rupee**, which neither previous company's did.
- **Stark Future is €50m on the Q3FY23 call and €15m on the Q4FY23 call.** A
  3.3x discrepancy, never reconciled on any later call.
- **VECV restates its own comparatives on almost every call** — Q1FY23 EBITDA
  ₹207cr → ₹218cr, Q2FY25 7.1% → 7.3%, Q3FY25 ₹509cr/8.8% → ₹517cr/9.2%. Each
  small, the pattern systematic, no call explains it.
- **Four different April-2026 growth rates in one call** (51%, 57%, 31%, 37%)
  with no basis stated for any of them.
- **The midsize share column changes basis mid-archive** — ">125cc" through
  FY24, "midsize 250-750cc" from FY25 — which is why it jumps ~30% → ~88%. The
  two are not comparable and the dossier says so on the table.
- **VECV Q3FY24 parts sales printed as "₹5,060 crores"**, which would exceed
  that quarter's entire VECV revenue. Reads as ₹506cr on the trend.

**One session in 1,025 moved 8%+** (2025-01-02, +8.7%) — and Nifty Auto rose
5.18% that day, so most of it is the sector. A large cap grinds: worst
earnings reaction −7.4%, best +8.0%, both inside the threshold. Compare Avalon
(18 in 846) and Ather (8 in 347).

**The transcript long-form notes were NOT written** — all seventeen show `no
note yet`. `EICHERMOT-` has no BL-series twin to reject, unlike ATHERENERG.

### Vahan maker share — the Auto tab's chart, 2026-09-23

PM: *"in the auto tab, I need a graph for market share change on a daily
basis. Different for PV, 2 wheelers and CV. Only include fno names in the graph
lines, keep rest as others."* Three stacked charts on Auto's Prices & Watch
panel, `/api/auto_share` -> `engine.auto_share` (transport shim) ->
`packages/adapters/vahan_share.py`, which owns the fetch, the roster, the
arithmetic and the selftest. Scores NOTHING; `vahan_share` is a VOLUME table
and nothing on this path reaches `prices` or `pillar_scores`.

**DAILY DOES NOT EXIST ON THE OPEN API, AND THAT IS THE SHAPE OF THE WHOLE
FEED.** Vahan's daily granularity lives only behind
`/analytics/vahanpublicreport`, which is CAPTCHA-gated. The public dashboard
API bottoms out at MONTHLY (`calendarType=3`); **4..8 silently fall back to
YEARLY**, and `transactionLineChart`, `vahanYearWiseRegistrationComparisonChart`
and `vehicleRegistration` all return twelve monthly values per year. All
probed. So "daily" here is the **month-to-date level re-read every morning**:
day t = MTD(t) - MTD(t-1). Two consequences, both printed on the page:

- **FORWARD-ONLY.** First capture **2026-09-23**. A past date's MTD level was
  never published, so there is no daily history and none can be manufactured —
  the IndiaMART bargain again. The MONTHLY series is long (13 months stored,
  the source reaches the 1990s) and is captured alongside, which is the only
  reason the chart was not empty on the day it was asked for. The toggle
  defaults to Monthly and the Daily view REFUSES to draw one point — a single
  dot renders as a flat line, which reads as "share did not move", the one
  thing one capture cannot tell you.
- **IT IS A REVISION SERIES, NOT A PRINT.** Vahan BACKDATES: a registration
  files against its own date, so a month's MTD keeps growing for days. Ather's
  own dossier records the symptom from the other side — market shares restated
  upward between calls (Q1FY25 7.4%->7.6%) with no call explaining it. So a
  naive MTD(t)-MTD(t-1) can go NEGATIVE when a backdated batch lands in the
  prior month. **The MTD SHARE is what is stored and led with**; it revises
  gently and converges on the month's final answer.

**THE F&O ROSTER IS READ FROM WHAT ACTUALLY TRADED, NEVER HARDCODED.**
`_fno_live()` reads distinct symbols from `fo_oi` within 30 days. A hardcoded
list rots INVISIBLY: a name that leaves F&O keeps drawing its own line and
stops being in Others, the shares still sum to 100%, and nothing raises. Two
findings fell straight out of it, both in the selftest so a change upstream
fails loudly:

- **ATHERENERG IS in F&O** (first contract 2026-08-26) — closing the open hole
  in Ather's dossier, from the bhavcopy rather than the transcripts.
- **TATA MOTORS' CV ENTITY IS NOT.** `TATAMOTORS` last traded **2025-10-23**
  and `TMPV` first traded **2025-10-24** — the demerger, visible as a clean
  handover in `fo_oi`. Only the PV arm carries futures. **So on the CV chart
  India's LARGEST CV maker sits inside Others**, which is the PM's rule applied
  faithfully and NOT an omission. Others is consequently the biggest line there
  (44.8%), and the per-segment note says why, under the chart it applies to —
  a CV chart whose residual leads reads as a bug otherwise.

**CV WAS SPLIT INTO M&HCV AND LCV ON 2026-09-24** (PM: *"Mahindra is in LCV,
only Ashok, TMCV, VECV and eicher are MHCV. Forcemotor is also different"*),
and **the split is `vehicleSubCategories`, not a list of makers.** Assigning
tiers by hand would have put Ashok Leyland's 6,595 Dost units into M&HCV and
Tata's whole book into one tier; the tape already carries HEAVY/MEDIUM/LIGHT,
so makers fall where they belong instead of where a spec asserts. Confirmed
before building — Aug-26 MHCV/LCV: Mahindra 746/23,887, Force 171/3,019, Ashok
Leyland 10,495/6,595, Tata 14,021/17,920, VECV 5,948/1,409. Ashok Leyland and
Tata STRADDLE both tiers, which a maker list could not have expressed.

  - **`EICHER MOTORS LTD` REGISTERS ZERO VEHICLES.** Every Eicher truck files
    as `VE COMMERCIAL VEHICLES LTD`, so "VECV and Eicher" is ONE line. Drawing
    both would put a permanent flat zero beside a real series, which reads as a
    collapsed business rather than a naming fact. Three MHCV lines, not four.
  - **`LIGHT PASSENGER VEHICLE` IS TAXI-REGISTERED CARS**, not LCV product —
    Maruti alone is 23,592 of Aug-26's 43,182. LCV includes it on the PM's
    choice because it is the only place Force Motors' Traveller appears (95
    goods against 2,924 passenger); the cost is Maruti at ~27% of the LCV
    chart, inside Others. The tooltip says so.
  - **M&HCV DRAWS NO OTHERS LINE** (PM). Its three lines are ~89% and
    deliberately do NOT sum to 100 — suppressing the residual must not rebase
    the rest onto a smaller universe, which would inflate every share.
  - **TMCV IS IN `FNO_EXEMPT`.** Listed (TMCV.NS, "Tata Motors Limited") but
    absent from the live NSE roster — a demerged entity still in its
    qualification period. The roster guard correctly dropped it on the first
    run, leaving Others at 54% of M&HCV and 70% of LCV, the exact complaint
    that started the rework. Drawn on instruction, the Hindustan Copper
    precedent: cash-only, never a pair leg. `--selftest` checks the exemption
    has not ROTTED — the day TMCV enters F&O it stops being an exception.
  - The CV tiers have **no harvested month shape**: the exports are a
    maker x category-GROUP pivot and cannot carve sub-categories. `load_shape`
    SKIPS them and reports it; their skew is basis `none`, so the forecast is
    plain working-day extrapolation and the tooltip says so. One export with
    X-Axis = **Sub-Category** would fit them.

**THE OTHER SEGMENTS ARE `vehicleCategoryGroup`, AND THE BUCKETS WERE CHECKED
RATHER THAN ASSUMED:** `2W = Two Wheeler`, `PV = Four Wheeler`.
Four Wheeler is PASSENGER — Maruti 168,502 there in Aug-26 against Ashok
Leyland's **1** (0.0059% of its own 16,861 CV registrations), while the CV
entity Tata Motors Ltd sits at 36 in Four Wheeler against 3,547+618 in
Goods+Bus on the MH cross-section. The selftest asserts that as a RATIO, not a
zero: an `== 0` failed on that single stray vehicle, and "no CV maker ever
appears in Four Wheeler" is both untrue and not the claim worth testing.
The eleven groups OVERLAP ~0.6% so they are not a partition — which does not
touch a share, because every share is computed INSIDE one segment against that
segment's own separately-fetched total. Tractors and 3W are deliberately out;
the PM named three segments.

**THE EMPTY-BODY RULE, THIRD AND FINAL FORM.** TRAP 2 is a ROW-COUNT
short-circuit, and every call here carries a filter that keeps the result set
under it. So **under a filter an empty body means NO REGISTRATIONS**, not a
refusal. Treating it as one broke the CV split on its first run:
`ASHOK LEYLAND LTD.` — the trailing-period duplicate holding 36 vehicles in its
whole life — has no MEDIUM GOODS VEHICLE row and the entire capture aborted.
Narrow the query enough and every maker eventually has an honest zero. `strict`
is reserved for the SEGMENT TOTAL, where an empty body cannot be real.

**ALL-INDIA IS SAFE ONLY WITH A SEGMENT FILTER — and that is measured.**
Unfiltered, `stateCode=""` short-circuits to an empty body for the largest
makers (see `vahan.py` TRAP 2) and needs a 36-state sum. **That short-circuit
is INTERMITTENT** — deterministic on 2026-09-19, gone by 2026-09-23 — which is
exactly why the state-sum stays: it is the only path correct under both
regimes, and a test asserting the server stays broken was removed the day it
failed. WITH a segment filter
the result set is small enough that it does not fire, and it is **36x cheaper**
— the whole capture is ~18 requests, ~15s. Hero/2W and ALL/Four-Wheeler both
reconcile to the state-sum with **zero difference** across five months, and
`--selftest` re-runs that reconciliation every time, because the day the
server's threshold moves is the day this silently starts under-counting.

**AND THE SEGMENT TOTAL NOW FALLS BACK TO THE STATE-SUM (2026-09-27).** On
26-Sep and 27-Sep the all-India Two Wheeler total returned HTTP 500 (later
404) for the whole 08:00 run while every maker- and state-scoped query
answered, and `capture()` aborted storing NOTHING; SIAM's retail half failed
on the Four Wheeler total the same way. Minutes later the same query worked,
and a single Meghalaya state query 404'd on its own — sporadic server errors,
not a size threshold and not demonstrably the weekend (this was the feed's
first weekend, so there is no comparison yet). `_fetch(fallback=list)` now
re-asks a failed all-India call (or an empty strict total, TRAP 2) as the
36-state sum, retries each state 5x, and names it in the capture output
(`STATE-SUM FALLBACK`). **A state that still fails refuses the whole query** —
a 35-state sum is a plausible undercount. Only `capture()` enables it; the
selftest's reconciliation stays direct-only, or it would compare state-sum to
state-sum and always pass. SIAM's `capture_retail` does the same, SUMMING the
36 rows per period (the direct call returns one) and only inside the 13-month
window where direct == state-sum was measured (Four Wheeler Jul/Aug/Sep-2026:
0 / 0 / 0). Seven stubbed selftest cases cover acceptance and rejection.

**Others is DERIVED as `total - sum(named)`**, never a separate query, so the
lines cannot fail to sum to 100% and every unlisted maker is inside it. A
NEGATIVE Others raises rather than clamping: it would mean a maker string is
double-counted, and a silently clamped 0 reads as "no unlisted makers", a claim
about the market rather than a bug report. Tested both ways.

**Runs from `packages/vahan_refresh.py` at 13:00 since 2026-09-29, NOT from
`refresh.py`** (see the `vahan-afternoon` task above) — which also keeps it
AFTER the 08:00 F&O bhavcopy step, as it must be: the roster is read from
`fo_oi`, so running first would classify against yesterday's F&O universe, and
silently on exactly the day a name enters or leaves. When it lived in
`refresh.py` it was **not in `SKIP_IF_DONE`, but the reason first written here
was wrong**: it claimed a 15:00 re-run
captures "a fuller count of the same day". Measured 2026-09-25, **Vahan's
month-to-date does not update intraday** — 2W read 1,444,108 at the 08:10
refresh and exactly 1,444,108 hours later, M&HCV 32,797 both times. It refreshes
once, overnight, so a same-day re-run gains nothing; it is harmless (same
capture_date, identical values) and lets a failed 08:00 run retry. It also
means the newest point is genuinely T-1 whenever it is read.
`export_static.py` enumerates the route and its parity selftest knows it (20
checks pass), or the vault copy would render the panel empty.

**First cross-section, 2026-09-23 MTD** — 2W total 1,303,493: Others 38.4%,
Hero 24.8%, TVS 20.6%, Bajaj 9.1%, Royal Enfield 5.5%, Ather 1.6%. PV 284,978:
Maruti 38.8%, Others 27.3%, Hyundai 12.5%, Mahindra 12.1%, TMPV 9.3%. CV
68,705: Others 44.8%, Mahindra 26.6%, Ashok Leyland 18.2%, VECV 8.3%, Force
2.1%.

**Registrations are RETAIL, not dispatches** — companies report wholesales to
dealers and the two differ by channel inventory. That divergence is the reason
to track Vahan at all, and it is also why these numbers will never tie to a
reported volume. The page says so.

**Known and NOT fixed:** the Mahindra PV line is `MAHINDRA & MAHINDRA LIMITED`
filtered to Four Wheeler, which is clean — but the same maker string
unfiltered mixes SUVs with the Bolero pickup (39% of its MH Aug-26
registrations are Goods Vehicle). The segment filter does the splitting here,
so the charts are right; anyone querying that maker string WITHOUT a segment
filter gets a blend. `vahan.py`'s illustrative `GROUPS` map is exactly that
trap and is labelled "NOT a spec".

#### The month-end forecast — on the tab since 2026-09-24

PM: *"Given the sales from the start of the month, can we extrapolate it from
the 1st till whatever is today and extend that to month end? ... I just know
sales increase in the second half of the month usually."* Both halves true;
neither true the way the naive method assumes.
`forecast = MTD / (working-day fraction x segment skew)`, a panel above the
share charts, printing BOTH factors rather than only the answer.

**CALENDAR DAYS FLIP THE SIGN.** Hero, Sep-2026: days 20-23 ran
13,466/CALENDAR day against 14,188 over days 1-19 — a slowdown. Per WORKING
day the same window is **17,955 against 15,857, a 13% ACCELERATION**. The whole
apparent slowdown was one Sunday. Public holidays are deliberately NOT
modelled (basket_index's holiday-calendar ruling); whatever they do is absorbed
into the measured skew.

**THE MONTH IS BACK-LOADED, BY SEGMENT, AND MILDLY** — harvested from the
CAPTCHA-gated report builder, four exports now VERSIONED in
`data/staging/vahan/` because they are the only record of numbers no automated
step can re-fetch. `observed / working-day`, 1.00 = no skew:

| cut | 2W | PV | CV |
|---|---|---|---|
| Jul-26 d15 | 0.995 | 0.927 | 1.006 |
| Aug-26 d15 | 0.911 | 0.846 | 0.940 |
| Aug-26 d24 | **0.983** | **0.912** | **0.983** |

**PV is the most back-loaded in EVERY month** — month-end dealer push shows up
in cars far more than two-wheelers — so the skew is per segment, never one
market number. And **it is a CURVE**: it relaxes toward 1.0 as the cut nears
month end, because the late surge has by then been counted. `cut_day` is a KEY
in `vahan_month_shape`, never averaged over; a cut with no harvested month
returns skew 1.0 with `basis: none` and the panel labels that row amber, since
it is plain working-day extrapolation with no back-loading at all.

**THE FESTIVE MONTHS BROKE THE METHOD RECOMMENDED FIRST.** Sep-2025 at d24 is
0.722/0.659/0.873, far outside the normal band; Navratri began 22 Sep 2025 and
October-2025 2W then printed **+140.7% m/m**. Year-on-year anchoring cancels
intra-month shape ONLY WHEN THE SHAPE REPEATS, and the festive effect keys on
the LUNAR calendar — so it forecast Sep-2026 at +75%/+77%/+41% against a market
running +20-30% in Jul/Aug. Not used. The working-day method lands +28.6% /
+27.9% / +25.4%, inside the band, which is the plausibility check the other
failed.

**FESTIVITY IS A PROPERTY OF THE MONTH, NOT OF ONE SEGMENT.** The first
`skew()` tested each segment alone and KEPT Sep-2025 for CV (0.873, inside the
band) while dropping it for 2W and PV — so CV's factor blended a festive month
with a normal one, **0.928 instead of 0.983**, and nothing about it looked
wrong. Commercial buyers genuinely care less about an auspicious date than
retail ones, which is why the per-segment test passed and exactly why it must
not be the test. A period is now judged across ALL segments and excluded from
every one together; the panel names the excluded month ONCE with each
segment's own ratio, because that spread is the evidence.

**`_full_month()` reads `vahan_share` before the network.** Fitting over HTTP
cost 20-30 round trips per page load; the daily capture already stores every
segment's monthly TOTAL. It REFUSES the current month — its stored total is a
month-to-DATE, and a partial over a partial gives a fraction near 1.0, a
"no skew" reading that is pure arithmetic on the one month that matters.

**EACH CHART HAS A LIVE TABLE BESIDE IT** (PM, 2026-09-24, with a mock):
OEM · LIVE VOL (month) · LIVE SHARE · **YOY (PP)**. The chart gives up its
right-hand 40% for it. **YoY is in SHARE POINTS, not % of volume** — that is
the whole point of the column, because a maker can grow volume 20% and still be
losing its market. Green is share GAINED; a move under 0.005pp gets NO arrow,
since a green triangle on a flat share is a claim the number does not make.

The comparator is the prior-year same month, looked up **BY NAME** in
`monthly.periods` and not by index — the 13-entry window means `periods[0]` is
September-to-September today, and an index would silently compare the wrong two
months the day `MONTHS_KEPT` changes. **A basis mismatch is accepted and
stated**: this month is month-to-DATE against a completed month last year.
Share barely drifts inside a month (±0.3pp on 2W, worst case +0.93pp on Tata
PV), but on a column denominated in tenths of a point that is not nothing, so
the header carries the note. Comparing against last year's same-DAY MTD is only
possible for the two segments whose shape was harvested, and a column meaning
different things on different charts is worse than one meaning a single
slightly imperfect thing everywhere.

**THE FIRST DRAW MEASURES ZERO AND IS RECONCILED ONCE.** `#autoshare-box`
reported `clientWidth` 0 while its children had real rects — the whole document
did, `window.innerWidth` included — so `W` fell back to 892 and rendered a
535px chart beside an 826px table on a 1377px panel. Same hidden-section
problem `loadPair()` already solves. `drawAutoShare` re-measures after paint and
redraws ONCE, guarded by a `_retry` flag so a still-wrong measurement cannot
loop. The chart pane is also PINNED to `W`: `flex:0 0 auto` sized it to its
widest child, which is the LEGEND and not the plot, pushing the table past the
wrap point and under the graph.

**IT RENDERS AS A DOTTED CONTINUATION OF EACH SHARE LINE, NOT A TABLE** (PM,
2026-09-24: *"just add a dotted line to show forecast, no need for a whole
table"*) — solid through the last completed month (or last capture), dotted
across the interval that has not happened yet. On the monthly view the dash
REPLACES the current month's point, which was a partial month standing beside
full ones.

**THE SKEW HAD TO BECOME PER MAKER FOR THAT LINE TO SAY ANYTHING.** A
segment-wide factor CANCELS out of a share — (mtd/f)/(total/f) = mtd/total — so
the projected share would have equalled today's exactly and the dotted line
would have been flat BY CONSTRUCTION, reading as "share will not move" rather
than "this chart cannot tell you". The makers genuinely differ: at Aug-26 d24,
PV runs **Tata Motors PV 0.830 against Maruti 0.912 and Others 0.934**, and
that spread IS the forecast — Tata's share drifts **+0.93pp** into month end,
Mahindra CV **+0.74pp**, while 2W barely moves (±0.27pp), which is itself the
finding that 2W share is stable late in the month. `vahan_month_shape` is
therefore keyed on `label` too, Others is the residual on both sides, and the
segment forecast is the SUM OF THE PARTS so the projected shares add to 100%.
A maker with no fit of its own falls back to the SEGMENT skew, never to 1.0 —
which would assert that one maker alone is not back-loaded while every peer is.

`--forecast` and `--load-shape GLOB` on the CLI; 15 selftest checks, acceptance
beside rejection (a range not starting on the 1st is refused, a cross-foot
failure refuses the file, the skew must relax toward 1.0 at a later cut,
per-maker skews must DIFFER, and forecast shares must sum to 100).
**KNOWN: n=1 at d24** — one normal month per segment. The daily captures
supply the curve empirically from October without another CAPTCHA.

#### Day share vs MTD — the festive-boost flag (2026-10-12)

PM: *"a sub-graph that flags higher market share on a daily basis compared to
the mtd ... maruti for example has today's market share as 48% while monthly is
still around 40%. This flags a sudden boost on sales combined with festive
season. A display and a flagging system around that only."* Under each segment
chart: a lift sub-chart (day share minus MTD share, pp, F&O names only) with ▲
on flagged days, and a green "Share boost" callout when the LATEST capture
flags. `vahan_share.daily_flow()` owns every rule (8 fixture checks in
`--selftest`); `engine.auto_share` attaches it as `flow`; no new route.

- **The day's share is a share of the FLOW**: Σ over periods of MTD(b)−MTD(a)
  between consecutive captures. Summing over periods is what makes the seam
  work — the 1-Oct capture is mostly 30-Sep's registrations (~T-1), which a
  current-month-only delta reads as 91 Marutis.
- **Baseline = MTD at the PREVIOUS capture** (today is inside today's MTD); if
  that MTD is under 2× the day's flow (first days of a month) it is last
  month's share, and the row says so.
- **The flag also needs the day to beat LAST MONTH by 1.5pp.** Tata PV opened
  October at 6.2-6.7% MTD against September's 9.5%, so every ordinary day read
  +2pp ×1.25 — recovery, not a boost. Rule: day ≥ baseline +1.5pp AND ×1.15
  AND ≥ last month +1.5pp. Others is never flagged.
- **Thin captures** (segment flow < 0.5× the window median — Sunday
  registrations, MHCV's 5-Oct was 50 vehicles) are kept in the payload, never
  flagged, not drawn.
- **Thresholds are a first cut on 16 capture pairs** — re-measure at ~60.
  First live flag: PV 11-Oct, Maruti 43.1% of the day vs 36.9% MTD, Sep 39.4%.
- This is NOT the MTD toggle removed 2026-09-24 (a cumulative average, flat by
  construction); it is the day's flow, the noisy part, which is why the flag
  rule exists.

### SIAM, and the Inventory sub-tab — 2026-09-25

The original auto plan had **SIAM supplying vehicle ASP. It does not, free or
paid.** Every statistics page and the full subscription catalogue were read:
the only "price" product is a raw-material **commodity** report. SIAM is a
VOLUME source. For ASP use company results (revenue / reported wholesale).

**What SIAM gives free is three numbers a month** — PV, 2W, 3W domestic sales
(plus a production total), in a press release ~15 days after month end. No
company split (paid, INR 53,350/yr), no model split (paid, 47,300), no
cars-vs-UVs, no monthly CV at all. Company-wise **growth rates** arrive free in
Kotak's monthly auto note (~2nd of the month); absolute units are in its linked
PDF. BSE's announcements API returns **403** to automated requests (bot
protection — not routed around), and the morning brief has **no Auto bucket**,
so neither currently captures OEM monthly dispatches.

**Why SIAM is still worth having: it is WHOLESALE and Vahan is RETAIL.**
`packages/adapters/siam_wholesale.py` stores both (`siam_wholesale`,
`vahan_retail_monthly`) and `channel()` joins them; dispatch minus registration
is what went into dealer stock. The **Inventory** sub-tab (Auto only, between
Prices & Watch and Company historical analysis) draws it as monthly BARS —
green built, red drawn — beside a 12-month table. The festive cycle reads
straight off it: 2W +814,785 into stock in Sep-2025, then -1,029,867 and
-702,423 as Oct/Nov retail drew it down.

**MONTHLY, PV AND 2W — THE FLOOR THE DATA SETS.** Wholesale is monthly and
~15 days late, so the newest bar is always last month; a daily flow would need
a daily wholesale, which exists nowhere free. CV is absent (no monthly SIAM
CV); **3W is out by design** — Vahan's three-wheeler count is dominated by
e-rickshaw makers who are not SIAM members, so retail would exceed wholesale
permanently.

**FLOW, NEVER A LEVEL — there is deliberately no cumulative.** Retail counts
makers SIAM does not: **Ola Electric is not a SIAM member** (nor Kinetic
Green, Okinawa, Revolt, Hero Electric), and BMW/Mercedes/JLR/Volvo are members
whose data is "not available". So every month reads slightly LOW — Ola alone
~8-16k/month. That is 1-2% of a festive swing, so one bar is sound; summed over
thirty it drifts ~150k a year into destocking that never happened. Correcting
it needs those makers' Vahan series, and on 2026-09-25 exactly those queries
(Ola, BMW) plus the whole 3W category returned **HTTP 500 at every scope** — a
partial server-side outage — so the correction is deferred, not half-applied.

**Four parse/discovery traps, all silent, all met on the first run:**

  - **A QUARTER READ AS A MONTH.** Sep-2025 prints `84,077units` with no
    space; a regex wanting `([\d,]+) units` skipped it and took the NEXT
    figure — the Jul-Sep QUARTERLY total, 229,239, 3x high and plausible. The
    monthly block is now cut at the quarterly heading so a quarter is out of
    reach, and `_plausible()` refuses a month over 2.2x its neighbours' median.
  - **The source's own typo**, `were units 19,02,209 units` (May/Jul-26).
  - **An unused pid is HTTP 200, never 404** — SIAM serves bare site chrome
    for pid 623, 700 or 9999, so "scan until 404" never terminates.
  - **AND THE FIRST EMPTINESS TEST DROPPED TWO MONTHS IN THREE.** A fixed
    "<6,000 characters is empty" threshold was calibrated against a convention
    write-up (12,693) — but an ordinary monthly release is 4,898-5,319, so only
    quarter-end releases (~9,585, with an extra section) survived. The backfill
    stored ten months, Dec/Mar/Jun/Sep, reported success, and looked like a
    feed that simply publishes quarterly. Emptiness is now read against the
    chrome MEASURED each run (pid 999999, 3,557 characters). A threshold
    calibrated on the wrong sample; regression-tested at 4,898.

**SIAM reused a number:** Dec-2025's "PV without Tata" is 270,704, identical to
Dec-2024's and implying Tata sold 128,512 PVs that month. The ex-Tata column is
therefore not stored. Tata IS in the headline PV in all 31 months — there is no
basis break (a hypothesis tested and rejected before it reached the page).

`vahan_share --selftest` now reports its two LIVE checks as **SKIP** when
Vahan is down rather than crashing: on 2026-09-25 it crashed on an Ashok
Leyland 500, a partial source outage presenting as a broken adapter.

The "Auto is not scored…" line is removed from the Auto tab (PM); **IT still
carries the identical line.** `SIAM wholesale` runs after `vahan share`, both in
the afternoon `vahan_refresh.py` since 2026-09-29; route `/api/auto_inventory` is in the exporter and the verifier.

## Power — a tracked, unscored sector tab, added 2026-11-09

PM: *"Add a power tab to the active coverage and the front-end. We will start
with modelling and tracking soon."* So Power is the IT shape of 2026-08-31 —
a top-level sector tab ("prices only" chip), a roster, no pillars — with one
difference that matters for everything downstream: **the roster is a spec,
`specs/entities/power.yaml`, eight names, every one `peer_group: null`**, the
convention cement's non-F&O names and EMS's Syrma/Avalon already use for "in
coverage, scored by nothing". Invariant 7 keeps all eight out of every pillar,
pair chart and backtest; the spec is what puts them INTO coverage, because
the Results roster, `grading.load_config` (and so the Futures-vs-cash
sub-tab, `results_today`'s core list, `sector_rel` baskets and
`move_check`) and `mail_watch` all derive from `specs/entities/*.yaml`.
`grading.SPEC_SECTOR` carries `power.yaml`.

**The roster is the eight power UTILITIES on the extended coverage list**
(Teams "Extended Paper Coverage 1.xlsx", GICS Utilities): NTPC, Power Grid,
Tata Power, JSW Energy, NHPC, Adani Power, Adani Green, Adani Energy
Solutions. All eight trade F&O (checked against `fo_oi`, 2026-11-06 rows).
The four renewable-EQUIPMENT names on the same list (Waaree, Premier,
Suzlon, Inox Wind) are a capex-cycle business, not generation, and sit in
the desk's own split under "renewable equipment": **deliberately not in
the roster**, add only on the PM's word. Entity ids: `ntpc`, `power_grid`,
`tata_power`, `jsw_energy`, `nhpc`, `adani_power`, `adani_green`,
`adani_energy_solutions`.

- **Closes:** `yahoo_prices.CANDIDATES`/`EQUITIES`, resolved with
  `yahoo_search.py` first. The trap met: a bare "NTPC" search returns NTPC
  GREEN ENERGY (NTPCGREEN.NS) beside NTPC LTD, so the pattern requires
  "ntpc ltd". JSW Energy's Bloomberg token is `JSW IN` (JSW Steel is JSTL).
  Backfilled from 2007-01-01 through the ISO-date path (daily bars).
  `fo_bhavcopy.coverage_symbols()` picks the symbols up from CANDIDATES, so
  delivery rows follow.
- **The tab** (`engine.SECTORS` `power`, `peer_groups: []`): the fuel complex
  as context — both seaborne thermal coal grades (what Mundra and Ratnagiri
  burn), the Coal India realisation series, brent, USDINR, copper and
  aluminium (T&D capex) — and a chart of the two coal series. Linked from
  no spec. **Do not give `power` a peer group to make the tab look
  finished.**
- **Mail:** a `power` block in `mail_watch.KEYWORDS` (inert until a name
  carries a peer group, written now so it is not the forgotten piece — the
  mining precedent), and a Power bucket in the morning-brief skill.
- **Positioning: OI since 2026-11-20, from the NSE bhavcopy** (PM: *"add
  syrma to OI. Add power sector as well below IT: all names, including
  premier, waaree, suzlon, inox wind, and the gencos, transcos"*). The vault
  fetcher carries neither (it still stamps Syrma `not_in_fno`), so
  `vault_oi.BHAVCOPY` lists 13 names whose `oi` rows are built from `fo_oi`
  by `vault_oi.py --load-bhavcopy` (source `fo_bhavcopy`; refresh.py step
  `open interest (bhavcopy names)`, AFTER the bhavcopy and options steps).
  `fo_oi` is the same number the vault prints, and `derive_3m` (z on the
  sample sd, median gap, endpoint buildup over 63 sessions) reproduces the
  vault's own latest row on all 30 vault names; `--selftest` re-checks that.
  Two differences from a vault row: the price is the front FUTURES close, and
  under 63 sessions the 3m read is withheld (Syrma, futures since
  2026-10-28). The four equipment names (Waaree, Premier, Suzlon, Inox Wind)
  are **OI only**: `entities` rows with sector `power`, no peer group,
  `active = 0`, not in `power.yaml`, the Results roster or
  `yahoo_prices.CANDIDATES` (`engine._nse_symbol` falls back to `BHAVCOPY`
  for their options). **Inox Wind is the exception since 2026-11-22**: it has
  a case agent (below), so its closes are in `CANDIDATES`; it is still out of
  `power.yaml` and `active = 0`.
- **What a bridge will have to decide**, recorded in the spec so it is not
  rediscovered: the cost side is fuel and the store already carries it, but
  the revenue side is REGULATED for NTPC, Power Grid, NHPC and the licensee
  books (CERC return on equity with fuel pass-through), so a coal move
  reaches only merchant and imported-coal capacity. `market_pct` is the
  field that does that work, as captive inputs do in non-ferrous. Merchant
  tariffs (IEX) have no series yet.

### Power Grid — the first coverage case and the regulated-utility model (2026-11-09)

PM: *"Let's start with Powergrid modelling and agent (powergid-agent). Fetch
valuations, you will find 3 models in downloads."* Power Grid is not on the
book, so three things had to exist before a case could: a way for the Analysis
roster to carry a name with no pair, a consensus for a name the Yahoo capture
does not cover, and a model whose driver is not a commodity.

- **`specs/book.yaml analysis_coverage`** lists stocks on the Analysis roster
  WITHOUT a book position (`{token: PWGR, group: POWER}`; the token must be in
  `ticker_map`). `analysis.roster()` adds them with side `coverage` and no
  pair; `expected_legs()` counts them (32 now); `dictated_pairs()` never sees
  them, so a coverage name reaches no Kelly edge until the PM dictates a pair.
  `analysis.coverage_groups()` feeds the orchestrator: a coverage group must
  sit on one rota day like a pair group (POWER is on Thursday), and
  `--sector POWER` works. The agent file is named by the token as always,
  **`pwgr-agent`** (PWGR IN is what the IMS would print); the PM's
  "powergid-agent" is read as that.
- **A P/E build may carry its own `consensus`** (`{FY: {eps, source}}`),
  the way an EV build carries EBITDA, when `estimates` has nothing for the
  name (`case_brief.brief`, `consensus_source: build`). Power Grid's is
  Bloomberg's, read from the JPM model's own `consensus` sheet (FY27 19.215,
  FY28 19.34). The daily Yahoo capture stays IT + EMS (PM, 2026-10-06).
- **POWER runs on P/E, median anchor, σ range** (`case_bands` / `case_anchor`
  entries; `multiple_sigma.SYMBOLS` has POWERGRID). σ on the first fetch:
  8.6% (13-week, 90 weeks), the lowest in the set — a utility's multiple
  moves a third as much as an IT large cap's.
- **`packages/book/power_model.py`** (21-check selftest, Excel recalculation
  included when Excel is on the box) builds `Power_Grid_model.xlsx` from
  `model_config.json`. The driver is **capitalisation**: each fiscal year's
  guidance (yellow) spread over its forecast quarters by the year's observed
  Q4-heavy shape, net of the quarters already reported, so a plan line never
  double-counts a printed quarter. Gross block = opening + capitalisation;
  transmission revenue = average block × a **yield** (trailing four quarters
  plus a drift); opex a ratio on the block; depreciation the LATEST quarter's
  rate carried (the pool's rate is stepping down as old assets reach the 90%
  cap, and a four-quarter average put FY28 depreciation 9% above BofA's flat
  line); interest on opening debt; gross debt grows by 70% of capex; dividends
  a payout of the previous year's PAT in Q2/Q3/Q4; cash is the plug. The
  Valuation sheet is **P/E** (`"Valuation basis"` row, which `model_view` now
  reads so the Analysis card prints "EPS × P/E" instead of "EBITDA × ?x"),
  with a P/BV cross-check and a rolling four-quarters-forward EPS from the
  price date. What it leaves out is written on its README: the CERC tariff
  line by line, working capital, FX, the regulatory deferral and JV true-ups.
- **First read.** Model FY27 EPS 16.47, FY28 16.74 against Bloomberg 19.22 /
  19.34 and JPM/BofA ~19.4 / 19.2. The gap is the yield (held at 14.0% where
  FY26 ran 14.9% with its year-end true-ups) and interest on debt-funded
  capex, not the block. At the ten-house median implied FY28 P/E of 15.82x
  (Kotak 270 REDUCE … Elara 360 BUY; median TP 306) the model's own target is
  Rs265 (+2%); the P/BV route the houses actually use gives Rs313 at JPM's
  2.5x, an 18.7x P/E on the model's EPS because consolidated RoE runs 13-14%
  (CWIP equity not yet earning), not the regulated 15.5%. FY27 consensus
  needs H2 EPS of 5.59 a quarter against Q2's 4.16, so the panel has not
  taken the capitalisation cut (Rs300bn → 250-300bn, 03-Nov, RoW delays).
  Brief: base +3.5% / bear −5.0% / bull +12.8% on FY28 at the anchor; Q3 is a
  model DRAFT (capitalisation Rs6,825cr, EPS 4.36 vs MS's pre-result 4.98).
- **A Balance sheet sheet, a sanity check only** (PM, 2026-11-11: *"no
  adjustments or new connections, just a separate sheet for sanity check"*).
  It reads Assets, P&L and Cash flow and NOTHING reads it; the selftest
  holds that. The reported block is screener's consolidated balance sheet for
  Mar-25, Mar-26 and Sep-26 (`model_config.json balance_sheet`, cross-footed:
  each date must balance and carry the model's net worth). The model block is
  gross block less cumulative depreciation, CWIP, the cash plug and one
  balancing figure held at the opening, against net worth and gross debt.
  "Unexplained change" must be zero in every quarter; the two rows above it
  say which typed actual moved by more than the model carries.
  `power_model.py --add-balance-sheet power_grid` writes it into the LIVE
  workbook through Excel (`model_view.excel` grew `addsheet` and `freeze`
  operations); a rebuild writes it too. A config with no `balance_sheet`
  block builds none.
  - First read: the typed actuals hang together (the gap is Rs1,075cr on a
    Rs300,000cr balance sheet after six quarters). But the model's net block
    sits Rs12,378cr above reported fixed assets at Mar-26 and Rs16,891cr at
    Sep-26: the presentation gross block grew Rs29,619cr in FY26 while
    balance-sheet fixed assets grew Rs4,211cr after Rs13,030cr of
    depreciation. "Other assets" took the difference (+Rs14,403cr). Cause not
    read from the annual report. No EPS effect: yield and depreciation are
    both measured on the presentation block.
  - Excel refuses FreezePanes on a MINIMISED window. The first live write
    died there with the sheet half made and nothing saved; the step now
    restores the window for a moment and a failure is a note, never an abort.
- **A project list on the Assets sheet, from the CEA** (PM, 2026-11-13: *"get
  the projects list, their capex requirement, how much has been capitalized,
  the commissioning date/completed. Make it match with the asset base, any
  leftover/spillover report it back"*). **`packages/book/power_projects.py`**
  (34-check selftest) reads the Central Electricity Authority's three monthly
  reports (TBCB under construction, TBCB completed, RTM under construction;
  cea.nic.in Reports > Transmission Schemes), keeps PGCIL's rows and writes
  `projects.json` beside the model, PDFs in `sources/cea/`. **Fetch from the
  listing page** (`LIST_URL`): every link a web search returned for these
  reports was a 404, and only the page's current UUIDs download. Each
  under-construction report's own PGCIL summary row is the guard (count exact,
  cost within half a crore per project, because the report rounds each line).
  `power_model.py --add-projects power_grid [--force]` writes the block under
  the Assets rows through Excel: a quarter grid (the model's capitalisation;
  the listed projects' estimate by charge quarter; still to capitalise by
  anticipated quarter, a live SUMIFS over the table; the difference), a
  summary against the gross block and works in hand, then one row per project.
  Like the Balance sheet, nothing in the forecast reads it (selftested: every
  formula outside the block is identical with and without it).
  - **"Capitalised" is an ESTIMATE**: cost x charged elements / all elements,
    each element weighted equally, transformers and circuits counted in units.
    The CEA gives no rupees. A charged element is booked at COD, later.
  - **Five completed SPVs were sold to the InvIT in 2021** (Vizag, Kala Amb,
    Parli, Warora, Jabalpur). The CEA still lists them under PGCIL, so
    `DIVESTED` keeps them out of every total, matched on scheme text.
  - **First read, September 2026 reports.** Completed TBCB projects (CEA cost
    Rs49,016cr) sit within Rs766cr of the TBCB gross block (consolidated less
    standalone, Rs49,782cr). The charged-but-not-at-COD elements (est.
    Rs6,797cr) are mostly not booked yet. Works in hand not on the CEA's lists:
    TBCB Rs42,449cr (InSTS wins and SPVs not yet transferred), RTM Rs4,943cr
    (the CEA leaves out bay-only work). Rest of FY27: listed projects
    anticipate Rs17,794cr against the model's Rs18,200cr. FY28: Rs69,641cr
    anticipated against the model's Rs32,500cr, Rs48,904cr of it in Q1FY28
    alone (Rajasthan REZ Ph-IV). 70 of 104 projects are late (median 5
    months), and Rs69,997cr has moved into a later fiscal year.
  - **The bulk write route.** `model_view`'s Excel script grew `values` (one
    rectangle in one call) and `style` (one range) operations, and pauses
    recalculation only when a batch carries them. Cell by cell, ~2,000
    formatted cells ran past the 240s limit and left the PM's open window half
    written and unsaved (2026-11-13); in bulk it is 71 operations in ~4s.
- **The three models in Downloads** were MS `794240.PGRD.NS.XLSX` (01-Oct,
  PRE-result; MS's RIC is PGRD), JPM `PGRD.NS_Equity_model.xlsx` (06-Nov,
  the consensus sheet and the quarterly actuals) and BofA `13039097.xlsx`
  (annual only; its PO is not in the file, the mail says 300). Q2FY27
  consolidated came from screener.in's table plus the Kotak and JPM notes.

### NTPC — the second power case and the regulated-generator model (2026-11-18)

PM: *"let's build the ntpc-agent. I have downloaded the models as well, check
them out and let's start building the excel model as well."* NTPC is a
coverage name like Power Grid (`analysis_coverage: {token: NTPC, group:
POWER}`, `ticker_map NTPC: ntpc`, agent **`ntpc-agent`**; the Bloomberg
ticker is NTPC IN). The Analysis roster is 32 rows. Thursday's POWER rota day
now reviews both.

- **`packages/book/genco_model.py`** (34-check selftest, Excel recalculation
  included when Excel is on the box) builds `NTPC_model.xlsx` from
  `model_config.json`. It is `power_model.py` with two differences, which is
  why it is its own builder and not a config switch:
  - **Fuel is passed through.** About half of sales is the energy charge. A
    revenue yield on the asset base would move with coal and generation,
    which earn nothing. So sales = fuel (the same quarter a year earlier x
    1 + `Fuel_growth`) + the **margin over fuel**. The selftest builds the
    fixture twice, with fuel +25%, and holds that no quarter's PAT moves.
  - **The driver is consolidated regulated equity**, the number the company
    reports each quarter. Each fiscal year's ADDITION (yellow) is spread over
    its forecast quarters net of what is reported. Margin over fuel = average
    regulated equity x a yield (trailing four quarters + drift); employee and
    other expenses a ratio on the same base; depreciation the latest
    quarter's rate, carried.
- **Sales INCLUDE the regulatory deferral movement** (the brokers'
  presentation). On the filed layout the movement sits after tax, PBT swings
  by ~Rs2,000cr a quarter while PAT does not, and the tax rate reads anywhere
  from −10% to 34%. On this layout it is 22-28%.
- **Capex, borrowings and net worth are SPARSE typed rows.** They are
  published at balance-sheet dates or not by quarter at all. A model row reads
  the typed figure where there is one and rolls where there is none; untyped
  capex quarters take their weight's share of the year's plan less the typed
  quarters. `crossfoot` refuses a sparse figure typed on a forecast quarter.
- **The addition row's reported figures sit on their own row.** A SUMIFS that
  ranges over its own row is a circular reference in Excel even when the
  criteria exclude the cell; the selftest checks no formula does.
- **A Memo sheet** (the standalone-to-consolidated bridge, standalone
  regulated equity, units, capacity) is typed and nothing reads it; selftested.
- **Valuation is P/E** like Power Grid's, read by `model_view` through the
  same labels. The cross-check is the houses' own route: P/BV on book ex NTPC
  Green, plus the stake per share (`Sub_book_ps`, `Sub_value_ps`). At JPM's
  1.75x and Rs48.7 it prints Rs468 against JPM's own 467.6, so the book roll
  agrees with theirs.
- **EV/EBITDA sits beside the P/E** (PM, 2026-11-22: *"Get the implied
  EV/ebitda for all houses, make a column at the side of the P/E"*).
  `genco_model.ev_block` writes Valuation column C (what each cell is, in D)
  and a table of every house's target with its implied P/E and EV/EBITDA;
  `--add-ev-ebitda ntpc [--force]` puts it into the live workbook through
  Excel, and a rebuild writes it when build.json has `house_tps`. EV is
  price x shares + net debt at the LAST REPORTED quarter. **Each house's
  multiple is measured on the STREET EBITDA (build.json `consensus`, typed in
  a row above the table) and the median is applied to the MODEL's EBITDA.**
  Until 2026-11-25 it was measured on the model's EBITDA, so the median
  multiple gave back the median target exactly, whatever the model earned:
  NTPC's card read Rs407.0, JSW Energy's Rs542.5 (SILENT_BUGS entry 16; PM:
  *"Use house multiple but my ebitda ... whats the point of modelling if we
  dont use the ebitda?"*). No street EBITDA for the valuation year refuses.
  Minorities and JV
  investments are not adjusted. As first written, column B, the basis row and
  the juice stayed P/E (the next bullet changed that the same day). First
  read: 7.72x today, houses 8.17x to 9.66x, median 8.86x. The
  targets spread 32% top to bottom, the multiples 18%, because net debt is
  45% of enterprise value.
- **NTPC's CASE runs on EV/EBITDA since 2026-11-22** (PM: *"Switch to
  EV/EBITDA"*), NTPC alone: `specs/book.yaml case_valuation_names: {NTPC:
  ev_ebitda}` wins over the sector's `case_valuation`, and Power Grid stays on
  P/E. `case_brief.case_valuation(group, token=)`, the sigma fetch and the
  scaffold all take the token, so the three cannot pick different multiples
  for one stock. A name-level case gets its own agent text (`EV_BLOCK_NAME`):
  the sector text says a quarter is volume x EBITDA per tonne.
  - **The build** is quarterly consolidated EBITDA on the model's layout,
    typed as `ebitda_cr`. The street EBITDA is ONE HOUSE, Morgan Stanley's
    model (FY27 Rs68,407cr, FY28 Rs72,771cr), and the build says so:
    J.P. Morgan's consolidated EBITDA is on another layout and no feed has a
    consensus. Net debt Rs271,522cr is September borrowings less MARCH cash
    (September cash is not on file), flagged as mixed dates.
  - **The workbook.** B4 (the basis) says EV/EBITDA and
    `model_view._val_col` reads the column whose header in row 3 matches it,
    so the Analysis card prints column C. C8 is the case's typed net debt,
    not the model's plug. Every older workbook has no header row and reads
    column B as before.
  - **First read at Rs321.5:** anchor 9.15x (thirteen houses, 8.46x to
    9.97x), sigma 6.9% on screener's EV multiple, base +21.0%, bear +7.1%,
    bull +35.9%. On P/E the same day the base was +26.6%. All 5.6 points are
    the Q3 carry: the PM's accepted Q3 was in line on EPS (6.72 vs 6.75) and
    is 2.6% under Morgan Stanley on EBITDA (Rs16,689cr vs Rs17,137cr), the
    rule carries that to FY28, and net debt is 47% of enterprise value, so
    the gap reaches the equity at 1.9 times. The workbook's own target read
    Rs407 (+26.6%), which was the median house target and not the model (see
    above). Corrected 2026-11-25: 9.15x on Morgan Stanley's FY28 Rs72,771cr,
    applied to the model's Rs73,184cr, is **Rs410.9**, and the P/E route
    reads Rs410.8.
  - `eps_memo` in build.json keeps the P/E quarters; the P/E build as it
    stood is not kept in the repo (`data/` is ignored).
- **Consensus is a ONE-OFF Yahoo read, not stored.** Neither NTPC model has a
  consensus sheet (JPM's Power Grid model did). `yahoo_estimates`' helpers
  were called for `NTPC.NS` once: FY27 26.71 (20 analysts), FY28 28.27 (21).
  It sits in build.json `consensus` with that source. The daily capture stays
  IT + EMS. FY27 looks stale: it leaves 6.27 a quarter for H2 against Q2's
  7.25 and Morgan Stanley's 6.75.
- **First read, 17-Nov close Rs321.8.** Result 31-Oct-2026. Thirteen targets,
  Kotak 355 to JPM 468, median 407 = 14.40x FY28 consensus. σ 11.5%. Brief:
  base +25.9% / bear +12.2% / bull +41.2%, nearly all multiple (build FY28
  EPS 28.14 vs 28.27). Model FY27 28.07 / FY28 28.53; Q3 draft EPS 6.72 vs
  Morgan Stanley's 6.75. Over 90 days the price fell 4.4% while FY28
  consensus rose 13.5%.
- **Known and not fixed:** dividends by quarter are an assumed split of the
  reported annual total (they size only cash and net worth). The cash plug
  sits Rs11,800cr above reported at Mar-26 (no working capital). The
  orchestrator's mail search term for this leg is the bare `NTPC`, which also
  matches NTPC Green; hits must be checked by hand.
- The two models were MS `868893.NTPC.NS.XLSM` (16-Nov, post-result; PT 386)
  and JPM `NTPC.NS_Equity_model.xlsx` (05-Nov; FV 467.6).

### Inox Wind — the third coverage case, on EV/EBITDA (2026-11-22)

PM: *"inox-wind agent, lets go. use EV/EBITDA instead of P/E"*. Agent
**`inxw-agent`** (Bloomberg INXW IN; "inox-wind agent" read by the token
rule), entity `inox_wind`. The quarterly model came three days later (below).
- **Registered as a coverage name**, like Power Grid and NTPC:
  `analysis_coverage {token: INXW, group: POWER}`, `ticker_map`, `names`.
  The Analysis roster is 32 with it. It is renewable EQUIPMENT and stays out
  of `specs/entities/power.yaml`. It sits under POWER because that is its OI
  page and its rota sector (Thursday), so no new group needs a rota day.
- **EV/EBITDA by name**: `case_valuation_names: INXW: ev_ebitda`, the
  mechanism NTPC's switch added the same day. σ is fetched on screener's EV
  multiple (`multiple_sigma.SYMBOLS inox_wind: INOXWIND`): 16.2% on the first
  fetch. The build's quarters carry `ebitda_cr` directly; there is no
  per-tonne driver.
- **Closes**: `INOXWIND.NS` added to `yahoo_prices.CANDIDATES`/`EQUITIES`
  (pattern "inox wind limited", so the former holding company Inox Wind
  ENERGY cannot match). Backfilled from 2015. The `entities` row stays
  `active = 0`, so it is still off the Results roster.
- **The street is ONE house.** The mailbox holds one post-result note with a
  target, I-Sec's (Rs85 from Rs120, FY27/FY28 EBITDA Rs966cr / Rs1,438cr,
  16-Nov). Its basis matches screener's consolidated operating profit to the
  crore, so actuals come from screener. Nuvama's Rs123 (18-Nov valuation sheet)
  is LEFT OUT and listed under `conflicts`: the same sheet still carries the
  pre-result model (FY27 revenue Rs6,999cr against H1's Rs2,168cr), and
  divided by post-result EBITDA it would read 15.9x, a multiple Nuvama never
  chose. Yahoo's six-analyst target median (Rs97) is context, not an input.
  The Nuvama and Avendus sheets are binary attachments the M365 connector
  cannot read; they were saved through Outlook COM (outlook_pack's method) to
  the scratchpad, and the Avendus `.xlsb` was converted through Excel. Avendus
  does not cover Inox.
- **First read, 20-Nov close Rs55.46**: EV Rs11,158cr (net debt Rs1,575cr,
  Sep-26), 11.55x FY27 / 7.76x FY28 street EBITDA. Q3 and Q4 are `street`
  (no house prints a quarter), so the base is the anchor alone: +53.3%
  (I-Sec's Rs85), bear +27.8%, bull +83.2%. Nearly all of it is FY28's +49%
  EBITDA growth at an unchanged multiple. The street's H2FY27 needs Rs304cr a
  quarter against Q2's Rs205cr. The PM has a 1x1 with Inox IR at Kotak's
  midcap conference on 26-Nov.
- **Two side effects, both handled:** the orchestrator selftest required at
  least five held targets on every watched case. It now requires every
  `house_tps` row to be read back (the 5-house floor stays for legs parsed out
  of `anchor_why`). And the day-end prints no own-vs-sector split for Inox:
  grading's sector map comes from the entity specs, and Inox is in none.

**The quarterly model, `wind_model.py` (2026-11-25).** PM: *"can you build a
model? I cant find jpm and ms having models for this"*. No house model
exists, so `Inox_Wind_model.xlsx` is built from `model_config.json` on
screener's filed quarters (crore-rounded, so a reported quarter foots to within
Rs3cr and `crossfoot` refuses anything wider), Inox Green's own filed quarter
and the earnings calls. Selftest has 36 checks, Excel recalculation included.
It is the genco/power pattern (config, live formulas, Excel recalc, model_view
reads it by label, `▦ model` chip on the card) with its own drivers:
- **Two segments.** O&M is the listed Inox Green, typed from its filing, plus
  Wind World's 4.5GW book. That book consolidates from Q3FY27: Rs120cr in Q3
  (signed mid-October), Rs150cr a full quarter, +5% a year from FY28. It is a
  step on Inputs that the WTG ratios never absorb, and the selftest proves it
  moves EBITDA by exactly step × O&M margin. WTG & EPC = consolidated less O&M.
- **The driver is a WTG & EPC REVENUE plan per fiscal year, not MW.** The
  company stopped stating quarterly MW after Q2FY26: it declined on the
  Q4FY26 and Q1FY27 calls, and it guides revenue (FY28 ~Rs7,500cr). A model
  run on MW would need history nobody published. MW is IMPLIED: WTG revenue /
  revenue per MW, measured only on quarters with stated MW (Q1FY26 146,
  Q2FY26 202, and Q2FY27's 256, which is I-Sec's ESTIMATE). A reported
  quarter with no stated MW shows blank, never a back-solved number (tested).
  A yellow MW override reverses the direction. The order book rolls forward
  from the last reported book; `crossfoot` requires that book.
- **Costs:** material and EPC/other as ratios to WTG revenue (trailing four
  quarters, revenue-weighted, plus a pp drift), with employee cost as the
  fixed line. The PM's revenue and EBITDA-margin overrides sit on P&L; a
  margin override breaks the segment sum on purpose, and a check row shows by
  how much.
- **Cash:** net working capital is screener's wide measure (other assets less
  cash, less other liabilities). It is held as days of trailing revenue at
  Sep-26's 370 until there is a view. Management's narrower measure read ~200
  at Mar-26 against 310 on this one, and it targets ~150. Net debt resets to
  borrowings less cash at every published balance sheet. Other income is held
  at Q2FY27's Rs23cr, because the trailing average carried Wind World income
  that is in O&M revenue from Q3.
- **Valuation:** EV/EBITDA on FY28 at `Target_ev` (the case's median
  implied, 11.31x) less net debt at Q4FY27 (model). A second line prices the
  same EBITDA through the case's bridge (today's net debt).
- **First read (Rs53.70, 23-Nov):** on I-Sec's revenue the model's FY27 /
  FY28 EBITDA is Rs1,016cr / Rs1,489cr (+5% / +3.5% on I-Sec), because the
  trailing ratios assume Q2's 66% material spike eases. At Q2's ratio Q3 is
  ~Rs219cr instead of Rs320cr. FCF is -Rs1,660cr in FY27 at 370 days, and net
  debt reaches ~Rs3,600cr by FY28. Model target Rs84 (+57%); Rs88 through the
  case bridge. The case's Q3 moved from `street` to the model's `draft`
  (Rs320cr, +5% on the even split), which lifted the base from +58.3% to
  +67.1% (Rs90), bear +39.5%, bull +99.6%. It stays a draft until the PM
  gives revenue and margin.
- The transcripts sit in `data/companies/inox-wind/sources/` (fetch_transcripts;
  no dossier, so no Company tab). The Q3FY24-Q2FY25 PDFs 404 on the company host.

### JSW Energy — the fourth coverage case, and `ipp_model.py` (2026-11-25)

PM: *"jsw energy agent: valuation table, model. Search downloads for models."*
Agent **`jsw-agent`** (Bloomberg JSW IN, so the token is **JSW**; JSW Steel is
JSTL), entity `jsw_energy`, coverage under POWER (`analysis_coverage`,
`ticker_map`, `names`). The models in Downloads were Morgan Stanley's
`649564.JSWE.NS.XLSX` (18-Nov, Overweight, PT Rs613; RIC JSWE) and J.P.
Morgan's `JSWE.NS_Equity_model.xlsx` (02-Nov; its `Consensus` sheet is
Bloomberg's, the only consensus for this name).
- **EV/EBITDA, chosen at the build** (`case_valuation_names: JSW: ev_ebitda`;
  the PM named no multiple). Every house that states a basis is on EV/EBITDA
  and net debt is ~42% of EV. The EV-by-name agent text said "by the PM's word"
  for every such name; it now says "by name" and points at the spec comment,
  which records whose call it was. Regenerating the agents also fixed NTPC's and
  Power Grid's leg lines (now NTPC_PWGR, a tag pair, not "coverage").
- **The valuation table:** ten post-result targets from the mailbox, Rs510
  (JPM UW) to Rs675 (I-Sec BUY), median Rs542.5 = 10.79x FY28 Bloomberg
  EBITDA. Sigma 10.7% (screener EV multiple, `multiple_sigma.SYMBOLS`).
- **`packages/book/ipp_model.py`** (65-check selftest, Excel recalculation
  included) builds `JSW_Energy_model.xlsx` from `model_config.json`. An IPP is
  neither genco_model's regulated generator nor power_model's transmission
  book: earnings move with commissioned MW, PLF and earnings per unit. Per
  bucket (thermal, hydro, renewables): MW from a fiscal-year addition plan
  (yellow) net of what is reported; generation = average MW x hours x the
  **same quarter's PLF a year earlier** (hydro runs ~90% in Q2 and ~14% in Q4);
  EBITDA per unit on a basis the config names per bucket, `yoy` or
  `trailing4`, with revenue per unit allowed its own (`rev_basis`), because
  renewables' EBITDA per unit is seasonal while O2's Q4FY26 revenue was a
  one-off. Others is the plug on reported quarters, so the buckets always add
  back to EBITDA + other income (a check row, zero everywhere). **Gross debt
  is the plug** (capex + dividends - CFO - equity), cash held at the last
  reported balance: for a developer spending Rs20,000cr a year against
  ~Rs7,000cr of CFO the funding gap must land on interest.
- **The Valuation sheet is EV/EBITDA only, in column B** (PM, 2026-11-25:
  *"remove the PE column"*). On its first day it was genco_model's layout,
  P/E in B and EV/EBITDA in C, and the two read Rs367 against Rs542.5 on the
  same model. The P/E column applied 31.5x, measured on Bloomberg EPS, to a
  model EPS 32% below it. Depreciation plus interest take ~88% of FY28 EBITDA,
  so a 5.5% EBITDA gap to Morgan Stanley is a 27% PAT gap. The target
  multiple is the houses' median on Bloomberg's FY28 EBITDA (Rs15,292cr, the
  case's denominator), 10.79x, applied to the model's Rs14,296cr: **Rs484,
  -0.4% on the 25-Nov close of Rs485.80**. For its first hours the house
  multiple was implied on the model's own EBITDA (11.54x), which handed back
  the median target of Rs542.5 whatever the model earned (SILENT_BUGS entry
  16). Target_pe is gone from Inputs.
  `ipp_model.py --rewrite-valuation <entity>` rewrites the sheet in the live
  workbook through Excel after a re-strike: it refuses if P&L or Cash flow do
  not line up with a fresh build, takes an old workbook's Target_pe row and
  name off (`model_view` grew `delrow` / `delname`), and then checks that
  every formula reads as a fresh build's. Two reader fixes came with it.
  `model_view.valuation` falls back to the typed multiple when there is no
  JV-stripped one, so Inox Wind's card stops printing "EBITDA × ?x".
  `set_cmp` reads the column the card reads, so the orchestrator's MODELS line
  for NTPC now shows the EV/EBITDA price, not the P/E one.
- **First read (Rs502.55, 23-Nov):** the model's FY27 / FY28 EBITDA is
  Rs11,844cr / Rs14,296cr, 6% under Bloomberg (Rs12,583cr / Rs15,292cr) and
  close to I-Sec and JPM. Its Q3FY27 draft is Rs2,398cr against Morgan
  Stanley's Rs2,656cr: thermal and hydro agree within Rs15cr; renewables are
  Rs114cr lower and Others Rs117cr lower (the trailing four quarters carry
  Q4FY26's -Rs421cr year-end item). FY28 juice at the 10.79x anchor: bear
  -25.9% / base -9.5% / bull +8.8%. The base is negative only through the Q3
  carry (EV is 1.71x market cap); at a Q3 in line with MS it is ~+8%. No lean.
- **A silent bug it would have tripped, fixed first:** the bare token `JSW`
  matched "JSW Steel", "JSW Infrastructure" and "JSW Dulux" in move_check's
  mail check. JSW Steel is a book leg with heavy mail, so its news would have
  read as JSW Energy's. `move_check.SIBLINGS` adds a negative lookahead for
  the group's other names (the token still counts in "JSW - UPGD ADD" and
  I-Sec's code lists), with acceptance and rejection tests, and
  `orchestrator.search_terms` drops such a token from the Outlook search.
- **Plant by plant since 2026-12-03** (PM, after asking whether plant
  capacities and utilisation are disclosed: *"Do both, but show a final
  total"*). They are disclosed. The company's deck gives net generation per
  thermal plant (total and long-term, so the merchant slice), PLF by
  technology, and revenue and EBITDA per entity (J.P. Morgan transcribes
  them; ten quarters). A config's `plants` replaces the thermal bucket and
  `additions` splits a bucket's new MW by technology. The bucket rule is
  kept for any config without them, and the old fixture still passes.
  - **Thermal: contracted per MW plus merchant.** A PPA's capacity charge
    and Barmer's regulated return are paid on availability, so EBITDA per
    unit swung thermal EBITDA with any PLF. Barmer's EBITDA sits at
    Rs158-188cr a quarter whatever it generates. Each plant now earns
    average MW x contracted EBITDA per MW, plus merchant MU x (merchant price
    - the fleet's fuel cost per unit). Merchant MU = total less long-term
    generation.
  - **Contracted per MW is measured on one quarter.** It needs that
    quarter's merchant price, and Q2FY27 (Rs6.9, IIFL / J.P. Morgan) is the
    only one disclosed. Barmer sells nothing merchant, so it is measured on
    every quarter.
  - **Each base has its own window,** typed on Inputs (`From_PLF_`,
    `From_Share_`, `From_CPM_`). KSK's UP tariff cut runs from Q2FY27, so
    its trailing average no longer carries the old Rs2.8-3.2 per unit.
    Utkal's long-term PPAs run from Q1FY27. Maruti's PLF is Morgan Stanley's
    80%: its one quarter is part-consolidated.
  - **The KSK expansion copies KSK** (`copy_from`), because no PPA is tied.
  - **Renewables added** go to wind / solar / hybrid by Morgan Stanley's
    under-construction mix. Each earns its contract tariff (Rs3.57 / Rs2.79 /
    Rs3.96) x the fleet's last-four-quarter margin (~81%), at that
    technology's year-ago reported PLF; hybrid takes the mean of wind and
    solar. The operating fleet is held at its last reported MW.
  - **The segment sheet has three layers** (PM, same day: *"The capacity
    sheet is too messy. Get the summary at the top, keep the PM view and
    each plant specs lower"*):
    1. The SUMMARY: every line's EBITDA, the total the P&L reads, a check
       row that is zero in every quarter, then capacity, generation and PLF
       by group.
    2. The PM VIEW: every override on the sheet, in one block.
    3. The DETAIL: one outlined (collapsible) block per plant and line.
    Readers find rows by label, so the move changed no number; JSW's and
    Tata Power's targets rebuilt identical. The selftest checks the order.
  - **First read:**
    - Q3FY27 EBITDA is Rs2,480cr (the PM accepted the bucket model's
      Rs2,398cr; Morgan Stanley has Rs2,656cr).
    - Thermal is Rs1,732cr, not Rs1,647cr: KSK's cut is fully in, but
      merchant at Rs6.9 is Rs498cr.
    - FY28 EBITDA is Rs13,962cr, not Rs14,296cr: Rs277cr from contract
      tariffs, Rs57cr from thermal.
    - Target Rs464, not Rs484. FY28 merchant EBITDA is Rs2,088cr, so Rs1/kWh
      on the merchant price is ~Rs430cr a year.
    - The case build, juice and lean did not move. The case asks the PM
      which Q3 to carry.
  - **Every row label on a sheet must be unique.** The renewables total first
    reused the fleet's labels, and a lookup by label read the total as the
    fleet. The selftest now checks it.
- **Known and not fixed:** Bloomberg's FY27 leaves Rs3,046cr a quarter for H2
  against MS's Rs2,800cr, so some estimates probably predate the result. 47.6mn
  promoter warrants (Rs525) are out of the money and left out of the share
  count (JPM's 1,881mn includes them). The model has no working capital (H1
  CFO was Rs570cr), so its debt runs light if that persists.

### Tata Power — the fifth coverage case, plant by plant AND business by business (2026-12-03)

PM: *"Lets create a tata power agent, do the valuation accumulation like jsw
power ... Instead of segments like thermal, renweables, if available from
presentations and models, get the plant wise plfs, margins, capacity etc,
then a net sum."* Agent **`tpwr-agent`** (Bloomberg TPWR IN; TATA is Tata
Steel), entity `tata_power`, coverage under POWER (`analysis_coverage`,
`ticker_map`, `names`; the Analysis roster is 35). EV/EBITDA by name
(`case_valuation_names: TPWR`), chosen at the build. Only ONE model was in
Downloads: J.P. Morgan's `TTPW.NS_Equity_model.xlsx` (25-Nov). The second
file was a re-download of Morgan Stanley's JSW Energy model.
- **`ipp_model.py` grew `businesses`** (selftest 89 checks; JSW Energy's
  workbook still builds cell-identical). Half of Tata Power's EBITDA has no
  power plant. A config lists each such line with typed revenue and EBITDA
  incl. other income and a kind: `regulated` (average regulated equity x a
  yield per quarter; equity grows at `re_growth`), `margin` (revenue x
  margin) or `flat` (carried). The ratio's base is `yoy`, `trailing4` or
  `fixed` (a typed constant: Delhi, whose FY26 carries true-ups). Every line
  has yellow override rows and joins the FINAL TOTAL, whose check row stays
  zero. `ebitda_basis: "incl_other_income"` adds a P&L row and values on it;
  `other_income_override` prefills the P&L's override row.
- **The lines are the company's cluster-wise table**, from the six results
  presentations Q1FY26-Q2FY27 (each deck's quarter and its restated year-ago
  column), fetched off BSE through screener's document links. They add to the
  filed P&L within Rs0.5cr in all ten quarters. Plants: Mundra with coal and
  shipping (4,150MW), Maithon (1,050MW), and Trombay + Mumbai hydro + Jojobera
  + Haldia (1,925MW, ONE reported line). Renewable generation is the bucket,
  with wind, solar and FDRE/hybrid added at their tariffs. Businesses: TP
  Solar, EPC and rooftop, Mumbai transmission, Mumbai distribution, four
  Odisha discoms, Delhi, and three elimination lines.
- **Generation for Mundra and the Trombay line is DERIVED** (MW x the deck's
  PLF x hours): the company prints PLFs, not MU, for them. Maithon's is
  reported. EBITDA is per MW (contracted), so the estimate moves revenue per
  unit only.
- **Which EBITDA.** The case and the workbook use the COMPANY's EBITDA, which
  includes other income and the regulatory deferral movement (Q2FY27
  Rs4,245cr). The filed figure in broker headlines is Rs3,667cr; Kotak and
  BNPP print Rs3,917cr. In the config the regulatory movement sits in other
  income, so P&L "EBITDA" is the filed figure and "EBITDA incl. other income"
  the company's.
- **The street is ONE house** (J.P. Morgan FY28E Rs20,022cr). Its Consensus
  sheet is a Bloomberg pull from before FY25 closed; no mail prints annual
  estimates. Its annual sheet also holds Rs1,252cr of regulatory deferral
  income flat below EBITDA (its quarterly estimate has zero; H1FY27 ran
  Rs97cr). Adding it would move the anchor from 9.39x to 8.84x and the
  workbook target from Rs380 to about Rs346. Recorded in build.json
  `conflicts`; a second house's annual numbers would settle it.
- **First read, Rs326.60 (2-Dec):** eight post-result targets, Kotak 315 to
  Elara 485, median 392.5 = 9.39x FY28 (8.34x today). Sigma 6.2%. Q3 draft
  Rs4,341cr (6.4% under the even split of JPM's FY27E). Base +8.6%, bear
  -1.5%, bull +19.3%; the workbook reads Rs380 (+16.5%) on its own FY28
  EBITDA of Rs19,610cr. No lean.
- **Outside every line:** the Kleros arbitration award (~Rs6,113cr,
  unprovided, appeal 19-Jan-2027), minorities (Rs8,071cr), and Mundra's
  Section 11 direction lapsing 31-Dec-2026.
- **`move_check.SIBLINGS` gained TATA**: an all-caps "TATA POWER" or "TATA
  MOTORS" subject line matched Tata Steel's token. Tested both ways.

### Demand, IEX and the India 10Y — tracked on the Power tab (2026-12-11)

PM: *"2 major things we track: india interest rates and power demand. You
will find mahir mudra from nuvama's excel for the daily demand. fetch rates
from a single source"*, then, after the test below, *"Yes, track all three"*.
`packages/adapters/power_watch.py` (selftest 12) writes **`power_series`**
(its own table, never `prices`); `engine.power_watch()` rides
`/api/sector?id=power` as `power_watch`, so the vault copy needed no new
route; app.html draws a table (last, 1w, 4w, 1y) and three charts with a
6M/1Y/2Y/ALL picker above the coal chart. refresh.py step `power watch`.
- **Demand and IEX** come from Mahir Moondra's Nuvama "Daily Power Demand"
  mail (and "Weekly Power Demand"), attachment "Power demand Supply ...
  Final.xlsx", saved through Outlook COM by reusing `outlook_pack.PS` with
  this mail's subject, prefix and file name substituted (a guard refuses if
  those markers move). **The file is cumulative from 2022-04-01**, so a run
  before the ~09:15 IST mail just reloads yesterday's and loses nothing; no
  in-process retry. It lands in `data/staging/power/`, which git ignores:
  broker content, public remote. Data runs to T-2. Sheet `Daily`, dates
  across columns; **"Energy Met (MU)" appears twice and the second is a
  #REF! growth row**, so the parser takes the FIRST occurrence (the first
  analysis read demand growth of −1,537% off the second).
- **The 10Y is FBIL's par yield, tenor 10, semi-annual** (RBI's benchmark
  administrator, no login). investing.com 403s, worldgovernmentbonds refuses
  a non-browser origin, FRED is monthly. **FBIL's public date list lags about
  a week** (on 11-Dec it ended at 04-Dec while 07..10-Dec downloaded), so the
  daily top-up PROBES every weekday of the last 30 days; an unlisted day that
  answers HTTP 500 is "not out yet", never a failure. History before
  2026-11-11 is WEEKLY (`--fbil --since 2023-01-01 --weekly`), one print per
  ISO week; the chart reads the same and it spared ~1,000 requests.
- **YoY is 364 days back**, so a Sunday is never set against a Monday.
- **Tracked, not sized.** Weekly returns of the 12 power names (8 utilities
  plus Inox Wind, Suzlon, Waaree, Premier), Apr-23..Dec-26, on Nifty + the
  change in each factor, HAC t: demand and the 10Y add at most 4% of R² over
  Nifty; IEX moves all 12 the same way (t ~2 on NHPC, Tata Power, NTPC,
  Waaree, +0.5–0.9% per +10% IEX) but JSW Energy, the merchant earner, not at
  all, so it reads as sector sentiment. No beta is served and the page says so.
  The test scripts were scratch and are not in the repo.

## Capital Goods & Defence, Oil & Gas, Auto Ancs — tracked tabs (2026-12-16)

PM: *"Add a Capital Goods & Defence subtab to the front-end. Also add Oil & Gas,
Auto Ancs."* Three more tabs in Power's shape: a spec roster
(`specs/entities/{capgoods_defence,oil_gas,auto_ancs}.yaml`), every name
`peer_group: null`, no pillars. **Do not give them a peer group to make a tab
look finished.**
- **Rosters, 33 names, all F&O.** Capital goods 14 (the PM's 30-Nov working set:
  pipes and cables out) plus defence 6; oil & gas 8; auto ancs 5. Ashok Leyland
  and Force Motors are NOT in auto ancs: they build vehicles, and OEMs left
  coverage on 2026-10-21.
- **Polycab and KEI joined on 2026-12-17** (PM: *"add polycab, kei and havells
  to the capital goods tab, add to consumer electricals. Add in OI tab as
  well"*). Havells was already there. Capital goods is 16, the three rosters
  35. Ids `polycab`, `kei_industries` (Bloomberg KEII IN); spec, the SECTORS
  roster, `yahoo_prices.CANDIDATES`/`EQUITIES`, `vault_oi.BHAVCOPY` and
  `sector_oi`'s capital-goods half. Astral and Supreme (pipes) stay out.
- **The tab lists its stocks.** `roster` in the SECTORS entry ->
  `engine.sector_roster` -> close and 1d / 1w / 1m / 3m / 1y on calendar-day
  windows, by display group. It rides `/api/sector`, so the vault copy needed no
  route. A window with no close near its start prints a dash. So does 1d when the
  name lacks the previous session: Yahoo had no 15-Dec bar for six of them, and
  the row-before difference printed a two-session move as 1d.
- **They also reach** Results, Futures vs cash, results_today's core list,
  grading's sector map (so sector_rel baskets) and delivery, all through the
  specs. The morning brief has a bucket for each.
- **OI since the same day** (PM: *"Add to OI"*): all 33 sit in
  `vault_oi.BHAVCOPY`, so the Flows OI page carries them, and
  `sector_oi.ORDER` gives each sector a positioning line in the daily review
  and the Morning read. Capital goods is split from defence, and oil & gas into
  producers / fuel marketers / gas, when they disagree. Siemens Energy's 3m read
  is withheld until it has 63 sessions (futures since 2026-09-30).
- **Not done:** no consensus capture, no case agents, no rota day.
- **Closes from 2007.** Two wrong-basis prefixes were deleted: ABB before
  2007-06-28 (+443% in a day) and GE Vernova T&D before 2008-06-30 (+4,934%).
  A full re-fetch brings them back. Motherson's +28.6% on 2022-01-14 (the
  wiring demerger) is left in, unverified.
- **The nav bar wraps now**, and "prices only" moved from a chip to a tooltip:
  the new tabs had pushed Results off the right edge, and the scrollbar is
  hidden.

## Sector positioning in the daily review — `sector_oi.py` (2026-11-20)

PM: *"an analysis on each sector, looking at the OI in the daily review? Not
a dtd, but a 1-2 month analysis that shows how each sector is in flavour"*,
then *"% numbers dont mean anything on an individual basis on stocks. What I
like: read column on a long-term basis. I also would like weekly sharp
movements in sectors"*. `packages/book/sector_oi.py` (19-check selftest,
read-only, no table, no route) prints one line per sector, and daily_review
Step 2d shows it before the pair review.

- **The long-term read** is words, never per-stock percentages: the sign of
  the sector's median OI change against its average price change (longs
  building / shorts building / shorts covering / longs leaving, with a
  dead-band), over one and two expiry cycles, led by whether the sector's
  share of ALL stock-futures OI by value rose or fell more than 10%. Power is
  read by half (utilities, equipment) when the halves disagree.
- **Anchors are cycle-matched, not "21 sessions ago".** OI across expiries
  drops the session AFTER expiry (27-Oct: Rs5.26 lakh cr, then 4.85) and
  rebuilds. A fixed lookback from early in a cycle lands late in the last one
  and reads the roll as everyone leaving.
- **The week** is the same reading over 5 sessions against the sector's own
  trailing weekly readings. 1.5 sd on OI or price prints `SHARP`. A window
  spanning a roll is "expiry week, not read" and is kept out of the history.
  A sector direction that under half its names share prints "Mixed".
- Sectors are the OI page's, with aluminium and zinc as non-ferrous. A name
  short of history (Syrma) is left out and named under the table.
- First read, 19-Nov: one sharp line, non-ferrous shorts building in all four
  names (OI move 4.5 sd of a normal week).
- **Also on the Morning read since 2026-11-23** (PM: *"why do i not see it in
  the daily today"*, then *"Yes, Morning read"*): a "Sector positioning ·
  futures OI" panel under the overnight callout, above the cement watch and
  the mail. `engine.morning` attaches `sector_oi` (`engine._sector_oi`,
  cached on fo_oi's newest date and row count), so it rides `/api/morning`
  and the vault copy needed no new route. `sectorOiHtml` in app.html; only a
  SHARP week is coloured. A build failure is one line in the amber warning.
  **Collapsible, closed by default** (PM, same day: *"in the collapsed
  state, depending on the urgency, make the tab colored"*): the closed bar
  is plain with no sharp sector, amber with one (>= 1.5 sd), red when any
  sector is at >= 3 sd, and it names the sharp sectors.

## The vault copy — one file in OneDrive, rewritten every refresh (2026-09-20)

PM: *"can we create a copy of the front-end in the vault that can be accessed
by me elsewhere? It should get updated with each full-refresh?"* The vault is
in OneDrive, so a file written there syncs to the phone and to any other
signed-in machine. That is the entire delivery mechanism — no server, no port,
no hosting cost, the same constraint everything else here is built under.

`packages/web/export_static.py` writes **ONE self-contained HTML file** to
`OneDrive - PinPOINT\Obsidian Vault\Investment Micro-System\`, beside a README
that tells the PM how to read it. **NOT into `Dashboard/`** — that is the old
vault system's node dashboard on 8765, which the standing ruling says is not
this project.

**It is a photograph of the app, not a second app.** `app.html` is copied
through byte-identical with ONE `<script>` inserted before `</head>`; ~920
`/api/*` payloads are computed once by importing `engine` directly and baked
into that script, and a shim in front of `window.fetch` answers from the map.
The day this exporter starts editing app.html is the day the vault copy and the
desk copy can disagree about what the system says, and a second front end is
exactly what this project does not want.

**It imports `engine`; it does not call the server.** refresh.py runs
unattended and serve.py may not be up — driving the export over HTTP would make
the vault copy silently skip on any morning the port was busy.

### Three things cannot survive the freeze, and each is loud

- **A missed route** lands in `window.__IMS_MISSES` and turns the snapshot bar
  amber with the route named. **This is not theoretical.** The first build
  trimmed `/api/tape?pillar=…` with no `groups`, on the reasoning that app.html
  hides the Pair tab when `live:false` (IT, Auto) so that request is
  unreachable. A click-through of the nav missed it **three times**: `pair` is
  SECTOR_SCOPED, so switching to IT or Auto re-runs `loadPair()` for the new
  sector even though the section is not the visible one. It costs **3.7MB of
  the 11MB** and it is baked, because the cheap alternatives are worse — an
  `{error:…}` stub makes `getTape()` throw into a visible error banner on a tab
  where nothing is wrong, an empty payload draws a blank chart (the silent
  hole), and leaving it to miss puts a permanent amber warning in the bar.
- **Staleness.** The in-page refresh light reads the FROZEN `status.json`, so
  it stays green forever once the file stops being rewritten — a copy that
  stopped updating would look exactly like a quiet market, which is the failure
  `refresh.py`'s light exists to prevent. The snapshot bar therefore counts
  **weekdays in the viewer's own browser** against the export stamp, the only
  clock in the file that still moves, and goes amber at 2. Weekdays rather than
  true trading days because a holiday calendar is another thing to maintain and
  wrong the first year nobody updates it; the bar says "weekdays" so the
  approximation is stated rather than implied.
- **Filed PDFs** (~20MB, not in git) stay on the desk machine. The citation
  links remain — they are provenance — and a click says where the document is.

### Wiring and the two rules that fell out of it

**A step in `refresh.py`, LAST, after `front end`** — `build_frontend.py`
verifies every route renders, and exporting a route it just failed on would put
the failure in the vault where nothing checks it. **BACKGROUND**, for the same
reason as the IndiaMART sweep: ~920 payloads take ~80s and the `.vbs` launcher
runs refresh BLOCKING before opening the page, so a foreground export turns an
~18s morning launch into ~100s. Never fatal — OneDrive being signed out is a
laptop condition, not a code failure.

**Deliberately NOT in `SKIP_IF_DONE`:** a second double-click at 15:00 should
re-export against the fresher closes, exactly as the equity load re-pulls them.
That permits two exports running at once, which is why the write is **atomic**
(temp file beside the target, `os.replace`) — OneDrive watches that folder and
must never sync a half-written 11MB page that opens blank on the phone. The
background log name is now derived from the step label, so
`cement_watch_last.log` keeps its name and the new one is
`vault_copy_last.log`.

**The Book is included and `--no-book` excludes it.** The vault is the PM's own
OneDrive inside PinPOINT, not a third party; "position data stays in gitignored
`data/`" is a rule about the git remote, and this exporter writes nothing into
the repo. Excluded, the Book tab says so rather than rendering empty.

**`--selftest` carries route parity with `serve.py`.** A route app.html fetches
that the exporter does not enumerate FAILS the test, rather than becoming a
blank tab in the vault. It also checks the key normaliser both ways (it exists
twice — Python and JS — and a divergence misses every parameterised route while
the plain ones keep working, which reads as "some tabs broke") and the
`</script>` break-out, with an acceptance case beside the rejection case per the
GLOB lesson. **One fixture was wrong on its first run and the code was right**
— it expected `?pillar=…&groups=…` in insertion order, forgetting that the
whole point is to SORT and `groups` < `pillar`. Comment left at the site, per
the drawdown- and Saturday-fixture precedents.

Verified by opening the exported file and driving it: every sector × every
visible sub-view, all four `#win` options, all five pillar pills, all seven
index ranges (3 charts each), all 30 OI rows expanded, all 23 what-moved rows
expanded, all 801 `oi_movers` date×window combinations, every company picker in
four sectors, and the `/data/` link interception. **Zero misses.**

### It updates daily, and there was exactly one hole

The chain: the Claude Desktop scheduled task `daily-full-refresh` fires
`/full-refresh` at 08:00 → its Step 3 is `python packages/refresh.py` → whose
last step is `vault copy`. The launcher re-runs the same file on every
double-click, so a second export lands whenever the PM opens the dashboard.
Nothing extra to schedule.

**The hole was `daily_review`, and it is the one staleness the snapshot bar
cannot catch.** That skill runs **outside** `refresh.py` on purpose and is the
only thing that writes `book_*` — so a review loading a paste at 16:00 changed
the Book tab on the desk and left the vault copy showing the PREVIOUS
snapshot's positions, pairs, YTD ledger and long/short index until 08:00 the
next day. The bar would still read "today · green", **correctly** for
everything that came out of the morning refresh and **wrongly** for the book,
and nothing on the page can tell the two apart — a green light over a stale
half is worse than an amber one over the whole.

So `daily_review` grew **Step 2c: re-export, foreground, after the paste loads
and after the review verdicts are recorded** (one run at the end covers both —
`add_review` writes `book_pair_reviews`, which the tab renders). ~90 seconds.
The same rule generalises: **any skill that writes a table the page reads and
does not run inside `refresh.py` owes the vault copy an export.** Today
`daily_review` is the only one.

Its "position data stays local" bullet is amended rather than deleted — the
vault copy is a deliberate, PM-sanctioned exception to it, and a rule with a
silent exception is how the rule gets ignored.

**A second hole, same shape, in the 08:00 run itself.** `refresh.py --consume
metals` returns BEFORE the STEPS list, so it does not re-run `vault copy` — and
the Kotak pack lands ~08:50-09:00 IST against an 08:00 start, so on a normal
morning the export is built off PRE-PACK scores and the late-pack path then
rescores behind it. Both the `full-refresh` skill and the scheduled task's own
prompt now say to run `export_static.py` after `--consume metals` +
`run_scores.py`, and say why. **Nothing else in the 08:00 sequence needs it**:
mail, brief, cement pack and BBG all finish before `refresh.py`, so its own
step already catches them. Rescoring without re-exporting is how the offline
copy and the desk quietly stop agreeing.

### The IndiaMART watch: the median could not move, and the plain mean lies (2026-09-20)

PM: *"what happened to the cement price check from daily mart? Any updates?"*
then *"can we do a mean instead of median?"* Both answered with the panel's own
20 captures; full write-up is `docs/SILENT_BUGS.md` **entry 11**.

**It ran perfectly and signalled nothing.** 20 captures (2026-08-28 ..
2026-09-20, ~1,100 listings/day; only 09-02 and 09-03 missing, days no refresh
ran at all). Across 5 regions x 19 day-pairs, **all 95 matched-pair medians
were exactly +0.000** — while ~40% of matched listings re-priced every day. A
median of per-listing changes only leaves zero when MORE THAN HALF the panel
moves the same day; the most that has ever moved at all is 45.3%. **The
indicator was structurally incapable of firing and read on the page as a calm
market.**

**The plain mean was refused, with numbers.** A listing flipping 290 <-> 430
reads +48.3% up and -32.6% back, so the arithmetic mean of a round trip on an
UNCHANGED price is **+7.86% per leg**. Compounding the daily plain means over
the 19 day-pairs gives **+10.72%** against a panel whose own median level went
**-1.47 / 0 / 0 / 0 / 0**, and it was positive on **19 days of 19**. At
`ALERT_PCT = 1.0` it would have alerted most weeks on churn.

**`matched_pct` is now the MEAN OF LOG CHANGES.** It cancels the flip by
construction and compounds to +0.55% against a true ~0%, and unlike the median
it has variance (-0.40 .. +0.30, both directions). `matched_median_pct` and
`n_moved` are stored beside it and `--report` prints `moved%`, because **+0.00
across a panel where 40% re-priced and +0.00 across one that did not move are
different statements and the headline cannot tell them apart.**
`--rebuild` recomputed all 20 captures from `cement_watch_listing` — the
listings table holds every row ever scraped, so a change of statistic
backfills rather than starting a second basis inside one column. The selftest
gained four cases: the symmetric flip (log mean 0 where the plain mean is
+7.859), a real uniform +5% coming through as log(1.05), and the duplicate fix
below — acceptance beside rejection, per the GLOB lesson.

**A second bug in the same function.** The matched-pair join built
`{product_id: price}` over rows keyed `(capture_date, product_id, city,
category)`, so an id under several cities silently kept **whichever row SQLite
returned last** — 727 collisions, up to 4 copies, and the same listing could
appear to move between two copies of itself. `_panel()` averages now.

**`ALERT_PCT = 1.0` IS NOW CALIBRATED, and the August guess survived.** There
was nothing to calibrate against while the median sat at zero. On the log-mean
basis: 95 readings, mean +0.027, sd 0.368, |move| p95 0.694, **p99 0.949** — so
1.0 sits just above the panel's own 99th percentile and fires on **0 of 19
days** at `MIN_REGIONS = 2` (0.5 would fire on 16%). The value did not change;
the justification did. **Still thin at 19 day-pairs — re-measure at ~60.**

### The ask chart is on the Cement tab, and the line is a MEAN

PM, same day: *"put the first graph below the score graph in cement tab, above
the stock price"*, then *"why can't you just put the average of all bags in a
region"*. Both taken; the log-mean panel is NOT displayed anywhere — it stays
the alert statistic and nothing else.

**The chart line is the MEAN level, and the median was wrong for it too.** Over
the 20 captures the mean is both more informative and smoother: **south's
median is pinned at exactly 300 on every single day** while its mean moves
308.1-312.8, and **north's median jumps to 350** where its mean stays inside
336.0-345.5. A panel carrying ~100 distinct price points puts a median on a
round number and holds it there — the same coarseness that pinned the
matched-pair median at zero, showing up a second way. Stored as `mean_bag`.

It is the **per-listing** mean (`_panel()`, so a listing syndicated across four
cities counts once), which lands within ~1 Rs of the raw all-rows mean on every
region and is the sounder of the two.

Plumbing: `engine.cement_watch()` gained a `series` block and the chart rides on
**that existing route rather than a new one** — the Overview already fetches it,
and a new route would have to be added to `export_static.py`'s enumeration or
the vault copy would render the panel empty. `drawCementAsks()` reuses
`lineChart()`, so the three charts share one visual grammar, and it renders on
**cement only** — an empty box on the other four sectors would read as a broken
query.

**The x-axis says its own span, in the axis label.** The ask chart is
sandwiched between two charts running the selected span (often months) while it
holds 20 days, and three stacked charts read as one shared time axis unless
told otherwise. The axes genuinely cannot be made to match — capture began
2026-08-28 and nothing before it exists — so the label carries
`own span 28 Aug-20 Sep, shorter than the charts above and below` rather than
leaving it to the note underneath.

**AND IT HAS NEVER HAD THE EVENT IT EXISTS FOR.** The whole point is to lead
the Kotak pack by ~15 days. **The pack has printed no new month since capture
began**: the Monthly Prices sheet in the 2026-09-18 staging file ends at
2026-08-31 (Excel serial 46265 — checked directly), so 20 days into September
there is no September column at all. The loader is right; Kotak has not
published. So the upper tail measured above is **noise only, never a known
true positive**, and nothing yet says whether this panel leads, lags or is
unrelated. Keep sweeping; judge it on the first real hike.

## The Results tab — sell-side estimates vs the print, added 2026-09-22

PM: *"add a Results tab in the end, it will be used for forecasting, storing
result estimates from sell-side analysts... sectors and then within that,
companies. Within each company, a view of results and estimates for quarter."*
Last top-level tab. Sector chips → company picker → one panel per period,
newest first: every house's estimate for a metric, the consensus, the print,
the surprise, a beat/miss verdict. `/api/results?sector=&entity=` →
`engine.results_view` (transport shim) → `packages/results/results_io.py`,
which owns the arithmetic, the loader and the selftest (basket_index's split).

**THERE IS NO NEW NUMBER TABLE, DELIBERATELY.** Estimates go in `estimates` —
whose schema comment has said "feeds the Projections tab" since day one; this
is that tab — and prints go in `observations` with `factor='actual'`, the
convention concall-ingest and `steel_actuals.json` already use. So the Q1FY27
steel and aluminium prints P4 grades against showed up on the tab before a
single row was loaded for it. Both tables carry a NOT NULL quote, so invariant
1 holds on both sides of every row. The one new table is `results_calendar`
(WHEN a print lands) because neither existing table has a place for a date
that is not a fact about the business. The consensus panel and valuation_pe
filter on `broker IN ('consensus_yahoo','bloomberg')`; those two names are
REFUSED as brokers here, so the machine feed and the house rows can never
blur. Nothing on this path reaches `prices` or `pillar_scores`.

**The roster is a UNION, resolved through the peer group first.** Specs (a
scored name's `peer_group` names its tab — aluminium.yaml says `sector:
aluminium` for six names whose tab is `non_ferrous`; a reporting unit such as
Novelis takes its parent's), then the `entities` table (IT lives only there),
then the dossiers joined on NSE symbol via `yahoo_prices.CANDIDATES` (Ather
and Eicher have no spec and a NULL sector in the table). 47 names, none
unplaced; an unplaceable one would list under `other`, never vanish. Every
sector chip renders even at 0/N, and the picker offers every covered name
with "nothing stored" against the empty ones — the picker is the coverage
list, not a list of what happens to be loaded.

**Three guards in the loader, each with acceptance AND rejection cases in
`--selftest` (27 checks):**

- **All-or-nothing per file.** One bad row refuses the whole file with every
  problem listed. A half-loaded file is the partially-corrected shape from
  the aluminium clean-up: it looks fixed and is not.
- **Units must agree within (entity, period, metric)** — across the file and
  against the store. Kotak writes "Rs41.5bn", Emkay "Rs4,150 cr"; a median
  of the two is 2,095.75 of nothing, plausible, and nothing downstream would
  complain (the SILENT_BUGS shape). Money lines are INR cr, volumes `t`,
  per-tonne INR/t, margins `%`, Novelis USD mn — and `tata_steel`'s EBITDA/t
  is `INR/t India` because the stored print is standalone; a bare `INR/t`
  against it is refused, correctly, since consolidated and standalone are
  different measures. The quote keeps the source's own figure, so every
  conversion is auditable.
- **An estimate dated after the print is not a forecast.** Kept and shown as
  `post-print`, excluded from the consensus the print is graded against.
  Including it is the `effective_from` look-ahead: the surprise shrinks
  toward zero because the "estimate" already knew the answer.

Consensus is the **median of each broker's LATEST pre-print estimate** (a
revision replaces, never averages with, the house's earlier number). Beat/miss
follows `METRICS[m].better` — a lower cost/t beats; capex carries no verdict.
"In line" is within 1% (0.2pp on margins), a named constant printed in the
meta-line. Several distinct prints for one metric are FLAGGED with all values
listed, latest shown, none corrected. `1QFY27E`/`2QFY27F`/`FY27E` normalise to
`Q1FY27`/`FY27`; FY sorts after its own Q4.

**Only numbers the source STATES are loaded.** "PAT +6% vs est" gives the
actual, not the estimate: 349/1.06 is arithmetic the broker did not write
down. The seed file (`data/results/staging/2026-09-22_q1fy27_digest_seed.json`,
tracked) carries 9 estimates and 14 prints lifted verbatim from the digests,
which is why the first cross-section reads Shree EBITDA/t 1,024 vs Emkay 1,200
(−14.7%, miss), Dalmia 664 vs KIE 701 (−5.3%, miss), Novelis $516mn vs Kotak
$508mn (+1.6%, beat). The digests end 18-08-2026; **Q2FY27 previews in early
October are the first quarter this tab forecasts LIVE.**

**Feeding it is agent-only, like every extraction here — `/results-ingest`.**
Stage a cited JSON, `results_io.py --load`, then `export_static.py` (the
daily_review rule: a skill that writes a table the page reads outside
`refresh.py` owes the vault copy an export). `refresh.py` runs `--load-all`
each morning so a staged-but-unloaded file lands at 08:00. The exporter
enumerates every sector × roster name (~60 payloads) and its parity selftest
knows the route; `build_frontend.py` checks it. The API server was restarted
for the engine change.

**Known, not fixed:** `observations` holds the steel/aluminium Q1FY27 actuals
three times over (steel_actuals.json was loaded before load_observations grew
its identity check). `periods_for` dedupes on (source, period, metric, quote)
at read time; the duplicate rows are still in the table.

### Analyst views — the PM's conversations, on the Results tab (2026-10-06)

PM: *"capitalize on the view of the analyst of the firm. Since I talk with a
lot of analysts who make previews, can we incorporate their view and buildup
before actual previews, or change if something changes beforehand?"* — then
*"make the analyst and preview analysis in the results tab"*.

**A view is a dated note of a CONVERSATION, never a published estimate, so it
lives in `results_analyst_views` and NEVER in `estimates`.** The street median
the print is graded against must stay what houses actually published. The
table's DDL lives in `results_io.VIEWS_DDL` (created on connect), not
schema.sql. Append-only: a revision is a new row, a withdrawal is a row with
`withdrawn=1`; the latest per (firm, analyst, entity, period, metric) is live.
A view needs a number+unit or a stance (above / in line / below the street),
and a NOT-EMPTY note; the unit guard is the staged file's.

Per metric per quarter the tab shows each live view **against the street**,
against **what the same house then PUBLISHED** (its first pre-print preview
after the call: `followed` within 2% / 0.4pp, lead days), and **at the print**
(closer than the street? stance right?). The "analysts" column is the median of
the numbers (the whisper). The **track record** (all names, recomputed on read,
no table) is per analyst: closer-than-street, mean miss on money lines only (%
and pp do not average), stance hits, follow-through.

**Firm matching goes through `firm_key()`** — "Kotak", "Kotak Institutional
Equities" and "KIE" are one house; a raw string match would read every view as
"never published". Aliases are listed in `FIRM_ALIASES` by name when met,
never guessed. The in-line band now lives once in results_io
(`INLINE_PCT/PP`) and reaches app.html through the payload's `bands`.

Two entry paths: the form on the Results tab (`POST /api/analyst_view`, the
third narrow write route) and chat (`results_io.py --add-view '<json>'`,
stamped `via chat`). `--scorecard` prints the track record. The vault copy
shows views and refuses to save them. **Views do not yet feed the Kelly
edge** — that is the next step, once the track record says whose views to
weight. Compliance was flagged to the PM: pre-publication estimate changes may
be restricted information.

**A consensus-revision edge was tried and REMOVED the same day.** The Yahoo
capture was widened to all 32 book legs so the long-minus-short 90-day EPS
revision gap could feed a "suggested edge" beside the Kelly box. PM, same
day: *"remove the consensus schtick. I think we are trying to ease our way
out. Let's stick with kelly and our conversation about the expectation of
pair returns."* The 16 added names, their stored rows and their entries in the
2026-10-06 staging file were deleted; `SYMS` is back to EMS + IT. **Do not
re-propose a mechanical consensus edge** — the edge is the PM's expectation,
informed by analyst conversations. Two things from the attempt stay because
they are correct on their own: `_usable_eps` refuses **Yahoo's exact-0.0
placeholder** (met on Hindalco's whole FY27/FY28 consensus and HZL's
30/90-days-ago fields — a −100% "revision" or a division by zero otherwise),
and a Results-tab period holding only Yahoo's FY consensus is labelled
`consensus only`, not `calendar only`.

### Concall notes — a Results sub-tab copying the old dashboard's drawer (2026-10-08)

PM: *"create a subtab in the results tab that just copies the concall frontend
from the earlier dashboard that we used"*. The Results tab now has two sub-tabs,
**Estimates vs print** and **Concall notes**, sharing the sector chips and
picker (`RES_SUB`, `.btab`, remembered in sessionStorage; the picker's per-name
count follows the view). The concall pane reads the vault's
`AI Insights/<TICKER>_Concall/Concall - … - Q<n> FY<yy>.md` notes via
`/api/concall?entity=` → `engine.concall_notes`, **read-only, scores nothing** —
the same files `vault_concall.py` already reads for P4, so they are data, not
the old system's methodology.

**The renderer is the old dashboard's `md()` VERBATIM** (`ccMd` in app.html:
markdown-lite, signal-word colouring, `:emoji:` shortcodes, pre-wrap prose, ▸
bullets, GFM tables), with its CSS copied and scoped under `.ccp`. Two additive
departures: every quarter is listed (newest open, the rest folded and
lazy-rendered) where the old drawer showed only the latest, and the shortcode
map gained the codes the corpus uses that the old map lacked
(`:yellow_circle:` ×42, `:hourglass_flowing_sand:` ×31 …, printed raw there).

**Order is the quarter parsed from the FILENAME, never mtime** (OneDrive
rewrites mtimes — build-data.js made the same call). Ticker resolution is the
roster's `nse`, then `engine.CONCALL_DIRS` for the nine it cannot give: IT names
carry no NSE symbol in `entities`, VAML's spec says NEEDS_CONFIRMATION, and
LTIMindtree's folder kept the old `LTIM`. All **216 notes resolve**. A name with
no folder renders "none on file", never an error. The vault copy bakes every
picker name (~3.7MB of markdown); `build_frontend.py` reports an empty read on
the route row but does not raise it (OneDrive signed out is a laptop condition).

**`/concall <company> <quarter>` now runs from this project** (`.claude/skills/
concall/`, same day). PM: either "no concall found" or the full Google Finance
transcript, converted from the audio, analysed normally. `packages/company/
concall_target.py` resolves name → Google symbol + vault folder + quarter +
prior note (23-check selftest). **The Google symbol and the folder are different
keys** (LTM vs LTIM_Concall). **Google carries ONLY each company's latest call**
("Previous reports" never loads), so any other quarter is "no concall found",
with no fallback source. The transcript is read from the page in the built-in
browser, because it loads through Google's session-bound `batchexecute` calls
and is absent from the plain HTML. The method is still the vault's `SKILLS/
EARNINGS CALL TRANSCRIPT ANALYST.md`. The one addition is a `**Source:**`
header line, because a machine transcript of audio is not the filed transcript.

### The preview board — top of Estimates vs print (2026-10-10)

PM: *"make something like this"* (the desk's `OneDrive - PinPOINT/India Q2 FY
27 Results Dashboard.html`) *"Make for IT atleast, and the brokers we have (we
dont have jeferries). ... the ebitda margin, %, qoq growth and yoy growth
should be one sub sub tab instead of 4"*. A sector-level block above the
per-company panel: house pills (All houses · compare, or one house's full
table + two bar charts), and in compare **one tab per P&L line** (Revenue /
EBIT & margin / PAT, + "Operating lines" for anything else) where the source
had ten single-metric buttons. `/api/results_board?sector=&period=` →
`engine.results_board` → `results_io.sector_board`; a separate route so it is
baked once per sector, not once per (sector, name).

**Fed by `packages/results/preview_dashboard.py`** (`--sector IT --exclude
Jefferies --stage`, then `results_io.py --load`, then `export_static.py`).
It writes ordinary cited `estimates` rows, so the board's street is the same
median the per-company panel grades the print against. IT Q2FY27: 690 rows,
7 houses (Kotak, JPM, Nuvama, Nomura, Phillip, Avendus email, MOSL email),
12 of 13 names. **Not loaded, by design:** the dashboard's computed PAT
margins and year-ago margins, prior-quarter actuals, Nomura's EBIT (its own
notes say "computed by us"), other houses' consensus quotes, and eight names
not in the roster (Cyient, Hexaware, Sagility, Firstsource, Indegene, Tata
Tech, Birlasoft, Zensar). **MOSL's TCS `ebitda` IS EBITDA, not EBIT** —
loading it as EBIT would overstate by ~8%; `FIELD_AS` carries the override.
Margin changes are stored in **pp** (unit "pp"), shown as bps. Basis
(consol/standalone/segment) rides in `sources.meta`, never the unit; Wipro
and Tata Elxsi read "mixed basis" because Avendus' email tags them consol /
standalone on a cc-growth-only row.

### The end labels came off every line chart — 2026-09-23

PM: *"in scoring tabs for all sectors, I see you write the company name at the
end of the graphs and draw a small line to show which line graph is which
company. Remove that, it makes the visualization confusing. I can just hover
and see."*

**What was there:** each line's last value carried its name in the right
margin, de-collided down a 13px ladder with a leader line back to the true
value. It was built because five names inside a 1-5 band overlap routinely —
and the cure was worse than the disease. On a tight band EVERY label is
displaced, so the chart ended in a column of names joined by diagonal leaders
to dots they do not sit beside, and the eye has to trace each one.

**Identity was already answered twice over**, which is what made the third
answer the confusing one: the **legend** above each chart pairs every name with
its colour, and the **hover readout** lists every series at the crosshair date
with its key, value and label (verified live: the score chart returns
`2.17 hindalco / 3.29 hindustan_zinc / …`, the price chart the same names in
percent). Neither was touched.

**The end DOT stays.** It marks where a line stops — a fact about the data
rather than a label, and it cannot be mis-attributed.

**`MR` went 116 → 16 and the plot reclaimed ~100px**, about 12% more width on a
929px chart, which is most of what made a flat 1-5 band hard to read.

**One thing had to move with it, and it is the kind that goes unnoticed:** the
x-axis ticks were all `text-anchor="middle"`, safe only while MR held a 116px
gutter. At MR 16 a centred `23 Sep` on the newest tick overhangs the svg and
clips to `23 Se` — and a truncated axis label just reads as a shorter month,
so nothing would raise. Edge ticks now anchor `end`/`start`; checked
positionally rather than by eye (rightmost text ends at 914 of 929, zero
elements overflowing).

Applies to all four `lineChart()` consumers — score, price, the cement ask
panel and the sector price chart — because it is one function. Verified across
non_ferrous / steel / cement / mining / ems: **0 `.vend` elements, dots
preserved, legends intact.** The dead `.vend` CSS rule is deleted too, not left
behind.

### The economics chart plots ₹/tonne, not the score — 2026-09-23

PM, after asking why SAIL's economics line looked like everyone else's despite
carrying the group's highest coking-coal salience: *"keep the scores as is, but
in the economics graph, give raw ebitda/t. Scores make no sense to me."*

**The score is untouched.** It is still computed, still persisted, still what
the table, the composite and the backtest read. Only the Pair tab's top chart
changed, and only on the economics pillar.

**WHY THE SCORE WAS THE WRONG PICTURE HERE, measured before changing anything.**
The hill curve anchors 5% of EBITDA at 4.0, and on a strong tape the bridged
names sit far past it — the four steel mills ran 1.6x to 5.0x the anchor, so a
**3.09x spread in the underlying (8.17% -> 25.21% of EBITDA) compressed into
0.485 of a 4.00-point scale.** Worse, it **inverted the ranking**: over the
past month SAIL had the largest raw improvement (+26.45pp against Tata's
+10.46pp) and the *smallest* score gain (+2.058 vs Jindal's +2.694), because it
hit the ceiling first, and the cross-sectional spread NARROWED 0.920 -> 0.485
while the raw numbers were fanning out. The counterfactual is the cleanest
statement of it: **deleting the coking coal line from SAIL's bridge entirely
moves its score by 0.028 points** while costing it 3.70% of EBITDA. Not a bug —
invariant 4's flat tail doing exactly what it is specified to do — but it makes
the chart say the opposite of the data in precisely the weeks that matter.

₹/t has no ceiling and separates them: **SAIL +2,515/t against the pack's
+1,394 to +1,486.**

**Plumbing.** `bridge.py` already computed `d_ebitda_per_t` (with `_primary()`
handling SAIL's co-product basis — 16.64mt, not one 8.32mt leg). `run_scores`
now PERSISTS it; `tape.py` exposes `ebitda_per_t` per point and **derives every
point from `d_ebitda_cr` and today's spec tonnage rather than mixing the newly
stored value with derived history** — 174 of 175 stored dates predate the
persist, and two denominators inside one line is the numbers-right-basis-wrong
shape this repo keeps meeting. Stored and derived agree to <0.01% (the gap is
`d_ebitda_cr` being rounded to 1dp before storage). A WITHHELD point stays a
hole, exactly as on the score chart — Coal India's line correctly stops where
its TTM offtake went stale.

**Two things that had to move with it, neither obvious:**

- **Divergence markers are still computed on the SCORE.** `DIV_S = 0.25` is on
  the 1-5 scale; run against ₹/t every session clears a threshold meant to be
  rare and the chart buries itself in triangles. The marker is re-anchored to
  the plotted series' value so it still sits on the visible line.
- **The axis fits the data on ₹/t and stays FIXED at 1-5 for a score.** A score
  chart that rescaled to its own range would make a quiet week look violent.
  Zero is always on the ₹/t axis because the sign is the whole point.

**AND ONE REAL BUG, caught by cross-checking rather than by looking.** The first
version chose per-tonne mode PER ENTITY, falling back to the score when a name
had no ₹/t. `apl_apollo` has **0 of 174** per-tonne points — its economics is a
**spread z-score** (`detail.basis: spread_z`, the HRC-tube spread), with no
tonnage anywhere — so it fell through and drew its 1-5 score on the rupee axis,
hovering as **"+2/t"**. A score rendered as a rupee figure, plausible and
wrong, on a chart nobody would re-check. The mode is now decided ONCE per
chart, and a name with no ₹/t is dropped and NAMED underneath rather than
silently converted.

Verified across every sector x every pillar: the four bridged sectors switch to
₹/t, EMS (which withholds economics) falls back cleanly to the score, and
valuation / mood / guidance / composite are untouched everywhere.

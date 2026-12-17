---
name: trade
description: Change a stock's position on the AlphaLab portfolio page by changing its scores - "/trade TCS +1" adds 1% of NAV to TCS and holds every other position, by moving the sentiment / EXP_CONSENSUS_GAP factors and, when the step needs it, the sector score (which sets the sector's net). Use when the PM types /trade, or asks to add / cut / size a stock "on the portfolio page" or "in AlphaLab" by a % of NAV.
---

# /trade

The portfolio page builds positions from AlphaLab's saved scores (guide
`reference/shared/construction.md`). This skill solves the inverse: which
scores make the page show the trade. `packages/alphalab/trade.py` rebuilds
the page and does the arithmetic (selftest 91 checks); the agent reads and
writes AlphaLab. The rules are guide **1.41.0**: a later version goes through
the guide check below before anything is saved.

**1.35.0 -> 1.41.0 changed two rules, re-coded in trade.py on 2026-12-17** (the
16-Dec nightly sync stopped on them and saved nothing; PM: "Update trade.py"):
- the funding gap is **0.7**, was 0.8;
- the portfolio net cap is **heavy side down**: over 10% |net| / gross, only the
  heavy side of the same-leaning sectors is cut and the cut stays in cash. It
  used to scale those sectors' nets and keep the gross.
The latest saved state (16-Dec) rebuilds to the same positions under both
rule sets: no sector is in a funding case and the book is at 2.86% net.

**A new guide version is accepted unless it drastically changes the process**
(PM, 2026-12-16). Run `python packages/alphalab/trade.py --check-guide <the saved
alphalab_guide response>`. Exit 0: the rules this skill rests on are word for word
the same, the version is accepted, carry on. Exit 2: it prints what changed in
them. Read it and decide:
- **Accept** (`--accept-guide <file>`) when trade.py would still build the same
  positions and save the same way: rewording, examples, clarifications, new
  optional settings whose defaults change nothing, new fields or limits that do
  not touch these cells. Say in the report what changed.
- **Stop, save nothing** when how scores become positions changed: the 3.3 / 2.8
  lines, the funding gap, base weights, the net bands or steps, the valuation
  gate, the 10% net cap, the score formula, how a saved value carries forward, or
  what `alphalab_save_scores` needs. Quote the change. Also stop if it is unclear:
  the check after a save cannot catch this, because it rebuilds the page with the
  same rules.

## The PM's rules (2026-12-04)

- **Units are absolute % of NAV.** `TCS +1` = TCS's exposure +1% of NAV.
  Sign is exposure: `PWGR -0.5` = a bigger PWGR short; `TCS -1` = a smaller
  TCS long. A neutral name: `+` opens a long, `-` a short.
- **Every other position keeps its % of NAV.** The sector's gross grows or
  shrinks by the trade, and **the PM sets that gross by hand on the page**.
  `trade.py` prints the new sector gross, the Pf Gross and the FIXED shares.
- **Levers: the sector's sentiment factor and EXP_CONSENSUS_GAP only**, values
  in 1..5. Sentiment is FLOW_PM_SENTIMENT in most sectors and
  FLOW_CEM_SENTIMENT on cement. NON_FERROUS has no sentiment factor, so it
  moves on the consensus gap alone. `trade.py` finds them from the weights
  (`lever_codes`). Nothing else on the stock side is touched.
- **The sector net moves automatically** through the sector factors: the
  non-valuation factors by equal points. SECTOR_VALUATION moves only when the
  valuation gate would block the new net.
- **Round to the nearest step.** A sector's net is only 0 / ±10 / ±20, so
  holding every other position fixes the sizes the traded name can take. A
  net-0 IT largecap allows TCS +0 or +1.59 (not +1). Anything closer to the
  current net rounds to nothing, and the skill says so rather than saving.

The solver may move the traded name's SIBLINGS on its own side. Only the
ratios inside a side set the sizes, so when TCS is at 5 on both levers, the
same sizes come from lowering LTM and TECHM. Their % of NAV still does not
move, and the report proves it ("largest move on any OTHER name").

## Steps

1. `alphalab_guide` (check the version; every write needs `skill_version`).
   Resolve the stock to its sector with `alphalab_get_sectors`
   (`include_members`) if the token is unclear.
2. **Read every active sector**, today's date, two calls each, and save each
   response under `data/alphalab/trade/<date>/state/`. Keep the JSON shape
   as returned and copy every number exactly; the `reason` texts may be left
   out (the script never reads them):
   - `<CODE>__company.json`: `alphalab_get_scores(sector, start=end=<date>,
     dates=[<date>], intervals=false, factors=[<that sector's levers>],
     include=["cells","totals"])`. The levers are the weighted
     `FLOW_*SENTIMENT` code plus `EXP_CONSENSUS_GAP`, plus `CAT_EVENT_DRIVEN`
     where the sector weights it (the fallback lever, below); asking for a
     factor the sector lacks returns "Unknown factor". `dates` must be given:
     `intervals=false` with no `dates` returns nothing.
   - `<CODE>__sector.json`: the same with `basis="SECTOR"` and no factors.
   All seven are needed: the portfolio's 10% net cap uses every sector's net.
3. **Check the rebuild first:**
   `python packages/alphalab/trade.py --state data/alphalab/trade/<date>/state --positions`
   and compare a few names with the page (or the PM's screenshot). The
   sector gross comes from `data/alphalab/trade/capital.json` (equal shares
   when absent). If the page's gross was set differently, ask the PM for it
   and record it with `--set-capital` before solving.
4. **Solve:** `python packages/alphalab/trade.py --state <folder> --trade TCS 1
   [--reason "<the PM's own words>"]`. Show the PM the report as it prints:
   - the step it rounded to;
   - the score and sector-factor changes;
   - the sector gross to set;
   - every position that moves;
   - the net/gross check.
   Read the WARNING lines aloud:
   - below the 5% min trade: the page will not trade it;
   - over the portfolio net cap: AlphaLab would cut the heavy side of the
     same-leaning sectors and leave the cut in cash.
   A refusal (levers at their limits, a funding or flat sector) is the
   answer; never work around it with other factors.
5. **Save only on the PM's yes**, from `data/alphalab/trade/<date>/plan_<TOKEN>.json`:
   `company_cells` → `alphalab_save_scores(sector, cells, skill_version)`;
   `sector_cells` → a second call with `basis="SECTOR"`. Reasons are saved
   BLANK unless the PM gives their own words (PM 2026-12-04: "leave the reason
   blank"). Never write tool text ("/trade", "fit") or an invented rationale:
   these values are chosen to produce a size, not researched. `reason: ""`
   clears an old reason; leaving the key out keeps it. Save on today only, which leaves history untouched.
6. **Verify:** re-read both responses into the state folder (overwrite) and
   run `--positions`. The traded name must show the planned size and every
   other name must be unchanged. A final score that differs from the plan's
   at the 4th decimal is the page's rounding; more than that, report it.
7. Tell the PM the gross to set (Pf Gross, sector shares; whole-number FIXED
   shares cannot hit it exactly, and the report says by how much). Once they
   have set it, record it: `--set-capital "IT LARGECAP=15.873"`.

## The whole book at once: `--book <snapshot date>`

Use when the PM asks to put the book (an IMS snapshot) on the page, or to
"score all stocks in the book". Chaining single trades does NOT do this: each
trade has about five possible sizes and the next trade in the same sector undoes
the last. On the 3-Dec book that missed by 0.49% of NAV on average at 100% gross.
`--book` fits every sector at once instead:
- the sector's net is the nearest step to the book's own net. A tie keeps the
  page's current net;
- the sector's gross is the book's;
- inside each side the scores are solved for the book's ratios, so only the
  net's rounding is left (3-Dec: mean miss 0.06, worst 0.29).

A page name not in the book is sized to 0, into the neutral zone. A book
name may change side here.

    python packages/alphalab/trade.py --state <folder> --book 2026-12-03

- **No trades, no change (PM, 2026-12-16: "you dont change scores if that sector
  has no trades").** A sector whose LOTS match the snapshot its page was last
  verified against keeps its scores and is printed as NO TRADES, with its miss
  against the book. A price move, a rollover or an option is not a trade; a flip,
  a resize, an entry or an exit is. The baselines are in
  `data/alphalab/trade/synced.json`, written only by a passing `--verify-book`,
  so a missed night or a refused sector is caught the next time. No baseline =
  fitted. `--refit CEMENT` fits a named
  sector anyway and `--all` fits every one (the PM's word only). A held
  sector can drift from the book on its own when its WEIGHTS change,
  which can push a name just across the 3.3 or 2.8 line; report it, never fix it unasked.
- **Inputs.** It reads `book_positions` for that date. Options are left out,
  because their MV is premium, not exposure; the report lists them. IMS
  tokens that differ from AlphaLab's go through `ALIASES` (JINDA, KPITT, COFOR,
  KAYNE). A book leg not on the page refuses the whole fit.
- **The events fallback (PM, 2026-12-04: "Change other factors").** When
  sentiment and consensus cannot take a leg to the book's side, that leg ALSO
  moves `CAT_EVENT_DRIVEN`, only after both levers are at their limit, and no
  other leg's events cell moves. The report prints a NOTE per such leg.
  3-Dec: the book is short Tata, and its levers bottom at a 3.14 final score
  against the 2.8 short line. The fit puts consensus 4 -> 1 and events
  5 -> 2.84, which gives a final score of 2.71 and a 1.39 short against the
  book's 1.34.
- **NON_FERROUS ratios (PM, 2026-12-10: "Yes, allow it").** NON_FERROUS has no
  sentiment factor, and its consensus gap alone could not give the book's long-side
  ratio (HZ at 5, HNDL at 1), so every fit refused it. For sectors in
  `RATIO_EVENTS` (NON_FERROUS only), a side whose ratios the levers cannot
  reach may also move `CAT_EVENT_DRIVEN`. The consensus gap is still spent first,
  and a NOTE names each leg whose events cell moved. 9-Dec book: HNDL events
  4 -> 3.25; a mean miss of 0.05 over all seven sectors. Other sectors are unchanged.
- **Refusals.** A sector that still cannot be reached is REFUSED and left as it
  is; the other sectors still fit. Say so. Never go past the events fallback
  into other factors without the PM's word.
- **Saving.** On the PM's yes, save `plan_BOOK_<date>.json` sector by sector,
  as in step 5: company cells, then sector cells with basis SECTOR. Then verify
  (step 6) and give the PM the FIXED sector shares the report prints.

## The nightly sync: `book-to-alphalab` (PM, 2026-12-10)

PM: *"make a schedule, such that the scores in alphalabs reflect the positions
on the actual book ... follow that logic, but for all companies and sectors"*.
The Claude Desktop task **`book-to-alphalab`** runs `--book` for TODAY's
snapshot at 23:00 on weekdays, after `daily-review-book` (21:00) has loaded
it, and SAVES without asking: the PM's request is the standing yes for this
task only. The procedure lives in the task's prompt and follows steps 1-2,
`--book`, step 5 and step 6 above, plus:
- **No snapshot for today: nothing is read or saved.** An older snapshot is
  never fitted under today's date.
- **A new guide version goes through `--check-guide`** (see the top) and is
  accepted unless it drastically changes the process. If it does, nothing is saved.
- **Reasons are always `""`** (PM, same day: *"dont put any reason
  anywhere"*). The run never passes `--reason`.
- A whole-book refusal (a book leg not on the page) saves nothing. A refused
  sector is left as it is and named. Only the `--book` levers move: sentiment,
  consensus gap, the events fallback, and the sector factors.
- **The proof is `--verify-book`.** `--book` writes `expect_BOOK_<snap>.json`
  beside the plan: the page it expects, % NAV at 100% gross, for every name in
  every fitted sector. After the save, the run re-reads the 14 responses into
  `state_after/` and runs:

      python packages/alphalab/trade.py --state <date>/state_after --verify-book <snap> --plan <date>/plan_BOOK_<snap>.json

  It fails when a saved cell does not read back, or when a fitted name lands
  more than 0.05% of NAV (at 100% gross) off the fit's expectation. The miss
  against the BOOK is printed and never gated, because it is the sector
  net's rounding to a step.
- **Sectors with no trades since the last sync are left alone** (see above), so
  most nights save one or two sectors or none. Run step 6 even when the plan is
  empty: the passing verify is what moves the baselines forward.
- **Gross is still the PM's.** Scores set ratios and nets. The FIXED sector
  shares the report prints are set by hand on the page, so the run reports
  them and records nothing in `capital.json`.

## Not handled (refuse, say why)

- A sector that is flat or in a funding case today.
- A single trade that would flip a name across sides (cut it to zero first; `--book` can flip).
- Shortability and borrow caps: the scores cannot show them. A short that the
  page does not show may be not shortable on the date.

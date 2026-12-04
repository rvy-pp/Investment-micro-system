---
name: trade
description: Change a stock's position on the AlphaLab portfolio page by changing its scores - "/trade TCS +1" adds 1% of NAV to TCS and holds every other position, by moving the sentiment / EXP_CONSENSUS_GAP factors and, when the step needs it, the sector score (which sets the sector's net). Use when the PM types /trade, or asks to add / cut / size a stock "on the portfolio page" or "in AlphaLab" by a % of NAV.
---

# /trade

The portfolio page builds positions from AlphaLab's saved scores (guide
`reference/shared/construction.md`). This skill solves the inverse: which
scores make the page show the trade. `packages/alphalab/trade.py` rebuilds
the page and does the arithmetic (selftest 61 checks); the agent reads and
writes AlphaLab. The rules are guide **1.27.0**: if `alphalab_guide` reports
another version, re-read `construction.md` and check `trade.py`'s rules still
match before saving anything.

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
     `FLOW_*SENTIMENT` code plus `EXP_CONSENSUS_GAP`; asking for a factor the
     sector lacks returns "Unknown factor". `dates` must be given:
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
   --reason "<the PM's words>"`. Show the PM the report as it prints:
   - the step it rounded to;
   - the score and sector-factor changes;
   - the sector gross to set;
   - every position that moves;
   - the net/gross check.
   Read the WARNING lines aloud:
   - below the 5% min trade: the page will not trade it;
   - over the portfolio net cap: AlphaLab would scale other sectors.
   A refusal (levers at their limits, a funding or flat sector) is the
   answer; never work around it with other factors.
5. **Save only on the PM's yes**, from `data/alphalab/trade/<date>/plan_<TOKEN>.json`:
   `company_cells` → `alphalab_save_scores(sector, cells, skill_version)`;
   `sector_cells` → a second call with `basis="SECTOR"`. Every cell carries
   the reason. Save on today only, which leaves history untouched.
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

- **Inputs.** It reads `book_positions` for that date. Options are left out,
  because their MV is premium, not exposure; the report lists them. IMS
  tokens that differ from AlphaLab's go through `ALIASES` (JINDA, KPITT, COFOR,
  KAYNE). A book leg not on the page refuses the whole fit.
- **Refusals.** A sector the levers cannot reach is REFUSED and left as it is;
  the other sectors still fit. On 3-Dec, FERROUS_MINING was refused: the book is
  short Tata, and Tata's sentiment and consensus bottom out at a 3.14 final
  score, above the 2.8 short line. Say so. Never reach it through other
  factors without the PM's word.
- **Saving.** On the PM's yes, save `plan_BOOK_<date>.json` sector by sector,
  as in step 5: company cells, then sector cells with basis SECTOR. Then verify
  (step 6) and give the PM the FIXED sector shares the report prints.

## Not handled (refuse, say why)

- A sector that is flat or in a funding case today.
- A single trade that would flip a name across sides (cut it to zero first; `--book` can flip).
- Shortability and borrow caps: the scores cannot show them. A short that the
  page does not show may be not shortable on the date.

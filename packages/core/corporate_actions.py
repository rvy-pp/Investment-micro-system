"""The ONE hand-verified list of confirmed corporate actions.

WHY THIS FILE EXISTS. Two places needed to know "is this 15% step a corporate
action or a real market move", and they answered it differently:

  api/tape.py       kept a hand-verified allow-list, CONFIRMED_ACTIONS, and drew
                    THROUGH anything not on it. Its own comment says why: "Add to
                    this list only when the action is verified against a filing.
                    A wrong entry here silently deletes a real return from the
                    chart."
  score/valuation.py truncated the history at ANY single-session move >= 15%, with
                    no allow-list at all.

So the pair chart drew through the 2024 election selloff while the valuation
pillar cut its history at it. Same data, same question, opposite answers, and only
one of them was written down as a decision.

WHAT IT COST, measured 2026-08-25 across the nine scored names. `basis` is the
days of history the z-score was actually computed over, against a spec that says
`lookback_days: 1260`:

    vedanta            84d   from 2026-04-30  -65%   <- REAL, the demerger
    nalco             556d   from 2024-06-04  -19%   <- election result
    hindustan_zinc    566d   from 2024-05-21  +26%   <- real market move
    sail              511d   from 2024-06-04  -20%   <- election result
    jindal_steel      916d   from 2022-05-23  -17%   <- steel export duty
    jsw_steel       1,448d   from 2020-03-23  -18%   <- COVID crash
    hindalco        1,585d   from 2020-04-07  +17%   <- COVID recovery
    tata_steel      1,767d   (no cut)
    apl_apollo         n/a   (own peer group)

Only the first is a corporate action. CLAUDE.md already recorded this conclusion
for the aluminium names — "all of them are real market moves — the COVID crash,
the 2024 election result, the failed VEDL delisting" — and tape.py already acted
on it. valuation.py had not, so five names' valuation z was measured against a
window that a real selloff had truncated, three of them to under two years.

THE STEEL ONES ARE IDENTIFIED, not guessed:
  2022-05-21  India imposed a 15% steel export duty. It hit every steel name;
              jindal_steel -17.4% and jindal_stainless -18.1% on 23-May.
  2024-06-04  General election result; a broad PSU selloff. sail -20.0%,
              nalco -19%.
  2020-03-23  COVID crash, and 2020-04-07 the bounce off it.

ADD TO THIS LIST ONLY WHEN THE ACTION IS VERIFIED AGAINST A FILING. A wrong entry
deletes a real return from a chart and a real observation from a valuation
history, in both cases silently. An entry that is MISSING is the safe failure: the
series is drawn through and the step shows up as a move, which a reader can see.

CANDIDATES DELIBERATELY NOT ADDED, because they are not verified:
  jindal_stainless 2015-11-19  -60.9%. Almost certainly the JSL restructuring,
      and the magnitude is right for a demerger rather than a market move — but
      it has not been checked against a filing. Anything regressing JSL across
      2015-16 is comparing two different companies; that warning lives in
      specs/sectors/steel.yaml known_discontinuities instead of here.
  tech_mahindra 2026-08-27  -49.6%. NOT a corporate action on that date. The
      real event is a 1:1 bonus. NSE's corporate-actions record reads
      "Bonus 1:1", ex and record date 30-Nov-2026; NSE's own 27-Aug close was
      1,585.0 (`deliveries`), +0.9% on the day. Yahoo
      split-adjusted the whole history, and the 3mo refresh rewrote only
      27-Aug onward. Fixed by re-fetching (yahoo_prices REBASE_PROBE,
      SILENT_BUGS 18). SPLITS AND BONUSES NEVER BELONG HERE: Yahoo adjusts
      them, so the re-served series has no step to allow-list. This list is
      for what Yahoo leaves unadjusted: demergers.
"""

from __future__ import annotations

# entity_id -> {date: reason}. `date` is the first session on the NEW basis.
CONFIRMED_ACTIONS: dict[str, dict[str, str]] = {
    "vedanta": {
        "2026-04-30": "1:1 demerger of four entities, record date 1 May 2026",
    },
}


def confirmed_cut(entity_id: str, rows, jump: float = 0.15):
    """Latest CONFIRMED action in `rows`, or (None, None).

    `rows` is [(date, close)] ascending. Returns (date, pct_move) for the most
    recent step that is BOTH >= `jump` and on the allow-list, so an unverified
    jump is drawn through rather than truncating the series.

    Deliberately NOT "the latest jump": that is the behaviour this module exists
    to replace. Compare `adapters/check_corporate_actions.py`, which reports
    EVERY jump — that is a detection tool whose whole point is to surface
    candidates for a human, and it prints a note saying so.
    """
    known = CONFIRMED_ACTIONS.get(entity_id) or {}
    if not known:
        return None, None
    for (d0, c0), (d1, c1) in zip(reversed(rows[:-1]), reversed(rows[1:])):
        if c0 and abs(c1 / c0 - 1) >= jump and d1 in known:
            return d1, (c1 / c0 - 1) * 100
    return None, None


# ------------------------------------------------------------- share actions
# Bonuses and splits: the share count multiplies by `factor` on `ex` and every
# per-share number divides by it. They are NOT CONFIRMED_ACTIONS (the
# tech_mahindra note above says why): Yahoo split-adjusts the PRICE history,
# and yahoo_prices.load re-fetches it whole when it does (SILENT_BUGS 18), so
# `prices` needs nothing. What Yahoo does NOT re-base on the same day is its
# CONSENSUS, and the case files are typed by hand.
#
# Measured on Tech Mahindra's 1:1 bonus (ex 30-Nov-2026), in the 30-Nov
# capture: eps_ttm 31.11 against 62.22 on 27-Nov, re-based; FY28 eps 89.13
# against 89.21, NOT re-based. One capture, two bases. The case brief read
# P/E 10.2x against a sector median of 18.8x and priced the bonus as juice:
# bear +81.9% / base +104.0% / bull +128.9%, where the 27-Nov run on one
# basis read -9.1% / +1.9% / +14.3%. Nothing raised; the brief has no idea
# what a share is.
#
# REGISTER AN ACTION ONLY ONCE `prices` IS ON THE NEW BASIS. Every reader
# takes a registered action to mean "the store's closes already reflect it"
# and moves the consensus onto the same basis; registered early, it would
# halve the EPS under an unadjusted price. A missing entry is the loud
# failure (a halved P/E, a doubled juice), a wrong one the silent kind.
#
# entity_id -> [(ex date, factor, what)], verified against the exchange.
SHARE_ACTIONS: dict[str, list[tuple[str, float, str]]] = {
    # NSE corporate actions: "Bonus 1:1", ex and record date 30-Nov-2026
    # (shares trade 2-Dec). Store re-based 30-Nov morning (SILENT_BUGS 18).
    "tech_mahindra": [("2026-11-30", 2.0, "1:1 bonus")],
}

YAHOO_PER_SHARE = ("eps", "eps_ttm", "eps_7d_ago", "eps_30d_ago", "eps_60d_ago", "eps_90d_ago")  # unit INR/sh


def share_actions(entity_id: str) -> list[tuple[str, float, str]]:
    return list(SHARE_ACTIONS.get(entity_id) or [])


def yahoo_basis(conn, entity_id: str, as_of: str, period: str, metric: str, value):
    """(value on the price store's basis, note or None) for one consensus_yahoo
    row. The note names the raw figure, the factor and why; every reader that
    divides one carries it, so a mixed capture is flagged, never smoothed.

    Per registered action (ex, f):
      captured BEFORE ex  -> the old basis by date: divide by f.
      captured ON/AFTER   -> Yahoo may lag, and re-bases field by field (see
                             above). Compare with the same (period, metric) in
                             the last capture before ex: a ratio above
                             1/sqrt(f) is still the old basis (a 29% revision
                             in one capture would be misread; nothing that size
                             has been seen); at or below it, already re-based.
                             With no pre-ex capture to compare, it is taken as
                             reported and the note says the basis is unknown.
    """
    acts = SHARE_ACTIONS.get(entity_id)
    if not acts or metric not in YAHOO_PER_SHARE or not isinstance(value, (int, float)) or value <= 0:
        return value, None
    v, why = float(value), []
    for ex, f, what in acts:
        if as_of < ex:
            v /= f
            why.append(f"captured {as_of}, before the {ex} ex-date: /{f:g} ({what})")
            continue
        ref = conn.execute(
            "SELECT value_num FROM estimates WHERE entity_id=? AND broker='consensus_yahoo' AND period=? "
            "AND metric=? AND as_of<? AND value_num>0 ORDER BY as_of DESC LIMIT 1",
            (entity_id, period, metric, ex)).fetchone()
        if ref is None:
            why.append(f"captured {as_of}, after the {ex} ex-date, no earlier capture to compare: "
                       f"taken as reported, basis UNKNOWN ({what})")
        elif value / ref[0] > f ** -0.5:
            v /= f
            why.append(f"captured {as_of}, after the {ex} ex-date, still on the old basis "
                       f"({value:g} against {ref[0]:g} before it): /{f:g} ({what})")
    if not why:
        return value, None
    return v, {"period": period, "metric": metric, "as_of": as_of, "raw": value,
               "used": round(v, 4), "why": "; ".join(why)}


def share_factor_since(entity_id: str, applied_then: list[str] | None) -> float:
    """Per-share numbers stored by a run that had applied the actions in
    `applied_then` (their ex dates; None = a run from before this existed)
    are on today's basis once divided by this. For the orchestrator's
    day-to-day comparison: yesterday's targets and consensus, on the old
    basis, must not read as a re-strike or a -50% revision."""
    done = set(applied_then or [])
    k = 1.0
    for ex, f, _ in SHARE_ACTIONS.get(entity_id) or []:
        if ex not in done:
            k *= f
    return k


def _selftest() -> None:
    import sqlite3
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE estimates (entity_id, broker, as_of, period, metric, value_num)")
    rows = [("2026-11-27", "FY28", "eps", 89.21), ("2026-11-27", "TTM", "eps_ttm", 62.22),
            ("2026-11-30", "FY28", "eps", 89.13), ("2026-11-30", "TTM", "eps_ttm", 31.11),
            ("2026-12-02", "FY28", "eps", 44.60)]
    c.executemany("INSERT INTO estimates VALUES ('tech_mahindra','consensus_yahoo',?,?,?,?)", rows)
    ok = 0
    v, n = yahoo_basis(c, "tech_mahindra", "2026-11-27", "FY28", "eps", 89.21)      # before ex: by date
    assert abs(v - 44.605) < 1e-9 and "before" in n["why"]; ok += 1
    v, n = yahoo_basis(c, "tech_mahindra", "2026-11-30", "FY28", "eps", 89.13)      # after ex, not re-based
    assert abs(v - 44.565) < 1e-9 and "still on the old basis" in n["why"]; ok += 1
    # acceptance: Yahoo re-based TTM in the same capture, and FY28 two days later
    assert yahoo_basis(c, "tech_mahindra", "2026-11-30", "TTM", "eps_ttm", 31.11) == (31.11, None); ok += 1
    assert yahoo_basis(c, "tech_mahindra", "2026-12-02", "FY28", "eps", 44.60) == (44.60, None); ok += 1
    # a count, an unregistered name, Yahoo's 0.0 placeholder: untouched
    assert yahoo_basis(c, "tech_mahindra", "2026-11-27", "FY28", "n_analysts", 37.0) == (37.0, None); ok += 1
    assert yahoo_basis(c, "infosys", "2026-11-27", "FY28", "eps", 70.0) == (70.0, None); ok += 1
    assert yahoo_basis(c, "tech_mahindra", "2026-11-27", "FY28", "eps", 0.0) == (0.0, None); ok += 1
    v, n = yahoo_basis(c, "tech_mahindra", "2026-12-02", "FY29", "eps", 50.0)       # nothing to compare
    assert v == 50.0 and "UNKNOWN" in n["why"]; ok += 1
    assert share_factor_since("tech_mahindra", None) == 2.0; ok += 1
    assert share_factor_since("tech_mahindra", ["2026-11-30"]) == 1.0; ok += 1
    assert share_factor_since("infosys", None) == 1.0; ok += 1
    print(f"corporate_actions selftest: {ok} checks passed")


if __name__ == "__main__":
    _selftest()

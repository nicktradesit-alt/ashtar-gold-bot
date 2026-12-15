# Implementation Plan: Raise the backtest profit rate (research)

Source spec: none. Built from `reports/refinement_log.md` (cycles 1 and 2), `reports/missed_trades_summary.md`, `reports/adaptive_grid_summary.md`, `reports/ema_tf_compare_summary.md` and one throwaway diagnostic run on the current default (see "Evidence"). Process: addyosmani/agent-skills `planning-and-task-breakdown` (read-only planning, dependency graph, vertical slices, tasks with acceptance criteria and verification, checkpoints, risks, open questions). This file is separate from `tasks/plan.md`, which still holds the unfinished GatesFX demo plan and is not touched.

Drafted 2026-11-29, 10:50 PM EST (America/New_York). Backtest research only: nothing here arms the bot, touches `BROKER_TRANSMISSION_ENABLED` or contacts a broker. Every number below is a backtest on real Dukascopy XAUUSD bid/ask, Nov 9 2025 - Nov 8 2026, $2,000 start, `stop_out` accounting, with the assumptions in `reports/refinement_log.md`; `$7` is an assumed round-turn commission per lot. None of it is a forecast or a performance claim.

## Overview

"Profit rate" here means two measurable things, both after costs and under `stop_out` accounting: **average R per trade after cost** and **profit per calendar month after $7/lot** (median month, worst month, % of profitable months). The current default is close to break-even on these (see Evidence), so the plan is ordered to answer first whether the measured edge is real, then which structural change could widen it, and only then to try changes.

Two lessons from cycles 1 and 2 shape everything:
1. Filters layered on top of the entry rule have not helped. The remaining ideas must change structure (exits, regime, session, trade selection by cost) or the test bed (fill realism, more history), not add another skip rule.
2. One year of data and a $2,000 account with a 0.01 minimum lot make dollar results path-dependent. Decisions use R-based metrics, several start dates and out-of-sample periods, with dollars as a secondary check.

## Evidence (what the current numbers say)

Current default (`stop_out`, near 0.15, release skip 0/+15 min): 423 trades (35.3/month), WR 66.9%, +$813, +$528 after $7/lot, DD 17.7%, PF 1.12, avg R 0.076; 11-month median month +$119 (no commission) and +$26 after $7/lot (`reports/refinement_log.md`, cycle 2 addendum). The previous default's median month was -$32 after $7/lot.

Throwaway diagnostic on the default with $7/lot (404 trades, avg R 0.073, total +29.4 R, +$528; reproduced and confirmed by Task P1, `reports/profit_rate_log.md` entry 1):

| Fact | Value | Why it matters |
|---|---|---|
| Average win / average loss | +0.62 R / -1.02 R, WR 66.6% | Break-even WR is about 62%, so the margin is about 4 points of win rate |
| Exits | target 226 (+0.55 R avg), target gap 43 (+0.99 R), stop 101, **entry-bar stop 32**, stop gap 1 | Entry-bar stop-outs are 8% of trades and about -32 R, more than the whole net edge of +29 R |
| Holding time | median 2 bars (30 min), 90th percentile about 13 bars | A time stop is cheap to test and the targets are mostly hit fast |
| Side | buy +0.061 R (205), sell +0.085 R (199) | No side edge |
| Counter-trend half size | +0.117 R (151) vs trend-agreeing +0.046 R (253) | The edge looks like mean reversion, not trend continuation |
| Entry hour (UTC) | 12-17: +0.124 R (176 trades, +21.9 R); 07-12: +0.060 (47); 00-07: +0.055 (103); 17-24: -0.013 (78) | Most of the net R comes from one session; small samples, so only a hypothesis |
| Skipped | 1,509 EMA-blocked touches, 240 min-lot skips | The 0.01 minimum lot is a real constraint at $2,000 |

Earlier findings that constrain the plan (do not re-run these):
- Reversal-within-the-bar entries (bar closes back inside the band) are the best entries (avg R +0.246 vs -0.005 for bars closing beyond the band). A close-confirmation rule would remove them (`missed_trades_summary.md` section 1e).
- Near-touch fills at band +/- 0.15 x ATR are resting limit orders; they are optimistic against live (queue position, partial moves, spread widening). The `stop_out` rule fixed the stop side of this, not the fill side.
- Cycle 1: breakeven, trailing stops, partial TP, ATR stop multiples 1.5-2.5, target scale and volatility sizing did not pass on `stop_out`. Cycle 2: prior-range, ATR-spike, cooldown and gap filters did not pass; the release skip was adopted by the user's decision, not by the rule. A +0.5%/+1% risk bonus on strong 1h setups did not help (those trades had negative average R).
- Adaptive grid: 2h bias, volatility regimes based on ATR percentile, NY-open skips and risk progression were not adopted.

## Architecture decisions

- **Gate before ideas.** Phase 0 builds the test bed (diagnostics, realistic fills, three more years of data, walk-forward harness). No strategy change is adopted on the one-year sample alone, because the defaults were already tuned on it across many grids.
- **Frozen reference.** The reference for every comparison is the default at the commit when Phase 0 ends (`REFERENCE_DEFAULT`). Variants are options that are off by default until the adoption rule is met.
- **Primary metric is R after cost**, secondary is dollars at $2,000, and dollars at $20,000 are used to see past the minimum-lot effect.
- **One hypothesis per task**, each an off-by-default option with tests, a results JSON and an entry in `reports/profit_rate_log.md` (created in Task P1).
- **No new live-path code.** Everything lands in `historical_backtest.py`, `reports/` and `scripts/`.

## Adoption rule (applies to every hypothesis task unless the task says otherwise)

A change becomes a default only if, on `stop_out` with the Phase 0 fill-realism settings and $7/lot:
1. **In-sample (Nov 2025 - Nov 2026):** average R after cost and profit after $7/lot beat the reference; DD <= 27%; H2 not worse than the reference; total R is higher on at least 6 of the 7 start dates; no halt.
2. **Out-of-sample (the three prior years, never used to choose parameters):** average R after cost is higher than the reference in at least 2 of 3 years and not lower in aggregate; no year halts.
3. **Parameter honesty:** parameters are chosen in-sample only, from a grid declared in the task before running it. The number of variants tried is written in the log.
4. **Costs counted:** the $7/lot result is the headline, not the no-commission one.
If a change fails 2 or 3 but the user still wants it, it is recorded as a user override (as with the release skip), with the failed criteria listed.

## Hypotheses, ranked by expected impact and strength of evidence

"Impact" is a judgement of how much the measured edge could change if the hypothesis holds, not a forecast. Each has a falsifiable test: the stated result means the hypothesis is rejected.

| Rank | Hypothesis | Evidence | Impact if true | Falsified if |
|---|---|---|---|---|
| 0 | **H0 Realism gate.** The measured edge survives realistic fills: intrabar order resolved from 1-minute data and a limit-fill haircut | The near-touch fill and the order of events inside a 15m bar are the main assumptions behind every number | Decides whether anything else matters | Avg R after cost of the reference is <= 0 with a haircut of 1 tick, or the entry-bar stop count rises sharply when resolved on M1 (then the strategy needs a different fill model before tuning) |
| 1 | **H1 Out-of-sample edge.** The default has positive average R after cost in the three earlier years | Only one year tested; many grids tuned on it | Decides whether anything else matters | Reference avg R after cost <= 0 in 2 of 3 earlier years |
| 2 | **H2 Exits fit a mean-reversion edge.** Target at the NWE midline (or the opposite band) and/or a time stop beats the fixed margin-percentage target | Holding time is short (median 2 bars); the edge sits in counter-trend trades; avg win 0.62 R vs loss 1.02 R means the target is closer than the stop and the WR margin is thin | Largest structural lever left; changes win size, not only trade count | Midline/opposite-band target and time stop (N in 4, 8, 16 bars) each fail the adoption rule on avg R and on 6 of 7 starts |
| 3 | **H3 Session selection.** Entries in 12:00-17:00 UTC carry most of the net R; trading only there, or halving size elsewhere, raises avg R | +0.124 R in 12-17 UTC vs +0.055 / +0.060 / -0.013 elsewhere | Fewer, better trades, lower cost | The 12-17 UTC advantage is absent in the earlier years, or the restricted rule loses on 4 or more start dates |
| 4 | **H4 Regime selection.** Fading the band only when the market is ranging (ADX(14) on 1h below a threshold, or HyperTrend flat) beats the current EMA/HyperTrend filters | Counter-trend half-size trades outperform; EMA-blocked touches are net losers, so trend regime hurts | Replaces the blunt EMA stack with a regime test | ADX filter at thresholds 18, 22, 26 fails the adoption rule, or only helps in-sample |
| 5 | **H5 Cost-aware trade selection.** Skipping trades whose target distance is small relative to round-turn cost (spread + $7/lot) raises avg R after cost | Commission turned +$813 into +$528 on 423 trades; a min-lot of 0.01 also inflates cost share at small size | Fewer, larger-R trades | The minimum-target rule (target >= k x cost, k in 2, 3, 4) lowers total R after cost at every k, or only helps at $2,000 and not at $20,000 |
| 6 | **H6 Stop structure.** A stop placed from structure (beyond the band extreme / recent swing) rather than a flat 2 x ATR lowers the entry-bar stop count without lowering WR | 32 entry-bar stops (-32 R) are the largest single leak; flat ATR stops from cycle 1 only traded WR for size | Targets the biggest leak directly | Entry-bar stops fall by less than 25% or total R falls on 4 or more starts |
| 7 | **H7 Diversification.** The same rule on NAS100 has positive avg R after cost and low correlation of monthly returns with XAUUSD | None yet; no data on disk | Smooths months; does not raise per-trade edge | NAS100 avg R after cost <= 0 over the 4-year sample, or monthly return correlation with XAUUSD > 0.5 |

Why this order: H0 and H1 are gates (cheap, decisive, and they can invalidate the rest). H2 and H6 address the two things the data points at most directly (short holding time and the entry-bar leak). H3, H4 and H5 are selection rules, which is the category that has mostly failed so far, so they are tested after the structural changes and with the out-of-sample requirement. H7 needs new data and broker metadata that must not be invented, so it comes last.

## Dependency graph

```
P1 diagnostics + log ──┬── P5 H2a target at midline / opposite band ──┐
                       ├── P6 H2b time stop ──────────────────────────┤
P3 3-year XAUUSD M5 ───┼── P4 walk-forward harness ── (gates P5-P11)  ├── P12 combine + adoption review
P2 M1 intrabar + fill ─┤                                              │
   haircut             ├── P7 H3 session ─────────────────────────────┤
                       ├── P8 H4 regime (ADX) ────────────────────────┤
                       ├── P9 H5 cost-aware min target ───────────────┤
                       ├── P10 H6 stop structure ─────────────────────┘
P11 NAS100 data + backtest (needs P3/P4 patterns; independent otherwise)
```

## Task list

Full task text (description, acceptance criteria, verification, dependencies, files, scope) is in `tasks/todo.md` under Tasks P1-P12. Order below is the build order.

### Phase 0: Test bed (gates everything else)
- [x] Task P1: Diagnostics baseline script and `reports/profit_rate_log.md` (S) (reproduced and confirmed; see `reports/profit_rate_log.md` entry 1)
- [x] Task P2: M1 intrabar resolution and limit-fill haircut options (M) (H0 not falsified; default unchanged; see `reports/profit_rate_log.md` entry 3)
- [ ] Task P3: Download three more years of XAUUSD M5 bid/ask, throttled (M)
- [ ] Task P4: Walk-forward harness with per-year and per-start reporting (M)

### Checkpoint A: Is the edge real?
- [ ] P1-P4 merged, checks green
- [ ] Reference default measured per year and with realistic fills (H0, H1 answered in the log)
- [ ] **Human review.** If H0 or H1 is falsified, stop feature work and decide whether to change the entry rule, the market or the goal before P5

### Phase 1: Structural hypotheses (one per PR)
- [ ] Task P5: H2a target at the NWE midline or opposite band (M)
- [ ] Task P6: H2b time stop (S)
- [ ] Task P10: H6 stop placed from structure (M)

### Checkpoint B: Exits and stops
- [ ] Each of P5, P6, P10 has an adoption verdict in the log
- [ ] Reference default refreshed if anything was adopted

### Phase 2: Selection hypotheses
- [ ] Task P7: H3 session selection (S)
- [ ] Task P8: H4 regime selection with ADX (M)
- [ ] Task P9: H5 cost-aware minimum target (S)

### Checkpoint C: Selection rules
- [ ] Each of P7-P9 has a verdict; the number of variants tried across the plan is recorded

### Phase 3: Combine and diversify
- [ ] Task P11: NAS100 data and backtest (M, research only)
- [ ] Task P12: Combine adopted changes, re-validate, write the summary (S)

### Checkpoint: Complete
- [ ] Every hypothesis has a verdict (adopted, rejected, or user override) in `reports/profit_rate_log.md`
- [ ] Monthly breakdown (median, worst, % profitable) for the final default is in the log
- [ ] pytest, ruff and mypy show no new errors against the baseline in `AGENTS.md`

## Backlog source for the nightly loop

This plan is the backlog for the nightly research loop. Rules for the loop:
1. Read `AGENTS.md`, then take the first unclaimed unchecked `Task P*` in `tasks/todo.md` in the order of this file. Claim it (`Claimed: Grok (grok/<task>)`), one task per branch and PR.
2. Stop at every Checkpoint and report; do not start the next phase until the user answers (Checkpoint A is mandatory).
3. Do only research and backtest code. Never touch the arming gate, the broker client or credentials.
4. Log every result, including rejected hypotheses, in `reports/profit_rate_log.md` with the number of variants tried.
5. Merge only own `grok/` PRs after the checks pass and the diff is task-scoped; never merge `claude/` PRs.
6. New ideas go to the "Ideas not yet planned" list below, not straight into the code.

## Ideas not yet planned (add only after Checkpoint C)
- Daily or weekly loss-aware sizing beyond the half-risk rule; dynamic near-touch by volatility; a second market-independent mean-reversion signal; execution-quality monitoring on the demo account once shadow mode exists.

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Overfitting: many grids already ran on one year | High | Out-of-sample years that are never used for choosing parameters; declared grids; variant count in the log |
| Dukascopy download is rate-limited (HTTP 429 seen from the box on 2026-11-29) and may have gaps | Medium | Throttled, resumable downloader; missing minutes recorded, never filled; stop and report if a year has material gaps |
| Fill-realism options make the reference look worse and the whole plan moot | High | That is the point of Checkpoint A; the result is reported, not hidden |
| Minimum lot 0.01 at $2,000 distorts dollar results | Medium | R metrics and $20,000 runs are the primary comparison |
| Intrabar M1 data doubles runtime | Low | Use M1 only for bars that contain both a stop and a target or an entry; cache |
| NAS100 needs contract size, tick value and minimum lot | Medium | Use a clearly labelled assumed spec for research only; never feed backtest assumptions into live sizing; real values come from broker metadata later |
| Merge conflicts with Claude's work | Low | Only `historical_backtest.py`, `reports/`, `scripts/`, tests and task files are touched |

## Open questions
- Is the objective profit per month at a fixed $2,000 account, or edge per trade at any size? (The plan assumes the second as primary and reports the first.)
- Does the user want Phase 2 selection rules tested on a pre-registered grid only, or is exploration allowed if it is labelled exploratory?
- NAS100: is there a specific TradeLocker broker symbol and spec to use, or a research-only assumed spec?
- Appetite for the cost of M1 data (about 1,440 bars a day for each of bid and ask) for all three extra years, or only for the realism checks on the current year?

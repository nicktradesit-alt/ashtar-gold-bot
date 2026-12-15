# Task List: GatesFX Demo Connection

Plan: `tasks/plan.md`. The standard checks for every task are `.venv/bin/pytest`, `.venv/bin/ruff check src tests` and `.venv/bin/mypy`. Tasks are ordered by dependency.

---

## Task 1: Read-only demo HTTP client and auth

Claimed: Claude (claude/read-only-client). Status: code and tests done; manual check on a real demo account pending.

**Description:** Add `src/ashtar_bot/tl_client.py` with a `ReadClient` that logs in with `POST /auth/jwt/token` (email, password, server read from `TL_EMAIL`, `TL_PASSWORD`, `TL_SERVER`), holds the access and refresh tokens in memory, refreshes before expiry, and can issue only the GET endpoints in `preflight.READ_ONLY_ENDPOINTS`. The base URL always comes from `demo_rest_base()`. The transport is injected, so tests use a fake.

**Acceptance criteria:**
- [x] Any method other than GET, or any path outside the allowlist, raises before a socket opens
- [x] Tokens, email and password never appear in logs, exceptions or `repr` (a test checks repr, errors, CLI output and captured logs)
- [x] A failed refresh halts with `AuthLost`; it does not loop on login

**Verification:**
- [x] Tests pass: `.venv/bin/pytest tests/test_tl_client.py` (23 tests)
- [ ] Manual check: `ashtar accounts` with `TL_EMAIL`, `TL_PASSWORD`, `TL_SERVER` set lists your demo account (needs D2)

**Dependencies:** D2 (for the manual check only)
**Files touched:** `src/ashtar_bot/tl_client.py`, `src/ashtar_bot/cli.py` (`accounts` command), `tests/test_tl_client.py`. Standard library only; no new dependency.
**Estimated scope:** M

## Task 2: `/trade/config` column mapping and real GOLD instrument parsing

Claimed: Claude (claude/read-only-client). Status: code and tests done in `tl_reader.py`; check against a real account pending.
Live run on the GatesFX demo (XAUUSD id 13660): everything passed except `tick_band_missing`. Preflight now reports `instrument_diagnostics` (the exact shape of `tickSize`/`tickCost`) and `shadow_mode`; shadow runs signals-only (no sizing, no virtual trades) when the spec is the only problem. Next: read the recorded `instrument.json` and parse whatever GatesFX actually sends.

**Description:** Read `GET /trade/config` and use its column names with `broker.normalize_rows` for positions, orders and accounts. Find the GOLD `tradableInstrumentId` and `routeId` from `GET /trade/accounts/{id}/instruments`, then read `GET /trade/instruments/{id}` into `risk.parse_instrument` with `source="gatesfx_demo"` instead of the `EXAMPLE_ONLY_NOT_A_GATESFX_SPEC` fixture. Record rate limits from the config.

**Acceptance criteria:**
- [ ] A missing column name fails closed (no positional fallback)
- [ ] `InstrumentSpec.is_example` is false for the demo payload, and lot step, min/max lot, tick size, tick cost, leverage, currency, `barSource` and route id are all present or the spec is refused
- [ ] The minimum-lot risk at a 2×ATR stop is reported, so D1 can be decided

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_risk_and_broker.py`, using recorded redacted payloads
- [ ] Manual check: the printed GOLD spec matches the instrument info in the GatesFX demo platform

**Dependencies:** Task 1
**Files likely touched:** `broker.py`, `risk.py`, `tl_client.py`, `tests/fixtures/`, `tests/test_risk_and_broker.py`
**Estimated scope:** M

## Task 3: Live preflight that records redacted fixtures

Claimed: Claude (claude/read-only-client). Status: `ashtar preflight --live [--record DIR]` done; run on a real demo account pending.

**Description:** Add `ashtar preflight --live`, which runs the read endpoints through `ReadClient`, feeds the responses into the existing `preflight()` checks, and writes the redacted responses to `tests/fixtures/gatesfx_demo/` so later tests run offline. `ready_for_arming` stays false in this task.

**Acceptance criteria:**
- [ ] `checks_passing_except_contact` is true against your demo, and `contacted` is reported as true
- [ ] The saved fixtures contain no secrets (a test scans them for `SECRET_KEYS` values)
- [ ] Passing a live host still fails the environment check

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_touch_targets_preflight.py`
- [ ] Manual check: `ashtar preflight --live` on your machine

**Dependencies:** Tasks 1, 2
**Files likely touched:** `preflight.py`, `cli.py`, `tests/test_touch_targets_preflight.py`
**Estimated scope:** S

### Checkpoint A: Read-only (see plan.md)

---

## Task 4: Closed M5 bar feed with close confirmation and grid alignment

Claimed: Claude (claude/read-only-client). Status: `tl_reader.confirm_closed_bars` done (75-day backfill for the 4h filter); real-feed check pending.

**Description:** Poll `GET /trade/history?resolution=5m`. A bar counts as closed only when its open time plus 5 minutes is at or before the server time, and the forming bar is dropped. Check that the timestamps sit on the UTC 5-minute grid; halt on misalignment instead of assuming it. Backfill the 998-bar warmup on start, and never fill gaps.

**Acceptance criteria:**
- [ ] The forming bar is never passed to the engine (tested with a fixture whose `to` is in the future)
- [ ] A misaligned or duplicated timestamp halts the feed with a named reason
- [ ] Warmup reaches `FIRST_BAND_INDEX` before any band is emitted

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_live_feed.py`
- [ ] Manual check: 30 minutes of polling logs 6 closed bars matching the GatesFX chart's OHLC

**Dependencies:** Task 3, D4
**Files likely touched:** `src/ashtar_bot/live_feed.py`, `broker.py`, `tests/test_live_feed.py`
**Estimated scope:** M

## Task 5: Live bid/ask quote feed into `quote_touch`

Claimed: Claude (claude/read-only-client). Status: `tl_reader.parse_quote` plus polling in `shadow.run_shadow` done; quote panel comparison pending.

**Description:** Poll the documented quotes endpoint for GOLD bid and ask within the config's rate limit, stamp each quote, and pass it to `touch.quote_touch` against the newest snapshot band. A stale quote (older than the `session.STALE_AFTER` policy, or tighter) blocks the check; missing bid or ask already blocks it.

**Acceptance criteria:**
- [ ] A quote with ask < bid, non-finite values or a stale timestamp produces no touch
- [ ] The touch decision logs the quote, the band values and the timestamp, so T6 can audit it

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_live_feed.py tests/test_touch_targets_preflight.py`
- [ ] Manual check: logged bid/ask track the demo platform's quote panel

**Dependencies:** Task 4
**Files likely touched:** `live_feed.py`, `touch.py` (only if needed), `tests/test_live_feed.py`
**Estimated scope:** S

## Task 6: Shadow loop and chart parity report

Claimed: Claude (claude/read-only-client). Status: `ashtar shadow` and `scripts/run_broker_parity.py` done; 5-day shadow run and parity review pending (Checkpoint B).

**Description:** Add `ashtar shadow`, which runs the feed, the touch and the HTF (1h+4h) filter, and passes each decision through `size_by_risk` and `plan_demo_orders` with the real instrument spec. It writes every would-be order to a JSONL log and never sends. Add a parity script that compares GatesFX closed bars with Dukascopy for the same window, plus the engine's band values against a manual reading of the TradingView/GatesFX chart, and writes `reports/gatesfx_parity.md`.

**Acceptance criteria:**
- [ ] The shadow log has one row per touch, with filter result, size decision and blocked reasons
- [ ] The parity report gives the bar-level OHLC difference, the spread distribution and the band difference in ticks
- [ ] Shadow mode uses the `demo_disarmed` connection and cannot construct an order client

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_session_and_report.py`
- [ ] Manual check: run for 5 trading days and review the parity report (Checkpoint B)

**Dependencies:** Tasks 4, 5
**Files likely touched:** `cli.py`, `session.py`, `scripts/run_gatesfx_parity.py`, `tests/test_session_and_report.py`
**Estimated scope:** M

### Checkpoint B: Shadow (see plan.md)

---

## Task L1: Live TradeLocker chart and multi-timeframe feed (read-only)
Claimed: Grok (grok/tl-feed-chart)

**Description:** Widen `parse_history` / `confirm_closed_bars` to 15m, 1H and 4H, add a closed-bar feed and quote poller that fail closed on auth loss or staleness, and serve a local TradingView Lightweight Charts page of XAUUSD candles from the demo account (NWE snapshot bands, 1h EMA 25/50, 1h+4h bias). No orders. Depends on the merged Task 1–6 client (PR #2).

**Acceptance criteria:**
- [x] History parser accepts 15m/1H/4H and still never marks a bar closed; close confirmation is separate and grid-aligned
- [x] Health check: stale quotes/bars and auth errors fail closed
- [x] `ashtar chart` serves a local read-only page; `ashtar chart --once` prints a redacted snapshot
- [x] Fixture tests use recorded-shape payloads with made-up prices and no secrets

**Verification:**
- [x] `.venv/bin/pytest` (268 passed), `.venv/bin/ruff check src tests` (17), `.venv/bin/mypy` (8, all in historical_backtest.py): no new errors vs the 632c37f baseline
- [x] Live demo check on account 1937926 (2026-11-30, America/New_York): feed healthy, real XAUUSD quote and closed 15m bars; screenshot at `/workspace/ashtar/chart_screenshot.png`

**Dependencies:** Tasks 1–3 (merged in PR #2)
**Files likely touched:** `src/ashtar_bot/broker.py`, `src/ashtar_bot/tl_reader.py`, `src/ashtar_bot/tl_feed.py`, `src/ashtar_bot/chart_server.py`, `src/ashtar_bot/cli.py`, `tests/`, `docs/RUN_ON_YOUR_MAC.md`, `tasks/todo.md`
**Estimated scope:** M

---

## Task 7: Demo-only arming token replacing the constant latch

**Description:** Replace `BROKER_TRANSMISSION_ENABLED` with an `ArmingToken` that can be created only from a passing live preflight result in the same process, the demo REST base, an `AccountCheck` with reason `demo_active`, a recorded D3 decision (`qty_unit: "lots" | "units"`), and an explicit `--arm-demo` CLI flag. It is never serialized, and a restart starts disarmed. `transmit()` requires the token. Update the dashboard `/api/arm` route to report status only.

**Acceptance criteria:**
- [ ] Each missing precondition has its own test that shows the token cannot be built
- [ ] No environment variable or config file can arm it (test with every `TL_*` and `ASHTAR_*` variable set)
- [ ] A live-host URL can't produce a token at any layer

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_risk_and_broker.py tests/test_arming.py`
- [ ] Manual check: `ashtar shadow` without `--arm-demo` still sends nothing

**Dependencies:** Checkpoint B, D3
**Files likely touched:** `broker.py`, `preflight.py`, `cli.py`, `dashboard/src/app/api/arm/route.ts`, `tests/test_arming.py`
**Estimated scope:** M

## Task 8: Order client: place with attached stop and target, no retry

**Description:** Add an `OrderClient` that needs an `ArmingToken`. It sends `POST /trade/accounts/{id}/orders` from `plan_demo_orders` with `qty` set from the D3 decision, the stop and target attached, `IOC` market. It sends exactly one request per signal, and an unknown or timed-out response goes to `reduce_broker_state` as unknown (halt and reconcile), never a resend. PATCH and DELETE (`/trade/positions/{id}`) exist only for protection updates and flatten.

**Acceptance criteria:**
- [ ] A timeout, 5xx or malformed body produces no second POST (a spy transport counts calls)
- [ ] The request body is checked against the size decision: lots × lot size matches units, within one lot step
- [ ] Every request and response is logged redacted

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_order_client.py`
- [ ] Manual check: done at Checkpoint C

**Dependencies:** Task 7
**Files likely touched:** `tl_client.py`, `broker.py`, `tests/test_order_client.py`
**Estimated scope:** M

## Task 9: Reconciliation loop and restart recovery

**Description:** After every order action, and on a fixed interval, read positions and orders and fold them into `reduce_broker_state` as `position_snapshot` events. Persist `BrokerView` and the run state to disk. On start, load them and reconcile from a snapshot before anything else. An unexpected position or one without protection triggers a flatten request followed by snapshot confirmation of flat.

**Acceptance criteria:**
- [ ] A restart with an open position resumes without a new entry (fixture test)
- [ ] An unprotected position is flattened within one reconcile interval
- [ ] `flatten_unconfirmed` stays until a snapshot shows zero positions

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_reconcile.py`
- [ ] Manual check: kill the process during an open demo trade and restart (Checkpoint C)

**Dependencies:** Task 8
**Files likely touched:** `src/ashtar_bot/reconcile.py`, `session.py`, `tests/test_reconcile.py`
**Estimated scope:** M

## Task 10: Live risk halts, kill switch, persisted target index

**Description:** Apply the profile chosen in D1 using real account equity from the snapshot: peak-drawdown halt, daily cap from UTC-day start equity, and blocking an entry whose stop would exceed the day's remainder. Persist the 50/40/30/25 margin-target index so it advances once per fully closed trade and survives restarts. Add `ashtar kill`, which flattens, confirms flat and leaves the bot halted until it is re-armed by hand.

**Acceptance criteria:**
- [ ] Each halt is tested with fixture equity paths, including a gap through the halt
- [ ] The target index survives a restart and does not advance on a partial fill
- [ ] `ashtar kill` works while the main loop is hung (separate process, file or signal based)

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_position_and_htf.py tests/test_live_risk.py`
- [ ] Manual check: `ashtar kill` during a demo trade (Checkpoint C)

**Dependencies:** Task 9, D1
**Files likely touched:** `risk_profile.py`, `targets.py`, `session.py`, `cli.py`, `tests/test_live_risk.py`
**Estimated scope:** M

### Checkpoint C: First demo trade (see plan.md)

---

## Task 11: Demo soak run and operations log

**Description:** Run armed on the demo for two weeks at minimum size. Write a daily summary (trades, reconciliation notes, halts, spread seen) and a closing comparison with a backtest over the same dates on GatesFX bars.

**Acceptance criteria:**
- [ ] Every demo trade has a matching log entry and a confirmed-flat record
- [ ] The comparison with the backtest lists every trade that differs and why

**Verification:**
- [ ] Manual check: you review `reports/gatesfx_demo_soak.md`

**Dependencies:** Checkpoint C
**Files likely touched:** `scripts/run_demo_soak_report.py`, `reports/`
**Estimated scope:** S

### Checkpoint D: Complete (see plan.md)

---

## Task N1: Nasdaq 100 CFD on the connection side
Claimed: Claude (claude/read-only-client). Status: done; real-account check pending.

**Description:** Let preflight and shadow mode find and read the broker's Nasdaq 100 index CFD (NAS100, US100, USTEC, USTECH100, NDX; names vary by broker) with `--market nasdaq`. Futures and options listings are refused. The strategy itself is unchanged and untested on Nasdaq: shadow rows carry `rule_untested_on_market`, and no Nasdaq order work starts until Task P11 (Nasdaq backtest) passes.

**Acceptance criteria:**
- [x] `find_instrument(payload, "nasdaq")` finds the CFD under broker spellings and refuses ambiguity, futures and unknown markets (tests)
- [x] `ashtar preflight --live --market nasdaq` and `ashtar shadow --market nasdaq` run the same read-only sequence
- [ ] Manual check: preflight on the owner's demo account lists the Nasdaq contract details

**Dependencies:** Tasks 1–6. Trading on Nasdaq also depends on Task P11.
**Files touched:** `src/ashtar_bot/tl_reader.py`, `preflight.py`, `shadow.py`, `cli.py`, `tests/test_tl_reader.py`

---

## Task Z1: Bot zoo, Nick Trades scalper and refinement loop
Claimed: Claude (claude/bot-zoo). Status: built and tested on synthetic data; the real run needs the Dukascopy M5 and M1 downloads on the owner's machine.

**Description:** Compare every bot side by side without changing any of them. `bot_zoo.py` registers the original bots (README locked rule 1h and 1h+4h, engine defaults 1h and 1h+4h, HyperTrend flip variants) plus new named variants, and `nick_hft.py` adds a Nick Trades HyperTrend scalper (15m+5m structure, 1-minute entries) with variants. `scripts/run_bot_zoo.py` backtests them all on the same year, splits each by half, ranks them (both halves profitable, drawdown <= 27%) and explains missed trades. `scripts/refine_bots.py` tries one-setting changes, picks on the first half, keeps only those that also win on the second half, and appends them to `reports/bot_zoo/discovered.json`.

**Acceptance criteria:**
- [x] Existing bots unchanged; new variants are separate named entries; discovered bots are append-only (tests)
- [x] Scalper is causal (test: changing later prices doesn't change earlier trades) and books the stop when a bar hits both levels
- [x] Leaderboard, per-bot JSON and missed-trade tables written; refinement log appended
- [ ] Real run on the downloaded gold M5 and M1 data

**Addendum (2026-11-30, America/New_York):** the real M5 + partial M1 run is Task Z1b (`grok/bot-zoo-results`).

**Files touched:** `src/ashtar_bot/bot_zoo.py`, `nick_hft.py`, `market_research.py`, `scripts/run_bot_zoo.py`, `scripts/refine_bots.py`, `tests/test_bot_zoo.py`

---

## Task Z1b: Real-data bot-zoo run after the hour-block default (research)

Claimed: Grok (grok/bot-zoo-results)

**Description:** Re-run the Task Z1 zoo on the real Dukascopy XAUUSD bid/ask year after PR #15 (committed M5) and PR #18 (new entries blocked in UTC hours 0, 2, 8, 20 by default). Sequence: `scripts/run_bot_zoo.py --commission 3.5`, then `scripts/refine_bots.py --rounds 0 --commission 3.5`, then `scripts/run_bot_zoo.py --commission 3.5` again, so costs match the existing zoo reports ($3.50 per side per lot, $7 per lot round trip). Use the real M1 file when present; if days are missing, run with what is complete and state the gap. Do not invent prices, change engine defaults, or arm the broker. Commit `reports/bot_zoo/` (not `logs/` or the M1 day cache) and open a PR; merge after checks, per owner instruction.

**Acceptance criteria:**
- [x] M5 present; M1 used when a real file is present, with any download gaps stated
- [x] The three scripts run in the stated order on the post-#18 default; leaderboard, per-bot JSON, refine log and any newly discovered bots written
- [x] Backtest numbers labelled with assumptions (including the UTC 0/2/8/20 hour block and commission); PR opened and merged after checks (no new ruff/mypy errors, tests pass)

**Verification:**
- [x] `.venv/bin/pytest` (287 passed), `.venv/bin/ruff check src tests` (17), `.venv/bin/mypy` (8, all in historical_backtest.py): no new errors vs the 632c37f baseline (17 ruff, 8 mypy). Dashboard checks not run (no dashboard files in this PR).

**Result (2026-11-30, America/New_York):** Real Dukascopy XAUUSD M5 (92,448 bars, committed in PR #15) plus the committed PR #21 M1 file (393,120 bars; 106 day-side files missing: 88 SSL/EOF, 16 502/503, 1 timeout, 1 remote close; no synthetic fill). Costs $3.50 per side per lot. Default hour block is UTC 0/2/8/20. Refine `--rounds 0` kept no neighbours, so zoo 1 and zoo 2 matched. 16 of 34 bots were eligible; HFT bots ran on the incomplete M1 file and were not eligible. See `reports/bot_zoo/z1b_real_run.md` and `leaderboard.md`. Engine default unchanged.

**Dependencies:** Task Z1 (scripts already on main); PRs #15 and #18
**Files likely touched:** `reports/bot_zoo/`, `tasks/todo.md`
**Estimated scope:** S (run + report; no engine change)

---

## Task R18: Take profit vs losing months on the default bot (research)
Claimed: Claude (claude/take-profit-study). Status: done. 72 exit settings. No setting removes losing months (best 1 of 11). Smaller targets mean steadier months but less profit (x0.75: 1 losing month, +$2,852 vs +$2,953; fails held-out narrowly). Break-even at 70% passed the rule but its neighbours collapse, so it isn't adopted. Default unchanged. Results: `reports/take_profit/README.md`.

---

## Task R17: 1h liquidity reversal bot with bigger targets (research)
Claimed: Claude (claude/liquidity-1h). Status: done. 720 settings; 341 had 6+ trades a month, but only 17 made money held-out (median -$362 at 1% risk); bigger targets did worse; none pass. 81% of 1h turning points followed a sweep of older 1h liquidity, but most sweeps don't turn. Results: `reports/liquidity_1h/README.md`.

---

## Task T2: Sellable desktop app (UI, keychain, licensing, builds, legal drafts)
Claimed: Claude (claude/desktop-app). Status: built; Windows/Mac builds run on GitHub Actions; not yet tested by a buyer.
- [x] `ashtar-app`: local black-and-green app over the trading engine. Screens: dashboard, broker connection, risk & profit settings with tested values and warnings, license, trade log. The risk disclosure must be accepted before start; live start needs the typed phrase. The kill switch and clear-halt buttons work.
- [x] Local server on 127.0.0.1 only, with a per-launch API token, a Host check and CSP
- [x] Broker login in the OS keychain (keyring), never in files
- [x] Ed25519 offline license keys (`scripts/license_tool.py`); developer build until the owner adds the public key
- [x] `.github/workflows/desktop.yml` (Windows .exe and macOS binary, optional code signing, releases on tags) and `ci.yml`
- [x] `docs/USER_GUIDE.md`, `docs/SELLING.md`, `docs/legal/*` drafts for lawyer review
- [ ] Owner: legal review, license key pair, store, code-signing certificates
- [ ] Second strategy (structure bot) in the app
- [ ] Auto-update check

---

## Task T1: Automatic trading on demo or live (orders, risk limits, kill switch, restart recovery)
Claimed: Claude (claude/live-trading). Status: built and tested against a fake broker; not yet run against a real TradeLocker account. Replaces the scope of Tasks 7-10 at the owner's request (no mandatory demo period).
- [x] `settings.py`: owner settings (risk, 25% max drawdown, daily limit, soft throttle, counter-trend size, profit target scale, stop ATR, lot cap, news skip, blocked hours) with tested values, hard bounds and warnings
- [x] `live_signal.py`: live decisions replay the backtest engine on closed 15m bars plus the current quote; `scripts/check_live_parity.py` matches 40/40 backtest entries with 9,000 bars of history
- [x] `tl_trade.py`: market orders with absolute SL/TP, positions, account equity, close; no POST retries
- [x] `live_trader.py`: one position at a time, sizing from broker instrument data, confirmation from positions, lots-vs-units size check, unprotected-position close, max drawdown halt, daily limit, soft throttle, kill switch, state saved for restarts, JSONL trade journal
- [x] `ashtar settings / trade / kill / resume / status`
- [ ] First real run on the owner's account (demo or live) and comparison of the journal with the backtest
- [ ] Second strategy (1h/15m structure bot) sharing the account
- [ ] Release-schedule file past Nov 2026 (weekly claims are generated meanwhile)

---

## Task R16: ICT 2022 model, macros, IPDA ranges, midnight open, unicorn (research)
Claimed: Claude (claude/ict-2022). Status: done. 1,440 settings. Best tune +$3,237 but -$456 held-out; all top 10 fail. Macros and IPDA ranges look best in tune and worst afterwards. Results: `reports/ict_2022/README.md`.

---

## Task R15: ICT swing trades with wide stops and % targets (research)
Claimed: Claude (claude/ict-swing). Status: done. 6,912 settings (min stop 0.25-0.75% of price, 0.5-2% targets, 1-5 day holds). Best tune median +$2,002 (beats the default in tune) but every top-10 setting lost in held-out (0/7 starts); the 2% targets only paid in the trending first half. Results: `reports/ict_swing/README.md`. Retest on more years.

---

## Task R14: ICT scalper with tight stops and small targets (research)
Claimed: Claude (claude/ict-scalp). Status: done. 9,216 settings (tight/normal stop, 1-2R, break-even, time exits). None of the 162 with at least 3 trades a month made money even in tune; spread + commission are ~14% of a typical scalp stop. Results: `reports/ict_scalp/README.md`.

---

## Task R13: Month-by-month self-learning test (research)
Claimed: Claude (claude/self-learning-test). Status: done. Switching each month to the best recent rule set, or blocking recently losing hours/sides, did worse than keeping the default in every version. Self-tuning stays off; changes need an out-of-sample pass and owner approval. Results: `reports/adaptive/README.md`.

---

## Task R12: 1h/15m structure high-frequency bot (research)
Claimed: Claude (claude/hft-structure). Status: done. 480 settings; none beats the default alone, but the best family (1h flow + HyperTrend agree, 15m break of structure, 1 ATR stop, hold until structure turns, 1% risk, ~34 trades/month) is positive held-out and in all 4 folds and almost uncorrelated with the default. Default + this bot on $4k: about the same profit as the default on $4k with about half the worst drawdown. Results: `reports/hft_structure/README.md`. Next: shadow it beside the default; multi-bot account sharing not built.

---

## Task R11: ICT model bot and ICT confluence (research)
Claimed: Claude (claude/ict-bot). Status: done. A separate ICT bot (HTF bias, killzones, liquidity sweep, market structure shift with displacement + FVG, FVG/OTE entry, liquidity target) tried in 11,520 settings, plus ICT bias/killzones as a gate on the default. None beat the default in held-out or walk-forward; the most consistent ICT setting (4h flow, NY killzone, swing sweep, FVG edge, 2R) is a shadow candidate only. Results: `reports/ict_study/README.md`. Rerun with more years of data.

---

## Task R10: Trained model as trade filter; momentum ideas
Claimed: Claude (claude/ml-filter). Status: done. Walk-forward boosted trees and logistic regression on ~60 structure/momentum/ribbon features: no out-of-sample edge (AUC about 0.5); a fast-move momentum bot and a falling-knife filter also fail held-out. Results: `reports/ml_study/README.md`. Rerun when the prior year's data or live shadow logs exist.

---

## Task R9: Owner's EMA ribbon (25/50/75/100/150/200)
Claimed: Claude (claude/ema-ribbon). Status: done. 66 ribbon rules (15m/1h/4h, skip and half size) on the R8 protocol; none passed. Also re-checked ashtar_v2 under the hour-block default: it no longer beats the default (full year +$1,938 vs +$2,953). Results: `reports/ribbon_study/README.md`.

---

## Task R2: Backtest accounting and news-spike entry-bar stop-outs (research)
Claimed: Grok (grok/news-spike-stopouts)
Status: done (merged in PR #3; release-skip default follow-up in `grok/release-skip-default`)

**Description:** Refinement cycle 2. Make `entry_bar_breach="stop_out"` the default backtest accounting (earlier reports used `skip`, which does not take trades whose entry bar already reaches the stop). Then test ways to avoid the entry-bar stop-outs caused by news-spike candles: a release-time blackout built from a public schedule, bar-range / ATR-spike filters, a minimum distance between the near-touch limit and the stop, and a cooldown after a large candle. Backtest research only; nothing here touches the live path or any broker.

**Acceptance criteria:**
- [x] `stop_out` is the engine default and the tests/scripts that depend on the old convention pin `skip` explicitly
- [x] Each filter is an off-by-default option with tests; a change becomes a default only if it beats the default after $7/lot, DD <= 27%, H2 not worse and holds on all 7 start dates (all on `stop_out`)
- [x] `reports/refinement_log.md` has a cycle 2 entry; backtest numbers are labelled as backtests with their assumptions

**Verification:**
- [x] `.venv/bin/pytest` (131 passed), `.venv/bin/ruff check src tests` (17), `.venv/bin/mypy` (8, all in historical_backtest.py): no new errors vs the 632c37f baseline (17 ruff, 8 mypy)

**Dependencies:** none
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `tests/`, `reports/`
**Estimated scope:** M

**Result (2026-11-29):** no filter passed the adoption rule, so only the `stop_out` default changed. Also added, off by default: `strong_setup_risk_bonus` (user extra) and a monthly breakdown. See `reports/refinement_log.md` (cycle 2). Open follow-up: re-test `release_*` blackout `-0/+15min` with more history (consistent ~+4 R at $20k, 4/7 starts at $2k).
**Addendum (2026-11-29):** user chose to turn the release skip (`release-all -0/+15min`) ON by default despite 4/7 start dates; older scripts/tests pin `release_times=()`.

---

## Task R3: Plan for raising the backtest profit rate (docs)
Claimed: Grok (grok/profit-rate-plan)
Status: done when this PR merges

**Description:** Write `tasks/plan-profit-rate.md` (ranked structural hypotheses, falsifiable tests, adoption rule, backlog rules for the nightly loop) and add Tasks P1-P12 below. Docs only.

**Acceptance criteria:**
- [x] `tasks/plan-profit-rate.md` follows the planning-and-task-breakdown template (overview, architecture decisions, ordered tasks, checkpoints, risks, open questions)
- [x] Tasks P1-P12 below each have acceptance criteria, verification, dependencies, files and scope
- [x] No code, no profit claims; backtest numbers labelled with assumptions

**Verification:**
- [x] Docs-only diff; `.venv/bin/pytest`, `.venv/bin/ruff check src tests`, `.venv/bin/mypy` unchanged

**Dependencies:** none
**Files likely touched:** `tasks/plan-profit-rate.md`, `tasks/todo.md`
**Estimated scope:** S

---

# Profit-rate research backlog (source: `tasks/plan-profit-rate.md`)

All tasks are backtest research. Common verification for every P-task: `.venv/bin/pytest`, `.venv/bin/ruff check src tests` (no more than 17 errors) and `.venv/bin/mypy` (no more than 8). Common rules: new options are off by default until the plan's adoption rule is met; results go to a JSON file plus an entry in `reports/profit_rate_log.md`; every number is labelled as a backtest with its assumptions; never touch the arming gate or any broker code. Order = build order. Stop at each Checkpoint.

## Task P1: Diagnostics baseline script and profit-rate log
Claimed: Grok (grok/profit-diagnostics)
Status: done when this PR merges
**Description:** Add `reports/run_profit_diagnostics.py` that runs the current default (`stop_out`, `$7/lot`) and writes a JSON with: counts and R by exit reason, by side, by counter-trend flag, by entry hour block (UTC), average win/loss R, holding-time distribution, cost per trade in R, and the monthly breakdown (median, worst, % profitable). Create `reports/profit_rate_log.md` with the first entry. Reproduces and replaces the throwaway numbers quoted in the plan.

**Acceptance criteria:**
- [x] The script reproduces the default's headline numbers from the cycle 2 addendum (trades, profit, avg R) before reporting new splits
- [x] The JSON and log state the assumptions (data window, $2,000 start, `$7/lot`, `stop_out`)
- [x] The plan's "Evidence" table is confirmed or corrected in the log

**Verification:**
- [x] `.venv/bin/python reports/run_profit_diagnostics.py` runs and writes the JSON
- [x] Standard checks (see the section header): see the result line

**Dependencies:** none
**Files likely touched:** `reports/run_profit_diagnostics.py`, `reports/profit_diagnostics.json`, `reports/profit_rate_log.md`
**Estimated scope:** S

**Result (2026-11-30, America/New_York):** reproduces the cycle 2 addendum (backtest, stop_out, $2,000, Nov 9 2025 - Nov 8 2026: 423 trades / +$813 no commission; 404 trades / +$528 / avg R 0.073 after the $7/lot assumption) and confirms every row of the plan's Evidence table. Extra findings: commission is about 0.004 R per trade while the spread is about 0.035-0.046 R; start dates 0 and 10 give identical runs. See `reports/profit_rate_log.md` entry 1. Tests: `tests/test_profit_diagnostics.py` (6). Checks: `.venv/bin/pytest` 280 passed (main: 274), `ruff check src tests` 17, `mypy` 8: no new errors. No variants tried; no default changed.

## Task P2: M1 intrabar resolution and limit-fill haircut (hypothesis H0)
Claimed: Grok (grok/p2-intrabar-m1)
Status: done (2026-12-14). Options added (off by default), 8 variants run, H0 not falsified (m1 + 1 tick: avg R 0.074 vs 0.104 on the 15m rule; entry-bar stops 33 -> 25). Default unchanged. See `reports/profit_rate_log.md` entry 3 and `reports/intrabar_p2/README.md`.
**Description:** Add off-by-default options to `run_bidask_backtest`: `intrabar="m1"` resolves the order of entry, stop and target inside a 15m bar from 1-minute bid/ask bars, and `fill_haircut_ticks` requires price to trade through the near-touch limit by N ticks (tick size from the data's price scale, not invented). Download 1-minute data for the current year with the throttled downloader. Compare the reference with and without the options and report the change in entry-bar stops, avg R after cost and profit.

**Acceptance criteria:**
- [x] With the options off, results are identical to today (tests pin this)
- [x] With `intrabar="m1"`, bars containing both an entry and its stop or target are resolved by minute order; ambiguous minutes are counted, not guessed
- [x] The log states the H0 verdict (falsified or not) with the entry-bar stop count under each setting

**Verification:**
- [x] New unit tests for minute-order resolution and for the haircut
- [x] Standard checks

**Dependencies:** P1
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `scripts/download_dukascopy_m1.py` (extend if present), `tests/test_intrabar.py`, `reports/profit_rate_log.md`
**Estimated scope:** M

## Task P3: Three more years of XAUUSD M5 bid/ask (hypothesis H1 data)
**Description:** Extend the existing downloader (`scripts/download_dukascopy_m5_prior_year.py`) to take a start/end window and a request rate, resume safely, and download Nov 9 2022 - Nov 8 2025 in yearly files under `data/dukascopy/` (git-ignored). Missing minutes are recorded and never filled. The box got HTTP 429 from Dukascopy on 2026-11-29, so rate limiting and retry with backoff are part of the task. If the feed cannot be downloaded, stop and report; do not invent bars.

**Acceptance criteria:**
- [ ] Three yearly M5 bid/ask files plus meta files with gap counts exist locally
- [ ] Each year's gap count and incomplete-bar count are in the log; a year with material gaps is flagged
- [ ] The downloader is resumable and honours a request-rate argument

**Verification:**
- [ ] Unit test for the window/rate arguments and gap bookkeeping using a fake transport
- [ ] Standard checks

**Dependencies:** none
**Files likely touched:** `scripts/download_dukascopy_m5_prior_year.py` (or a new `scripts/download_dukascopy_m5_window.py`), `tests/test_download_window.py`, `reports/profit_rate_log.md`
**Estimated scope:** M

## Task P4: Walk-forward harness (hypothesis H1)
**Description:** Add `reports/run_walk_forward.py`: runs a named variant (kwargs) on each of the four years and on the 7 start dates, with `stop_out`, `$7/lot`, optional P2 realism options, and writes per-year avg R, total R, profit, DD and the monthly breakdown. Then run the frozen reference default and record the H1 verdict.

**Acceptance criteria:**
- [ ] One command produces the per-year table for any variant
- [ ] The reference default's per-year result is in the log with the H1 verdict
- [ ] Out-of-sample years are marked in the output and are not used by any parameter search (the harness refuses a search over them)

**Verification:**
- [ ] A small test with synthetic bars checks the year splitting and the refusal
- [ ] Standard checks

**Dependencies:** P2, P3
**Files likely touched:** `reports/run_walk_forward.py`, `tests/test_walk_forward.py`, `reports/profit_rate_log.md`
**Estimated scope:** M

### Checkpoint A: Is the edge real?
- [ ] P1-P4 merged, checks green
- [ ] H0 and H1 verdicts in the log
- [ ] Human review before P5; if H0 or H1 is falsified, stop and decide on direction

## Task P5: H2a target at the NWE midline or opposite band
**Description:** Add an off-by-default `target_mode` (`margin` = today, `midline`, `opposite_band`) that sets the target from the band estimate or the opposite band at entry. Declare the grid before running: modes midline and opposite band, each with and without a floor of 0.5 R.

**Acceptance criteria:**
- [ ] Default behaviour unchanged (test)
- [ ] Results for each mode on `stop_out`, $7/lot, 7 starts, $20,000 check and the out-of-sample years, with the adoption verdict
- [ ] Number of variants tried recorded

**Verification:**
- [ ] Unit tests for target placement on both sides
- [ ] Standard checks

**Dependencies:** Checkpoint A
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `tests/test_target_modes.py`, `reports/run_profit_hypotheses.py`, `reports/profit_rate_log.md`
**Estimated scope:** M

## Task P6: H2b time stop
**Description:** Add an off-by-default `time_stop_bars` that closes a position at the next bar's open (bid/ask side, so spread counts) after N bars. Grid declared up front: N in 4, 8, 16.

**Acceptance criteria:**
- [ ] Default unchanged (test); time-stop exits use the correct side of the spread and a distinct exit reason
- [ ] Verdict with the standard evidence set (7 starts, $20,000, out-of-sample years)

**Verification:**
- [ ] Unit tests for exit timing and reason
- [ ] Standard checks

**Dependencies:** Checkpoint A
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `tests/test_time_stop.py`, `reports/profit_rate_log.md`
**Estimated scope:** S

## Task P10: H6 stop placed from structure
**Description:** Add an off-by-default `stop_mode` that places the stop beyond the band extreme or the recent N-bar swing (plus a buffer in ATR) instead of a flat multiple from the fill, with a cap on stop distance so risk sizing stays bounded. Grid declared up front.

**Acceptance criteria:**
- [ ] Default unchanged (test)
- [ ] Entry-bar stop count and WR reported next to avg R after cost; verdict on the H6 falsification rule (stops fall by at least 25% without total R loss on 4 or more starts)

**Verification:**
- [ ] Unit tests for stop placement on both sides and the cap
- [ ] Standard checks

**Dependencies:** Checkpoint A
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `tests/test_stop_modes.py`, `reports/profit_rate_log.md`
**Estimated scope:** M

### Checkpoint B: Exits and stops
- [ ] P5, P6, P10 have verdicts; the reference is refreshed if something was adopted
- [ ] Review with the user before Phase 2

## Task P7: H3 session selection
**Description:** Add an off-by-default `session_mode` (`only_utc_hours`, `half_size_outside`) with the hour block as a parameter. Declare the grid first: block 12-17 UTC, plus one alternative block chosen from the P1 evidence. Compare in-sample and on the earlier years, where the 12-17 UTC advantage must also appear.

**Acceptance criteria:**
- [ ] Default unchanged (test)
- [ ] Per-session avg R for every year in the log; verdict on the adoption rule

**Verification:**
- [ ] Unit tests for the hour logic across DST (hours in UTC, no local-time rules)
- [ ] Standard checks

**Dependencies:** Checkpoint B
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `tests/test_session_mode.py`, `reports/profit_rate_log.md`
**Estimated scope:** S

## Task P8: H4 regime selection with ADX
**Description:** Add an off-by-default `adx_max` (ADX(14) on closed 1h bars, causal) that blocks entries when the market is trending above the threshold, as an alternative to or alongside the EMA stack. Grid declared up front: thresholds 18, 22, 26, each replacing and each adding to the E4 stack.

**Acceptance criteria:**
- [ ] ADX is computed only from closed bars (test against a hand-computed series)
- [ ] Verdict on the adoption rule, including whether it replaces the EMA filter or adds to it

**Verification:**
- [ ] Unit tests for ADX values and the no-look-ahead alignment
- [ ] Standard checks

**Dependencies:** Checkpoint B
**Files likely touched:** `src/ashtar_bot/indicators.py`, `src/ashtar_bot/historical_backtest.py`, `tests/test_adx_regime.py`, `reports/profit_rate_log.md`
**Estimated scope:** M

## Task P9: H5 cost-aware minimum target
**Description:** Add an off-by-default `min_target_cost_multiple` that skips trades whose target distance (in account currency at the sized lot) is less than k times the round-turn cost (spread plus commission). Grid declared up front: k in 2, 3, 4. Report at $2,000 and $20,000 so the minimum-lot effect is visible.

**Acceptance criteria:**
- [ ] Default unchanged (test); the skip is counted in a separate skip counter
- [ ] Verdict on the adoption rule and on the H5 falsification rule

**Verification:**
- [ ] Unit tests for the cost computation and the skip
- [ ] Standard checks

**Dependencies:** Checkpoint B
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `tests/test_min_target.py`, `reports/profit_rate_log.md`
**Estimated scope:** S

### Checkpoint C: Selection rules
- [ ] P7-P9 have verdicts and the total number of variants tried is in the log
- [ ] Review with the user before Phase 3


## Task P11b: Run the NAS100 backtest on real Dukascopy data and append to the config comparison
Claimed: Grok (grok/nas100-backtest)
Status: done

**Description:** Claude's Task P11 added the research spec, downloader and `scripts/run_nas100_backtest.py`, but the real Dukascopy year could not be fetched in that environment. This follow-up runs the current engine default on the completed real USATECHIDXUSD bid/ask year (Nov 9 2025 – Nov 8 2026), reports the same metrics as `reports/config_comparison.md` at $0 and $7/lot, and appends the best NAS100 row(s) plus the scalper's published best (`flip_5m` at −$227 after $7/lot, halted, PR #10) to the comparison placeholder. Backtest research only; assumed CFD specs stay labelled; nothing arms the bot.

**Acceptance criteria:**
- [x] `reports/nas100_backtest.md` compares NAS100 and gold under stop_out with labelled assumptions, $0 and $7/lot, monthly distribution, H1/H2 and the 7 start dates
- [x] The NAS100 and scalper placeholder in `reports/config_comparison.md` is filled from this run and from PR #10
- [x] Raw Dukascopy files stay out of git; no fabricated prices
- [x] Tests, ruff and mypy introduce no new errors vs origin/main

**Verification:**
- [x] `.venv/bin/pytest` (243 passed; 4 new tests)
- [x] `.venv/bin/ruff check src tests` (17, same as origin/main)
- [x] `.venv/bin/mypy` (8, all in historical_backtest.py, same as origin/main)

**Result (2026-11-29, America/New_York):** Real USATECHIDXUSD year downloaded (105,120 M5 bars, 0 download errors, 0 unexpected gaps). Gold `current-default` reproduced at +$528.30 after $7/lot, 33.7 trades/month, 16.9% max DD. The repo NAS100 assumption (0.1 lot, 1:20) halted and is not eligible. The only eligible NAS100 row was `nas100-spec-0.01-lev100-rth` at +$424.98 after $7/lot (25.2 trades/month, 24.0% max DD), below gold and chosen after a same-year hour breakdown, so it is not adopted. See `reports/nas100_backtest.md`.

**Dependencies:** Task P11 tooling, Task C1 placeholder, Task S1 scalper report
**Files likely touched:** `reports/run_nas100_comparison.py`, `reports/nas100_backtest.md`, `reports/config_comparison.md`, `src/ashtar_bot/historical_backtest.py`, `src/ashtar_bot/market_research.py`, `tests/`, `tasks/todo.md`
**Estimated scope:** M

## Task P11c: All pinned configs on NAS100, ranked vs gold (research)

Claimed: Grok (grok/nas100-all-configs)

**Description:** Re-run every pinned gold-bot configuration from `reports/run_config_comparison.py` (36 unique configs), plus the published best scalper variant from PR #10, on the real Dukascopy USATECHIDXUSD bid/ask year (Nov 9 2025 – Nov 8 2026) under the same realistic test as gold (`stop_out`, $2,000 start, pinned risk, 27% halt, costs at $0 and $7/lot). Use both NAS100 research-spec assumptions from PR #11 (repo 0.1 lot / 1:20, and sensitivity 0.01 lot / 1:100) and the US cash-hours (9:30–16:00 ET) variant of each config. Rank eligible NAS100 rows with the same rule as the gold comparison, build a combined gold-vs-NAS100 table, flag that the cash-hours filter was chosen in-sample, and, if feasible, add a gold+NAS100 combined-portfolio drawdown check. Backtest research only; assumed CFD specs stay labelled; nothing arms the bot.

**Acceptance criteria:**
- [x] `reports/run_nas100_all_configs.py` writes `reports/nas100_all_configs.md` and `.json`
- [x] Ranking uses max DD ≤ 27% and not halted; metrics match the gold comparison
- [x] The report labels every number as a one-year backtest with assumed NAS100 CFD specs, and flags the cash-hours filter as in-sample
- [x] Raw Dukascopy files stay out of git; no fabricated prices
- [x] Tests, ruff and mypy introduce no new errors vs origin/main
- [x] No engine-default change in this task

**Verification:**
- [x] `.venv/bin/pytest` (259 passed, including 8 new tests in `tests/test_nas100_all_configs.py`) after rebasing onto origin/main (PR #12). The simulate report test is sensitive to a `TL_PASSWORD` environment variable and was run with TradeLocker env vars unset.
- [x] `.venv/bin/ruff check src tests` (17, same as origin/main)
- [x] `.venv/bin/mypy` (8, all in historical_backtest.py, same as origin/main)

**Result (2026-11-30, America/New_York):** 36 unique configs × 2 assumed NAS100 specs × 2 sessions (1,480 runs) plus the published best scalper variant, on real USATECHIDXUSD Nov 9 2025 – Nov 8 2026, stop_out, $2,000 start, $0 and $7/lot. 29 of 144 unique config×spec×session rows were eligible. Every eligible row used the in-sample US cash-hours filter; no all-hours row was eligible. Top after $7/lot: `near-0.2-E4` on the 0.01 lot / 1:100 assumption, cash hours, +$1,221.92, 26.4 trades/month, 23.0% max DD. `current-default` on the same spec and session reproduced the PR #11 figure of +$424.98 (25.2 trades/month, 24.0% max DD). The published gold `current-default` remains +$528.30 after $7/lot with 16.9% max DD. The scalper was not eligible on either spec (halted). Split $1,000/$1,000 books combined to +$451.54 after $7/lot and 15.7% combined DD, but the $1,000 gold book is not a linear half of the $2,000 gold book because of minimum-lot sizing. Side-by-side $2,000 books on a $4,000 start combined to +$1,750.22 after $7/lot and 10.6% combined DD, with monthly P&L correlation −0.292. Nothing adopted; engine default unchanged. See `reports/nas100_all_configs.md`.

**Dependencies:** Task P11b, Task R4, Task S1
**Files likely touched:** `reports/run_nas100_all_configs.py`, `reports/nas100_all_configs.md`, `reports/nas100_all_configs.json`, `tests/test_nas100_all_configs.py`, `tasks/todo.md`
**Estimated scope:** M

## Task P11: H7 NAS100 data and backtest (research only)
Claimed: Claude (claude/nas100-backtest). Status: downloader, research spec, backtest script and tests done by Claude. Addendum (Grok, grok/nas100-backtest): the one-year USATECHIDXUSD file was downloaded and reported in Task P11b. The four-year window still waits for P3.
**Description:** Download Dukascopy NAS100 (US tech index) M5 bid/ask for the same four years with the P3 downloader, add a clearly labelled research-only instrument spec (assumed contract size, tick value and minimum lot, never used for live sizing), run the reference rule through the P4 harness, and report avg R after cost, monthly breakdown and the correlation of monthly returns with XAUUSD.

**Acceptance criteria:**
- [ ] Spec values are labelled as assumptions in code and log; nothing is wired into the live path
- [ ] H7 verdict with the falsification rule (avg R after cost > 0 and correlation <= 0.5)

**Verification:**
- [ ] Test that the research spec cannot be passed to the broker sizing path
- [ ] Standard checks

**Dependencies:** P3, P4
**Files likely touched:** `scripts/download_dukascopy_m5_window.py`, `reports/run_nas100.py`, `tests/test_research_spec.py`, `reports/profit_rate_log.md`
**Estimated scope:** M

## Task P12: Combine adopted changes and summarise
**Description:** Combine the adopted changes (if any) as defaults, re-validate on the walk-forward harness and the 7 starts, write the monthly breakdown (median, worst, % profitable) and a one-page summary with every verdict. Mark the plan's checkpoints.

**Acceptance criteria:**
- [ ] The combined default passes the adoption rule against the Phase 0 reference or the log states why it is not adopted
- [ ] Summary lists adopted, rejected and user-override items, variants tried and caveats

**Verification:**
- [ ] Standard checks; reference numbers reproduced from the harness

**Dependencies:** P5-P10 (and P11 if done)
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `reports/profit_rate_log.md`, `tasks/plan-profit-rate.md`
**Estimated scope:** S

### Checkpoint: Complete
- [ ] All hypotheses have verdicts; checks green; plan marked complete

---

## Task R4: Unified realistic-test comparison of gold-bot configurations (research)
Claimed: Grok (grok/config-comparison)

**Description:** Re-run the historical gold-bot configurations on one shared footing: `entry_bar_breach="stop_out"`, real Dukascopy XAUUSD bid/ask (Nov 9 2025 – Nov 8 2026), $2,000 start, costs at $0 and $7/lot. Pin each config's settings explicitly. Rank by backtest profit after $7/lot among runs with max DD ≤ 27% and not halted; also report best-by-steadiness (% profitable full months after $7) and best-by-avg-R. Leave a placeholder for separately run NAS100 and scalper results. Backtest research only; nothing here touches the live path, the arming gate, or any broker.

**Acceptance criteria:**
- [x] `reports/run_config_comparison.py` defines the pinned configs and writes `reports/config_comparison.json` and `reports/config_comparison.md`
- [x] The report labels every number as a backtest and states the Dukascopy / $7-per-lot / contract-size assumptions
- [x] No engine-default change in this task

**Verification:**
- [x] `.venv/bin/pytest` (218 passed), `.venv/bin/ruff check src tests` (17), `.venv/bin/mypy` (8, all in historical_backtest.py): no new errors vs the 632c37f baseline (17 ruff, 8 mypy). Dashboard checks not run (no dashboard files in this PR).

**Result (2026-11-29, America/New_York):** 37 pinned configs (36 unique) re-run under `stop_out` on Dukascopy XAUUSD Nov 9 2025 – Nov 8 2026. Ranked by full-window backtest profit after the $7/lot assumption among runs with max DD ≤ 27% and not halted. See `reports/config_comparison.md`. Engine default unchanged.

**Dependencies:** none (uses the current engine on main)
**Files likely touched:** `reports/run_config_comparison.py`, `reports/config_comparison.md`, `reports/config_comparison.json`, `tasks/todo.md`
**Estimated scope:** M

## Task R5: Loss/profit attribution and indicator research (research)
Claimed: Grok (grok/indicator-research)

**Description:** Explain where the current gold default wins and loses (hour, session, weekday, month, trend vs counter-trend, ATR percentile, ADX, RSI, Supertrend, distance from TWAP, spread, news proximity, exit reason, holding time, MAE/MFE), then sweep indicator filters, EMA pairs/timeframes, band settings, more-trade options, exits, stops and sizing. Choose on in-sample (Nov 9 2025 – Jul 9 2026, median of 7 starts), judge on out-of-sample (Jul 9 – Nov 8 2026) after $7/lot. Covers the user's "more trades must beat the current rule out of sample" request (no separate R1 entry was found on this board). Backtest research only.

**Acceptance criteria:**
- [x] Off-by-default research hooks on `run_bidask_backtest` (`entry_gate`, `stop_level_at`, `exit_signal`, `time_stop_bars`); default backtest unchanged (baseline reproduces +$528 after $7/lot, 404 trades)
- [x] `reports/indicator_research/` scripts, JSON and `README.md` with IS vs OOS tables and every assumption labelled; `docs/INDICATOR_RESEARCH.md`
- [x] No engine-default change in this task (any default change goes in its own PR)

**Verification:**
- [x] After rebasing on main (85a5f47): `.venv/bin/pytest` (274 passed), `.venv/bin/ruff check src tests` (17), `.venv/bin/mypy` (8): no new errors. Baseline rerun after the rebase still gives +$528.30 after $7/lot, 404 trades. Dashboard checks not run (no dashboard files).

**Result (2026-11-30, America/New_York):** Single changes that met the out-of-sample rule: blocking new entries in UTC hours 0, 2, 8, 20 (chosen in-sample), a 20-bar swing stop, 1h-only HyperTrend bias, and two greedy combinations. Most indicator filters that looked good in-sample did not hold out of sample. At $2,000 many setups are skipped by the 0.01-lot minimum, which makes results path-dependent. Notes for related tasks: the time stop here closes at the bar close (P6 wants next open), the swing stop is a first look at P10, the hour block is evidence for P7, ADX gates for P8; none of these is a formal verdict on those tasks' declared grids or extra years. See `reports/indicator_research/README.md`.

**Dependencies:** none
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `tests/test_research_hooks.py`, `reports/indicator_research/*`, `docs/INDICATOR_RESEARCH.md`, `tasks/todo.md`
**Estimated scope:** M

## Task R6: Make the in-sample UTC hour block the backtest default (needs owner review)
Claimed: Grok (grok/block-entry-hours)

**Description:** Task R5 found that blocking new entries in UTC hours 0, 2, 8 and 20 (chosen on in-sample trades only) beat the previous default out of sample. Add `block_entry_hours_utc` to `run_bidask_backtest` with default `DEFAULT_BLOCK_ENTRY_HOURS_UTC = (0, 2, 8, 20)`; `()` restores the old behaviour. Backtest engine only: the shadow loop and broker path are not changed, and the bot stays disarmed.

**Acceptance criteria:**
- [x] New default reproduces the R5 research result exactly (full year +$2,953.48 after $7/lot, 419 trades; OOS +$639.32, 128 trades)
- [x] `()` reproduces the previous default exactly (+$528.30, 404 trades); `reports/run_config_comparison.py` pins `()` so published reports still reproduce
- [x] Release-skip `blocked_bars` count unchanged; hour-blocked bars counted separately (`blocked_hour_bars`)
- [ ] Owner review and merge (left open on purpose)
- [ ] Follow-up: decide whether the shadow loop should apply the same hours

**Verification:**
- [x] `.venv/bin/pytest` (278 passed), `.venv/bin/ruff check src tests` (17), `.venv/bin/mypy` (8): no new errors. Dashboard checks not run (no dashboard files).

**Dependencies:** Task R5 (merged)
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `tests/test_entry_hours.py`, `reports/run_config_comparison.py`, `tasks/todo.md`
**Estimated scope:** S

## Task S1: Fast scalper with reverse-on-flip (research)
Claimed: Grok (grok/scalper-reversal)

**Description:** Add an off-by-default 1-minute / 5-minute scalper module that takes small, quick profits on Nick Trades NWE band touches or HyperTrend flips and can reverse when short-term direction changes. Backtest it honestly on real Dukascopy XAUUSD bid/ask (stop_out, bid/ask spread, $0 / $3.5 / $7 per lot, $0 / $0.10 / $0.20 slippage). This is a separate research module from Task Z1's `nick_hft` (1-minute pullback-into-structure scalper). Do not change the 15-minute default and do not arm the broker.

**Acceptance criteria:**
- [x] Separate strategy module, off by default (`SCALPER_ENABLED_DEFAULT` is false); live path untouched
- [x] Declared parameter grid and variant count logged; fills at bid/ask; reversal closes then opens the opposite side
- [x] Report each variant against the current 15-minute default; if none are profitable after realistic costs, say so plainly
- [x] 1-minute data is used when a complete real file is present; otherwise the finest complete real file is used and the gap is stated (prices are never invented)
- [x] Tests cover disarm, stop_out, flip timing, reverse, session filter, daily cap, commission and slippage

**Verification:**
- [x] `.venv/bin/pytest` (239 passed), `.venv/bin/ruff check src tests` (17), `.venv/bin/mypy` (8, all in historical_backtest.py): no new errors vs the 632c37f baseline (17 ruff, 8 mypy)

**Dependencies:** none (research; uses the current-year Dukascopy file)
**Files likely touched:** `src/ashtar_bot/scalper_strategy.py`, `tests/test_scalper_strategy.py`, `scripts/run_scalper_reversal.py`, `scripts/download_dukascopy_m1.py`, `reports/scalper_reversal.md`, `tasks/todo.md`
**Estimated scope:** M

## Task R7: 1-minute moving-average confluence (research)
Claimed: Grok (grok/m1-ma-confluence)

**Description:** User asked to "use the moving average multiple in the bot and if there is confluence on the one minute ... take a trade". Test multi-timeframe MA stacks (EMA 25/50 1h; EMA 9/21/50, SMA 20/50/100 and NWE midline on 15m/5m/1m) as a filter on the default entries and as standalone entries, on the partial Dukascopy 1-minute cache and a full-year 5-minute proxy; also sweep the NWE band multiplier. Backtest research only.

**Acceptance criteria:**
- [x] Exact 1-minute coverage reported; every 1-minute comparison (baseline and hour-block included) uses the same covered weekdays
- [x] Choose on in-sample, judge on held-out; $2,000, stop_out, $0 and $7/lot, 27% halt
- [x] `reports/m1_confluence/` scripts, JSON and README; no engine-default change

**Verification:**
- [x] `.venv/bin/pytest` (287 passed after rebasing on 17189e7, which includes PR #18), `.venv/bin/ruff check src tests` (17), `.venv/bin/mypy` (8): no new errors. Full run reproduced identically three times, including after the rebase. 5-minute baseline and hour-block rows match Task R5 (held-out +$84 and +$639 after $7/lot).

**Result (2026-11-30, America/New_York):** No default change. 1-minute confluence filters cut trades sharply and none beat the hour-block default held out; standalone 1-minute MA entries lost money after spread (0 of 108 grid cells positive held out). NWE mult 2.5 stays best. Held-out 1-minute sample is only 51 days; re-run when the download completes. See `reports/m1_confluence/README.md`.

**Dependencies:** none (hour-block rows use the research gate, PR #18 not required)
**Files likely touched:** `reports/m1_confluence/*`, `tests/test_m1_confluence_sim.py`, `docs/INDICATOR_RESEARCH.md`, `tasks/todo.md`
**Estimated scope:** S

## Task D2: Commit the 1-minute gold file (data)
Claimed: Grok (grok/add-m1-data)

**Description:** Add the finished Dukascopy 1-minute XAUUSD bid/ask file (9 Nov 2025 – 8 Nov 2026) and its metadata, with a narrow `.gitignore` exception, and document coverage and gaps in `docs/DUKASCOPY_DATA.md`.

**Acceptance criteria:**
- [x] `data/dukascopy/xauusd_m1_bidask.npz` (393,120 bars, ~6 MB, single file) and `.meta.json` tracked; other `data/dukascopy/*` paths stay ignored
- [x] Gaps documented: 106 failed day-side downloads on 92 days; 189 of 260 weekdays usable; no filling

**Verification:**
- [x] `.venv/bin/pytest` (287 passed), `ruff check src tests` (17), `mypy` (8): unchanged

**Dependencies:** none
**Files likely touched:** `.gitignore`, `data/dukascopy/xauusd_m1_bidask.*`, `docs/DUKASCOPY_DATA.md`, `tasks/todo.md`
**Estimated scope:** XS

## Task R7b: Re-run the 1-minute MA-confluence study on the finished 1-minute file (research)
Claimed: Grok (grok/m1-confluence-full)

**Description:** Re-run `reports/m1_confluence/` on `data/dukascopy/xauusd_m1_bidask.npz` (Task D2) with the same in-sample window (before 2026-05-01) and a longer held-out window; add held-out start-date checks; report the days never seen in the first run separately.

**Acceptance criteria:**
- [x] Exact coverage: 189 covered weekdays 2025-11-10 to 2026-11-06; in-sample 113, held-out 76 (2026-05-04 to 2026-11-06), of which 25 new (2026-09-07 to 2026-11-06)
- [x] Every 1-minute row uses the same covered days; $0 and $7/lot; 7 held-out start dates for the default and top in-sample filters
- [x] No engine-default change unless a variant beats the default after $7 at multiple start dates (none did)

**Verification:**
- [x] `.venv/bin/pytest` (287 passed), `ruff check src tests` (17), `mypy` (8): no new errors

**Result (2026-11-30, America/New_York):** Same conclusion as R7. Hour-block default held-out +$273 after $7 on the 76 days; best in-sample filter (`fast_stack_against` + hour block) -$281 and worse at 7/7 start dates; standalone 1-minute entries 0/108 positive held-out. No default change.

**Dependencies:** Task D2
**Files likely touched:** `reports/m1_confluence/*`, `docs/INDICATOR_RESEARCH.md`, `tasks/todo.md`
**Estimated scope:** S

## Task R8: EMA grid study on 5m and 15m (research)
Claimed: Grok (grok/ema-grid-study)

**Description:** User asked how to use EMAs ("all the EMAs") to find the best trades on 5m or 15m. Attribute the default's wins and losses to EMA features (lengths 8-1585 on 5m/15m/1h/4h: side, distance, slope, pair order, crosses, alignment score, stack order, compression, bounces), search single and paired EMA filters, EMA-score sizing and EMA pullback entries, with overfitting controls (tune Nov 9 2025 - Jul 9 2026, held-out Jul 9 - Nov 8 2026, walk-forward, multi-start, permutation null), and check on NAS100 without tuning. Backtest research only.

**Acceptance criteria:**
- [x] Count of rules tried and a multiple-comparison bar reported; a candidate must win tune, held-out, most start dates and walk-forward folds after $7/lot
- [x] Compared with the hour-block default and with near_touch_atr 0.2; $0 and $7/lot; $2,000, stop_out, 27% halt
- [x] `reports/ema_grid/` scripts, JSON and README; docs note; no engine-default change unless a candidate passes (none did)

**Verification:**
- [x] `.venv/bin/pytest` (290 passed), `ruff check src tests` (17), `mypy` (8): no new errors. Default reproduces +$639 held-out (31.9 trades/mo) and +$2,953 full year after $7/lot.

**Result (2026-11-30, America/New_York):** No EMA rule passed. 0 of the screened rules beat the permutation-null bar; of 63 engine candidates per timeframe none beat the 15m default at more than 3 of 7 held-out starts; clean walk-forward picks lost to the default in 4 of 4 folds (15m). 5m entries lose money; EMA pullback entries lose held-out. The existing 1h EMA 25/50 filter is the EMA that matters. See `reports/ema_grid/README.md`.

**Dependencies:** none
**Files likely touched:** `reports/ema_grid/*`, `tests/test_ema_grid_features.py`, `docs/INDICATOR_RESEARCH.md`, `tasks/todo.md`
**Estimated scope:** M

## Task R1: More trades that still beat the current rule out of sample (research)
Claimed: Grok (grok/more-trades-r1)

**Description:** The refinement loop's "R1" track: find rule changes that take more trades per month and still beat the current engine default (hour block 0/2/8/20, Task R6) on data they were not chosen on. Backtest research only; nothing touches the live path, the arming gate or any broker. Task R5 covered this against the pre-R6 default; this re-runs it against the hour-block default, adds a minimum-lot rounding option (the $2,000 account skips 89 setups a year at the 0.01-lot minimum) and adds walk-forward folds.

**Declared before running (2026-12-01, America/New_York).** Reference = engine default on main (`reports/more_trades_r1/study.py: REFERENCE`, reproduces +$2,953.48 / 419 trades full year and +$639.32 / 128 held-out after $7/lot). Stage 1 grid, 11 single changes: near_touch_atr 0.20, 0.25; band_mult 2.25, 2.0; HTF bias 1h only; ema_mode E2ct, none; max_positions 2 with second position at half risk; same_bar_reentry; new off-by-default `min_lot_risk_tolerance` 1.5, 2.0. Stage 2: pairwise combinations of the top 3 stage-1 in-sample screen passers (at most 3). At most 14 variants.
- Windows: in-sample Nov 9 2025 - Jul 9 2026 (choosing); held-out Jul 9 - Nov 8 2026; 4 walk-forward folds (4-month tune, next 2-month test); prior year Nov 9 2024 - Nov 8 2025 only if the throttled download completes (never used for choosing).
- In-sample screen (for stage 2): more trades/month than the reference, higher $7/lot profit, DD <= 27%, no halt.
- Pass (plan adoption rule, adapted to the data on disk): in-sample avg R after cost and $7 profit beat the reference, DD <= 27%, no halt, full-year H2 not worse, total R higher at >= 6 of 7 in-sample starts; held-out avg R and $7 profit beat the reference with more trades/month, no halt, total R higher at >= 4 of 7 held-out starts; avg R not lower than the reference in more than 2 of 4 walk-forward test windows; prior year (if available) avg R not lower. A pass that cannot be checked on the three earlier years stays off by default (plan rule 2) and is reported for owner review.

**Acceptance criteria:**
- [x] Off-by-default `min_lot_risk_tolerance` with tests; default backtest unchanged
- [x] `reports/more_trades_r1/` script, JSON and README with IS vs held-out vs walk-forward tables, every number labelled as a backtest with its assumptions, number of variants tried
- [x] Verdict and log entries in `reports/profit_rate_log.md` and `reports/refinement_log.md`
- [ ] Prior-year check: not done (Dukascopy HTTP 503 on most requests from the box on 2026-12-01; download stopped, no bars invented)

**Verification:**
- [x] `.venv/bin/pytest` (294 passed; main 290), `ruff check src tests` (17), `mypy` (8): no new errors. Reference reproduces +$2,953.48 / 419 trades and +$639.32 / 128 held-out; study rerun gives identical JSON.

**Result (2026-12-01, America/New_York):** 12 variants tried, none passed; default unchanged. Best in-sample (`near_touch_atr 0.20`, +$1,821 vs +$1,439) lost held-out (+$523 vs +$639, avg R 0.070 vs 0.098, 0/7 held-out starts); a second half-risk position added the most trades but held-out avg R fell to 0.084 and DD rose to 22%; the walk-forward pick beat the reference in 1 of 4 test windows. Backtest numbers, assumptions in `reports/more_trades_r1/README.md`.

**Dependencies:** none
**Files likely touched:** `src/ashtar_bot/historical_backtest.py`, `tests/test_min_lot_tolerance.py`, `reports/more_trades_r1/*`, `reports/profit_rate_log.md`, `reports/refinement_log.md`, `tasks/todo.md`
**Estimated scope:** M

## Task T3: MetaTrader 5 / MetaTrader 4 trading and the black-and-white app (owner, Dec 12 2026)
Claimed: Claude (claude/metatrader)

- [x] `broker_api.Broker` interface; `Trader` drives any platform; TradeLocker moved behind `TradeLockerBroker`.
- [x] MT5 via the official MetaTrader5 package (Windows): spec from `symbol_info`, server time -> UTC, `order_check`
      then one `order_send`, magic number, filling mode from the symbol.
- [x] MT4 (and MT5 on Mac) via the AshtarBridge EA and shared files; commands run at most once and expire.
- [x] Gold symbol auto-detection for broker suffixes; settings `platform`, `mt5_*`, `mt_files_dir`; default MT5.
- [x] App: Broker tab with MT5 / MT4 / TradeLocker, "Install bridge"; whole UI redone in black and white.
- [x] Tests with a fake MT5 package and a fake EA; Windows CI checks the real package names and
      compiles AshtarBridge.mq5 with MetaEditor (0 errors, 0 warnings on Dec 12 2026).
- [ ] Compile and run AshtarBridge.mq4 in a real MT4 (no MT4 compiler in CI).
- [ ] First demo run on MT5 (Windows), MT5 (Mac, bridge) and MT4; compare the journal with MetaTrader history.
- [ ] Tradovate: not built (owner: its API costs the customer money).

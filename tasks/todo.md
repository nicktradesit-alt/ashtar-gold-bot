# Task List: GatesFX Demo Connection

Plan: `tasks/plan.md`. The standard checks for every task are `.venv/bin/pytest`, `.venv/bin/ruff check src tests` and `.venv/bin/mypy`. Tasks are ordered by dependency.

---

## Task 1: Read-only demo HTTP client and auth

**Description:** Add `src/ashtar_bot/tl_client.py` with a `ReadClient` that logs in with `POST /auth/jwt/token` (email, password, server read from `TL_EMAIL`, `TL_PASSWORD`, `TL_SERVER`), holds the access and refresh tokens in memory, refreshes before expiry, and can issue only the GET endpoints in `preflight.READ_ONLY_ENDPOINTS`. The base URL always comes from `demo_rest_base()`. The transport is injected, so tests use a fake.

**Acceptance criteria:**
- [ ] Any method other than GET, or any path outside the allowlist, raises before a socket opens
- [ ] Tokens, email and password never appear in logs, exceptions or `repr` (checked with `redact()` and a test that greps the captured logs)
- [ ] A failed refresh halts with `auth_lost`; it does not loop on login

**Verification:**
- [ ] Tests pass: `.venv/bin/pytest tests/test_tl_client.py`
- [ ] Manual check: one login against your demo, then `GET /auth/jwt/all-accounts` returns 200 (needs D2)

**Dependencies:** D2 (for the manual check only)
**Files likely touched:** `src/ashtar_bot/tl_client.py`, `tests/test_tl_client.py`, `pyproject.toml` (an HTTP library, if one isn't already a dependency)
**Estimated scope:** M

## Task 2: `/trade/config` column mapping and real GOLD instrument parsing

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

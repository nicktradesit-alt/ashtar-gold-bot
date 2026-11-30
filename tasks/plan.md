# Implementation Plan: GatesFX Demo Connection

Source spec: none. This plan is built from `README.md` ("How to connect your GatesFX demo account", "What a real GatesFX demo would still require", "Honest gaps"), `docs/REFERENCE_BEHAVIOR.md`, and the current code at commit `632c37f`.

## Overview

Take ASHTAR from a disarmed research engine to a bot that trades the GOLD M5 snapshot-band rule on a GatesFX TradeLocker **demo** account, and only a demo account. The work goes in three stages, each with a gate:

1. **Read-only connection.** Log in, read the account, instrument and history, and pass preflight against real responses.
2. **Shadow mode.** Run the live signal loop on real quotes and closed bars with no orders, and compare its signals with the GatesFX chart.
3. **Armed demo.** Place minimum-size orders with a protective stop and target, verify protection, and reconcile until the position is confirmed flat.

The live host stays rejected through Phases 1–4. Live trading is unlocked only in Phase 5 (Task 13), behind its own reviewed allowlist and the user's explicit choice.

GatesFX is the first broker, but nothing in Phases 1–4 may assume GatesFX. Hosts, server names, symbol names and instrument specs come from the TradeLocker environment and the broker's metadata, so any TradeLocker broker works the same way. Product direction: `docs/ideas/ashtar-app.md`.

## What exists today (reuse, don't rebuild)

| Piece | Where | State |
|---|---|---|
| Demo-only URL allowlist | `broker.demo_rest_base` | Done; rejects live, userinfo, ports, paths |
| Account check (`type == demo`, `ACTIVE`) | `broker.check_demo_account` | Done, fixture-tested |
| History parser (bars never marked closed) | `broker.parse_history` | Done; close confirmation missing |
| Place/modify/close response parsers, fail-closed state machine | `broker.reduce_broker_state` | Done, no transport |
| Protection verdict (stop/target ids and prices match the snapshot) | `broker._protection_verdict` | Done |
| Order preview with `qty` deliberately null | `broker.plan_demo_orders` | Done |
| Instrument parsing and risk sizing | `risk.parse_instrument`, `risk.size_by_risk` | Done, but only fed the `EXAMPLE_ONLY` fixture |
| Quote touch (ask vs lower, bid vs upper) | `touch.quote_touch` | Done |
| Paper session with feed staleness | `session.PaperBook`, `evaluate_feed` | Done; accepts only `offline` / `demo_disarmed` |
| Preflight report | `preflight.preflight` | Done, but fixture-only, never contacts |
| Hard latch | `broker.BROKER_TRANSMISSION_ENABLED = False` | Must be replaced by a demo-only arming path |
| Margin-target index persistence | `targets.py` | README says it "is meant to persist"; not implemented |

## Architecture Decisions

- **External process, not TradeLocker Studio.** The README found no documented Studio import, so the `ashtar` CLI stays the runtime and talks to the REST API.
- **Write our own thin HTTP client instead of `tradelocker.TLAPI`.** The client's constructor authenticates immediately and hardcodes a 0.01 lot assumption. A small transport keeps the allowlist, redaction and no-retry rules in our hands. The `tradelocker==0.56.2` client stays a reference for request shapes.
- **Reads and writes are separate types.** A `ReadClient` can only issue the GET endpoints in `preflight.READ_ONLY_ENDPOINTS`. An `OrderClient` exists only after the arming checks pass, and it is the only object with POST, PATCH or DELETE.
- **Arming is demo-bound and per-session.** The constant latch is replaced by an arming token that requires: a passing live preflight in the same session, the demo host, `type == demo`, a resolved lots-vs-units decision, and an explicit `--arm-demo` flag. There is no environment variable or config value that arms it, and nothing persists armed state across restarts.
- **Fail closed and never retry into a second order.** An unknown place response halts and reconciles from a snapshot. It is never resent.
- **Secrets only from the environment** (`TL_EMAIL`, `TL_PASSWORD`, `TL_SERVER`), redacted with the existing `redact()` everywhere they could be logged.

## Decisions needed before Phase 3 (human input)

| ID | Decision | How to settle it | Blocks |
|---|---|---|---|
| D1 | Which risk profile goes to the demo: the README's $100 / 2.5% profile, the backtest's $2,000 / 1% profile, or the 0.25% guarded preview | You choose. The README states all three, and they conflict. | T10 |
| D2 | Is the public API enabled for your GatesFX demo account, and what is the `TL_SERVER` name? | Ask GatesFX support, or read it off the demo login screen | T1 |
| D3 | Does order `qty` mean lots or units? | One manual minimum-size ticket in the demo platform, then compare `GET /trade/positions` with what you placed. Not from this code. | T8 |
| D4 | Which bar source GatesFX history uses (`barSource` ask/bid/trade) and whether `t` is the bar open | Read from the instrument payload (T3), then confirm in T6 | T4, T6 |

## Task List

### Phase 1: Read-only connection

- [ ] Task 1: Read-only demo HTTP client and auth
- [ ] Task 2: `/trade/config` column mapping and real GOLD instrument parsing
- [ ] Task 3: Live preflight that records redacted fixtures

### Checkpoint A: Read-only
- [ ] `ashtar preflight --live` against your demo returns account, instrument and history checks all `ok`
- [ ] The live URL is still rejected; no POST, PATCH or DELETE exists in the read client
- [ ] Redacted response fixtures are committed and the fixture tests pass offline

### Phase 2: Shadow mode (signals, no orders)

- [ ] Task 4: Closed M5 bar feed with close confirmation and grid alignment
- [ ] Task 5: Live bid/ask quote feed into `quote_touch`
- [ ] Task 6: Shadow loop and chart parity report

### Checkpoint B: Shadow
- [ ] Shadow mode runs at least 5 trading days without a crash or a stale-feed halt that wasn't real
- [ ] The parity report shows the engine's band values and touches match the GatesFX chart within one tick, or every difference is explained
- [ ] You review the parity report before arming is built

### Phase 3: Armed demo

- [ ] Task 7: Demo-only arming token replacing the constant latch
- [ ] Task 8: Order client: place with attached stop and target, no retry
- [ ] Task 9: Reconciliation loop and restart recovery
- [ ] Task 10: Live risk halts, kill switch, persisted target index

### Checkpoint C: First demo trade
- [ ] One minimum-size demo trade is observed end to end: accepted, filled, protected per snapshot, closed, confirmed flat
- [ ] Killing the process mid-position and restarting recovers the position from a snapshot and does not place a second order
- [ ] The kill switch flattens and halts

### Phase 4: Soak

- [ ] Task 11: Demo soak run and operations log

### Checkpoint D: Demo proven
- [ ] Two weeks of demo trading with every trade reconciled
- [ ] Demo results are compared with the backtest for the same dates
- [ ] You review before any product work that touches live trading

### Phase 5: Desktop product (outline; broken into tasks after Checkpoint D)

- [ ] Task 12: Multi-broker check: run preflight and shadow mode on two more TradeLocker brokers, and record their XAUUSD symbol name, instrument specs and `qty` units
- [ ] Task 13: Live environment: a reviewed live-host allowlist, unlocked only by an explicit user choice; the optional demo trial (on by default, skippable after a warning)
- [ ] Task 14: User risk settings: conservative defaults; every setting past a default shows a warning with the worst-case loss at the stop
- [ ] Task 15: Desktop shell (Tauri or Electron) bundling the engine; black-and-green interface built from the approved design; credentials in the OS keychain
- [ ] Task 16: Signed and notarized Windows and macOS installers, auto-update
- [ ] Task 17: One-time-purchase license key

### Checkpoint E: Release candidate
- [ ] Clean install on a fresh Windows and macOS machine connects to a demo account and trades end to end
- [ ] Legal consult done before taking payment

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| The API is not enabled for GatesFX demo accounts | High: blocks everything | Settle D2 first; T1 can't be verified without it |
| `qty` is lots but we send units (or the reverse): a 100× sizing error | High | D3 is settled manually before T8; the order client refuses to start without the recorded decision |
| GatesFX bars differ from Dukascopy, so signals don't match the backtest | High | T6 parity gate before arming |
| Minimum lot is too large for the risk budget, so no trade is ever taken (as in the README's 50,000-book run) | Medium | T3 reports the real minimum lot; D1 picks an account size where it fits |
| An unknown response leads to a duplicate order | High | No retry on unknown; reconcile from snapshot (already the state-machine rule) |
| The position is unprotected between fill and stop placement | Medium | Attach stop and target to the entry order; verify by snapshot; flatten if unverified |
| JWT expiry mid-session | Medium | Refresh token handling in T1; a failed refresh halts rather than re-logging in blindly |
| Rate limits | Low–Medium | Read `/trade/config` limits in T2; poll at the documented rate |

## Open Questions

- D1–D4 above.
- Should the dashboard show live demo status (read-only), or stay synthetic only? This plan keeps it synthetic unless you say otherwise.
- How long a shadow period do you want before arming? The plan assumes 5 trading days.

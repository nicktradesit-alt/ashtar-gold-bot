# AGENTS.md

Shared rules for every coding agent working on this repository (Claude, Grok, or any other). Read this file and `tasks/todo.md` before you start. `dashboard/AGENTS.md` adds rules for the Next.js dashboard.

## What this project is

ASHTAR trades GOLD (XAUUSD CFD) and the Nasdaq 100 index CFD (NAS100/US100/USTEC, name varies by broker) on any broker that runs the TradeLocker platform (GatesFX is the recommended one), using the NWE snapshot-band strategy in `src/ashtar_bot/`. The target product is a paid desktop app for Windows and macOS with a minimal black-and-white interface (owner, Dec 12 2026). The strategy was developed on gold; on Nasdaq it runs in shadow mode only until a Nasdaq backtest (Task P11) passes. Direction and scope are in `docs/ideas/ashtar-app.md`; the build plan is in `tasks/plan.md`.

Owner decision (Dec 12 2026): ASHTAR also trades on MetaTrader 5 and MetaTrader 4 (any broker, offshore
included), through `mt5_broker.py` (official MetaTrader5 package, Windows) and `mt_bridge.py` with the
AshtarBridge EA (`resources/mql/`). MetaTrader is the main platform; TradeLocker stays supported. The project
does not trade futures and does not integrate Tradovate (its API costs the customer money) or NinjaTrader.

## How agents share the work

- **One task board.** `tasks/todo.md` is the source of truth. Before starting a task, claim it on your branch by adding `Claimed: <agent> (<branch>)` under its title. Don't start a task someone else has claimed.
- **One branch per task.** Claude uses `claude/<short-task-name>`, Grok uses `grok/<short-task-name>`. Never push to `main`; the owner merges pull requests.
- **Small pull requests.** One task per PR. The description lists the task number, what changed, the verification commands and their results, and anything not verified.
- **Rebase, don't merge `main` into your branch,** and re-run the checks after rebasing.
- **Don't rewrite another agent's open work.** If you disagree with it, say so in its PR.
- **Leave a handoff note.** When you stop mid-task, update the task's checklist in `tasks/todo.md` on your branch so the next agent knows where it stopped.

## Checks every PR must pass

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check src tests
.venv/bin/mypy
cd dashboard && npm install && npx tsc --noEmit && npm run lint
```

Baseline at commit `632c37f`: 110 tests pass. `ruff` reports 17 and `mypy` reports 8 pre-existing errors (mypy's are all in `historical_backtest.py`). Don't add new ones; fixing the old ones is its own task.

Report checks honestly. If you couldn't run something (no network, no Node), say so in the PR rather than implying it passed.

## Safety rules (do not relax without a dedicated, reviewed task)

- Owner decision (Dec 5 2026): the bot may trade demo or live accounts. Real orders go only through a
  `broker_api.Broker` (`tl_trade.TradeLockerBroker`, `mt5_broker.MT5Broker`, `mt_bridge.BridgeBroker`), driven by
  `live_trader.Trader` (Task T1, T3). Live mode requires `mode: live` in the settings file and the typed `--accept-live-risk` phrase. The old preview latch `BROKER_TRANSMISSION_ENABLED` stays false.
- Only the two documented TradeLocker roots: `demo.tradelocker.com/backend-api` and `live.tradelocker.com/backend-api`. No user-typed hosts.
  MetaTrader is reached only through the local terminal (package or the EA's shared files), never a network host.
- Every order carries an absolute stop loss and take profit. Never retry an order POST; reconcile from positions instead. Keep the max-drawdown halt, daily loss limit, kill switch and size check.
- An order id is not a fill, a modify acknowledgement is not protection, and a close acknowledgement is not flat. Confirm everything from a position/order snapshot.
- Unknown broker responses fail closed and are never retried into a second order.
- Credentials come from the OS keychain or environment, never files, logs, fixtures, screenshots or chat. Use `broker.redact()` on anything that might be logged.
- Never invent broker data: contract size, lot step, minimum lot, tick value, margin and `qty` units come from the broker's instrument metadata or are refused.
- No performance or profit claims in the app, README, marketing copy or commit messages. Backtest numbers are labelled as backtests with their assumptions.
- Don't add the developer's location or country to the app, docs or metadata.
- Any TradeLocker, MT5 or MT4 broker must work; symbols are found by name pattern, never hard-coded per broker. GatesFX is the recommended broker and may be shown with the affiliate link `https://secure.gatesfx.com/links/go/4264`. Wherever that link appears, label it as an affiliate link. Never make GatesFX required, and never code GatesFX-specific behaviour into the engine.

## Code conventions

- Python 3.11+, typed, `ruff` and `mypy` clean for new code. Keep math pure and testable without a broker.
- Every new broker parser gets a fixture test with a recorded, redacted response.
- Name things after what they are (`InstrumentSpec`, `BrokerView`), not after endpoints.
- Touch only what your task needs; note other problems as suggestions in the PR.

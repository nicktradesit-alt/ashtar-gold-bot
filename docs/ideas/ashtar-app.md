# ASHTAR Desktop App

## Problem Statement

How might we turn ASHTAR into a paid Windows and macOS app with a black-and-green interface that lets anyone connect their own TradeLocker broker account and run the gold strategy, with connections that verifiably work and protection against costly mistakes?

## Recommended Direction

A desktop auto-trader for gold (XAUUSD) and the Nasdaq 100 index (NAS100) CFDs on TradeLocker brokers. All TradeLocker brokers and prop firms expose the same TradeLocker API, so one integration covers every one of them. The user picks their broker's TradeLocker environment, signs in, and the app trades automatically with the stop and target attached to each order.

**Broker choice.** The app works with any broker that runs TradeLocker. GatesFX is the recommended broker: the onboarding screen and website suggest it with the developer's affiliate link, `https://secure.gatesfx.com/links/go/4264`, clearly labelled as an affiliate link. Users who already have another TradeLocker broker pick it from the list and connect the same way. GatesFX is described as "recommended" unless GatesFX formally agrees to a sponsorship.

The existing engine (`src/ashtar_bot/`) stays the core. A desktop shell (Tauri or Electron) wraps it with the black-and-green interface, keychain-stored credentials and auto-updates. The repo's fail-closed design (documented hosts only, verified protection, no retry into a second order, snapshot-confirmed flat) is a selling point, not something to remove.

A demo trial is offered by default: the app suggests running on the user's TradeLocker demo account first and shows whether real fills matched what the app expected. The user can skip it after a clear warning. Risk settings ship with conservative defaults; the user can change them, and every setting past the default shows a warning describing the possible loss.

## Key Assumptions to Validate

- [ ] **The strategy holds up out of sample.** Current out-of-sample results are thin and there's no demo record. Test: shadow mode and weeks of demo trading (`tasks/plan.md`, Phases 2–4).
- [ ] **TradeLocker brokers allow API trading for retail accounts.** Test: confirm with GatesFX and at least two other TradeLocker brokers or prop firms, including whether access is enabled per account.
- [ ] **Prop firms on TradeLocker allow third-party bots.** Test: read the trading rules of the three largest.
- [ ] **Instrument specs differ by broker** (contract size, minimum lot, lot step, `qty` lots vs units, symbol name). Test: read instrument metadata from three brokers and confirm the app refuses to trade without it.
- [ ] **Selling software that trades customers' accounts is permitted.** Test: a short legal consult before taking payment.

## MVP Scope

In:
- Signed Windows and macOS installers with auto-update
- TradeLocker sign-in (environment, email, server), credentials in the OS keychain
- Gold (XAUUSD) and Nasdaq 100 (NAS100) CFDs, one strategy (NWE snapshot bands, 1h+4h HyperTrend filter). Nasdaq trades only after its own backtest and shadow run pass
- Automatic trading with attached stop and target, snapshot reconciliation, restart recovery
- Optional demo trial, on by default
- User-adjustable risk settings with warnings; daily loss and drawdown halts; one-click kill switch
- Black-and-green interface: connection status, live position, equity, trade log, settings
- One-time purchase with a license key

Out:
- Futures, Tradovate, NinjaTrader and any non-TradeLocker broker API
- Other symbols, multiple strategies, or user-editable strategy logic
- A cloud-hosted bot (we'd hold customers' credentials)
- Mobile apps
- Any profit or performance claims

## Not Doing (and Why)

- **Futures brokers:** a different API, a different gold contract and a re-test of the strategy. TradeLocker alone covers a wide range of brokers.
- **Hosted bot:** holding customer credentials and running their trades on our servers is a much bigger security and liability burden than a local app.
- **Strategy marketplace:** focus on making one strategy trustworthy first.
- **Profit marketing:** the backtests rest on labelled assumptions, and there is no live record.

## Open Questions

- Which desktop shell: Tauri (smaller, Rust) or Electron (bigger, all JavaScript)? It also decides how the Python engine is bundled.
- License key system: build our own or use a vendor (Lemon Squeezy, Paddle, Keygen)?
- Which TradeLocker brokers to test first after GatesFX?

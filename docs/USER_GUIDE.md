# ASHTAR user guide

ASHTAR is a desktop app that trades gold (XAUUSD) automatically on your own TradeLocker broker
account. Trading leveraged CFDs can lose all the money in your account; read the risk
disclosure in the app before you start.

## Install

- **Windows:** unzip `ASHTAR-windows.zip` and double-click `ASHTAR.exe`.
- **Mac:** unzip `ASHTAR-macos.zip` and double-click `ASHTAR`. If macOS says the developer
  can't be verified, right-click it, choose Open, then Open again.

A small window stays open while the app runs, and the ASHTAR screen opens in your web browser.
Keep the small window open while the bot trades.

## First start

1. **Accept the risk disclosure.**
2. **License:** paste the key from your purchase email.
3. **Broker connection:**
   - Sign in with your TradeLocker email, password and server name.
   - Tick "Remember me" to keep the login in your computer's keychain.
   - Choose the account, then choose Demo or Live. The type must match the account.
4. **Risk & profit settings:** start with the tested values. Every change shows a warning,
   because other values haven't been tested.
5. **Dashboard → Start trading.** For a live account, type the confirmation phrase the app
   shows you.

## While it runs

- **Trades:** one position at a time. Each is sent with its stop loss and take profit attached
  at the broker.
- **Automatic stops:**
  - after losing the daily loss limit, it stops until the next day (UTC);
  - after dropping the max-drawdown percentage from its peak, it stops until you press
    "Clear halt".
- **Kill switch:** closes the bot's trades and stops it.
- **If you close the app** or your computer sleeps, no new trades open. Open trades still have
  their stop loss and take profit at the broker.
- **Trade log:** every action the bot takes.

## Your files

Settings, the trade log and the bot's state are kept in:
- **Windows:** `%APPDATA%\ASHTAR`
- **Mac:** `~/Library/Application Support/ASHTAR`

Your password is never saved to a file.

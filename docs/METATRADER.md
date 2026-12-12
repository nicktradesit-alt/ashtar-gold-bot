# Trading with MetaTrader 5 or MetaTrader 4

ASHTAR trades gold on any broker that offers MetaTrader 5 (MT5) or MetaTrader 4 (MT4), including
offshore brokers such as GatesFX. The gold symbol is found automatically (XAUUSD, XAUUSD.m, XAUUSDm,
GOLD, GOLD#, ...); if a broker has more than one, choose it under Broker → Gold symbol.

ASHTAR runs on the same computer as MetaTrader. MetaTrader must stay open while the bot trades.
Every order is sent with its stop loss and take profit, so the broker still closes open trades if
the computer turns off.

## Which connection is used

| Your setup | How ASHTAR connects |
|---|---|
| MT5 on Windows | MetaQuotes' official Python connection (nothing to install in MT5) |
| MT5 on a Mac | The AshtarBridge EA inside MT5 |
| MT4 (Windows or Mac) | The AshtarBridge EA inside MT4 (MT4 has no Python connection) |

MT5 on Windows can also use the bridge: Settings file `mt5_connection: bridge`.

## MetaTrader 5 on Windows

1. Install MT5 from your broker and log in to your account.
2. Click **Algo Trading** in the MT5 toolbar so it turns green.
3. In ASHTAR: Broker → MetaTrader 5. Either leave the fields blank (uses the account open in MT5) or
   enter account number, password and server. Tick "remember" to keep the password in the Windows
   keychain. Connect.
4. Choose Demo or Live (it must match the account), Save, then Start on the Home tab.

## MetaTrader 4, or MetaTrader 5 on a Mac (the bridge EA)

1. Install MetaTrader from your broker (on a Mac, the MetaQuotes Mac app works) and log in.
2. In ASHTAR: Broker → **Install bridge for MetaTrader**. This copies `AshtarBridge.mq4` / `.mq5` into
   every MetaTrader it finds. (By hand: copy the file from `ashtar_bot/resources/mql/` into
   *File → Open Data Folder → MQL4 (or MQL5) → Experts*.)
3. Restart MetaTrader. It compiles the EA on start. If it shows an error, open the file in MetaEditor
   (F4) and press Compile (F7).
4. Open a gold chart (any timeframe) and drag **AshtarBridge** from the Navigator onto it.
   - MT4: tick "Allow live trading" in the EA window and turn on **AutoTrading**.
   - MT5: tick "Allow Algo Trading" and turn on **Algo Trading**.
5. In ASHTAR: Broker → MetaTrader 4 (or 5) → Connect, choose Demo or Live, Save, Start.

The EA only does what ASHTAR asks: report the account, send chart history, open a market order with a
stop loss and take profit, and close a trade. It runs each command at most once and ignores commands
older than a few seconds. Brokers that refuse stops on the opening order (market execution) get the
stops attached right after the fill; if the broker refuses them, the EA closes that trade again.

## Running 24/7 (online)

The bot only trades while MetaTrader and ASHTAR are running. To keep it running when your own
computer is off, rent a **Windows VPS** (a computer in a data centre, about $10–20 a month, paid to
the VPS company; many brokers give one free to funded accounts) and install MT5/MT4 and ASHTAR on it
exactly as above. Connect to it with Remote Desktop to check on it. ASHTAR does not host anything:
your broker login stays on your own computer or your own VPS.

## Things ASHTAR checks before trading

- Demo/Live in settings matches the account type.
- MetaTrader is connected and automated trading is allowed.
- Contract size, lot step, minimum/maximum lot, tick size and tick value come from your broker's
  symbol information. If any is missing, ASHTAR refuses to trade instead of guessing.
- Broker server time is converted to UTC from a live price (market closed = no trading).
- At least 600 bars of 15-minute history (scroll the 15m chart back if MetaTrader says it has fewer).

## Not yet verified

The MT5 and bridge code is tested against simulated terminals (tests/test_metatrader.py) and the MT5
package names are checked in CI on Windows. Run it on a demo account first and compare the trade log
with MetaTrader's history before using real money.

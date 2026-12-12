//+------------------------------------------------------------------+
//| AshtarBridge.mq4 - lets the ASHTAR app trade this MT4 account.    |
//| Attach to the GOLD chart (XAUUSD, GOLD, XAUUSD.m, ...), any       |
//| timeframe. Turn on AutoTrading and tick "Allow live trading".     |
//| It only does what the app asks: report the account, send bars,    |
//| open a market order WITH stop loss and take profit, close one.    |
//| Files: <Common>\Files\AshtarBridge\  (protocol 1, see mt_bridge.py)|
//+------------------------------------------------------------------+
#property copyright "ASHTAR"
#property version   "1.00"
#property strict

input int MagicNumber    = 2604271;
input int SlippagePoints = 30;

#define DIR "AshtarBridge\\"
string g_sym;
int    g_ticks = 0;

int OnInit()
  {
   g_sym = Symbol();
   FolderCreate("AshtarBridge", FILE_COMMON);
   if(!EventSetMillisecondTimer(250))
      return(INIT_FAILED);
   WriteState();
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason) { EventKillTimer(); }
void OnTick() {}

void OnTimer()
  {
   ProcessCommands();
   g_ticks++;
   if(g_ticks % 2 == 0)
      WriteState();
  }

string D(double v, int digits) { return(DoubleToString(v, digits)); }

bool WriteAtomic(string name, string text)
  {
   string tmp = DIR + "w_" + name;
   int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h == INVALID_HANDLE)
      return(false);
   FileWriteString(h, text);
   FileClose(h);
   return(FileMove(tmp, FILE_COMMON, DIR + name, FILE_COMMON | FILE_REWRITE));
  }

void WriteState()
  {
   RefreshRates();
   int dg = (int)MarketInfo(g_sym, MODE_DIGITS);
   string s = "protocol=1\nplatform=mt4\n";
   s += "account=" + IntegerToString(AccountNumber()) + "\n";
   s += "demo=" + (IsDemo() ? "1" : "0") + "\n";
   s += "connected=" + (IsConnected() ? "1" : "0") + "\n";
   s += "trade_allowed=" + ((IsTradeAllowed() && IsExpertEnabled()) ? "1" : "0") + "\n";
   s += "currency=" + AccountCurrency() + "\n";
   s += "leverage=" + IntegerToString(AccountLeverage()) + "\n";
   s += "equity=" + D(AccountEquity(), 2) + "\n";
   s += "balance=" + D(AccountBalance(), 2) + "\n";
   s += "symbol=" + g_sym + "\n";
   s += "bid=" + D(MarketInfo(g_sym, MODE_BID), dg) + "\n";
   s += "ask=" + D(MarketInfo(g_sym, MODE_ASK), dg) + "\n";
   s += "tick_time=" + IntegerToString((long)MarketInfo(g_sym, MODE_TIME)) + "\n";
   s += "lot_size=" + D(MarketInfo(g_sym, MODE_LOTSIZE), 4) + "\n";
   s += "lot_step=" + D(MarketInfo(g_sym, MODE_LOTSTEP), 4) + "\n";
   s += "min_lot=" + D(MarketInfo(g_sym, MODE_MINLOT), 4) + "\n";
   s += "max_lot=" + D(MarketInfo(g_sym, MODE_MAXLOT), 4) + "\n";
   s += "tick_size=" + D(MarketInfo(g_sym, MODE_TICKSIZE), 8) + "\n";
   s += "tick_value=" + D(MarketInfo(g_sym, MODE_TICKVALUE), 8) + "\n";
   s += "profit_currency=" + SymbolInfoString(g_sym, SYMBOL_CURRENCY_PROFIT) + "\n";
   s += "trade_mode=" + (SymbolInfoInteger(g_sym, SYMBOL_TRADE_MODE) == SYMBOL_TRADE_MODE_FULL ? "full" : "limited") + "\n";
   for(int i = OrdersTotal() - 1; i >= 0; i--)
     {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES))
         continue;
      if(OrderSymbol() != g_sym || OrderType() > OP_SELL)
         continue;
      s += "pos=" + IntegerToString(OrderTicket()) + "|" + IntegerToString(OrderType()) + "|" + D(OrderLots(), 3)
           + "|" + D(OrderOpenPrice(), dg) + "|" + D(OrderStopLoss(), dg) + "|" + D(OrderTakeProfit(), dg) + "\n";
     }
   s += "end=1\n";
   WriteAtomic("state.txt", s);
  }

void Respond(string id, string result, int ticket, int err, string detail)
  {
   string s = "id=" + id + "\nresult=" + result + "\nticket=" + IntegerToString(ticket)
              + "\nerror=" + IntegerToString(err) + "\ndetail=" + detail + "\nend=1\n";
   WriteAtomic("resp_" + id + ".txt", s);
  }

void ProcessCommands()
  {
   string fname;
   string names[];
   int n = 0;
   long h = FileFindFirst(DIR + "cmd_*.txt", fname, FILE_COMMON);
   if(h == INVALID_HANDLE)
      return;
   do
     {
      ArrayResize(names, n + 1);
      names[n] = fname;
      n++;
     }
   while(FileFindNext(h, fname));
   FileFindClose(h);
   for(int i = 0; i < n; i++)
      HandleCommand(names[i]);
  }

void HandleCommand(string fname)
  {
   string path = (StringFind(fname, "\\") >= 0) ? fname : DIR + fname;
   int h = FileOpen(path, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h == INVALID_HANDLE)
      return;
   string id = "", action = "", side = "", ticket = "";
   double lots = 0, sl = 0, tp = 0;
   long expires = 0;
   int count = 0;
   while(!FileIsEnding(h))
     {
      string line = FileReadString(h);
      int eq = StringFind(line, "=");
      if(eq <= 0)
         continue;
      string k = StringSubstr(line, 0, eq);
      string v = StringSubstr(line, eq + 1);
      if(k == "id") id = v;
      else if(k == "action") action = v;
      else if(k == "side") side = v;
      else if(k == "lots") lots = StringToDouble(v);
      else if(k == "sl") sl = StringToDouble(v);
      else if(k == "tp") tp = StringToDouble(v);
      else if(k == "ticket") ticket = v;
      else if(k == "expires") expires = StringToInteger(v);
      else if(k == "count") count = (int)StringToInteger(v);
     }
   FileClose(h);
   if(!FileDelete(path, FILE_COMMON))
      return;                       // never act on a command we could not remove (runs at most once)
   if(id == "")
      return;
   if((long)TimeGMT() > expires)
     {
      Respond(id, "expired", 0, 0, "command expired");
      return;
     }
   if(action == "open")
      DoOpen(id, side, lots, sl, tp);
   else if(action == "close")
      DoClose(id, (int)StringToInteger(ticket));
   else if(action == "bars")
      DoBars(id, count);
   else
      Respond(id, "rejected", 0, 0, "unknown action");
  }

void DoOpen(string id, string side, double lots, double sl, double tp)
  {
   if(side != "buy" && side != "sell")
     {
      Respond(id, "rejected", 0, 0, "bad side");
      return;
     }
   if(sl <= 0 || tp <= 0)
     {
      Respond(id, "rejected", 0, 0, "stop and target required");
      return;
     }
   if(!IsTradeAllowed())
     {
      Respond(id, "rejected", 0, 0, "trading not allowed");
      return;
     }
   RefreshRates();
   int dg = (int)MarketInfo(g_sym, MODE_DIGITS);
   int type = (side == "buy") ? OP_BUY : OP_SELL;
   double price = (type == OP_BUY) ? MarketInfo(g_sym, MODE_ASK) : MarketInfo(g_sym, MODE_BID);
   sl = NormalizeDouble(sl, dg);
   tp = NormalizeDouble(tp, dg);
   bool market = (SymbolInfoInteger(g_sym, SYMBOL_TRADE_EXEMODE) == SYMBOL_TRADE_EXECUTION_MARKET);
   ResetLastError();
   int ticket;
   if(!market)
     {
      ticket = OrderSend(g_sym, type, lots, price, SlippagePoints, sl, tp, "ashtar", MagicNumber, 0, clrNONE);
      if(ticket < 0)
         Respond(id, "rejected", 0, GetLastError(), "OrderSend failed");
      else
         Respond(id, "accepted", ticket, 0, "");
      return;
     }
   // Market-execution brokers refuse stops on the opening order: open, attach stops at once,
   // and close the trade again if the stops cannot be attached.
   ticket = OrderSend(g_sym, type, lots, price, SlippagePoints, 0, 0, "ashtar", MagicNumber, 0, clrNONE);
   if(ticket < 0)
     {
      Respond(id, "rejected", 0, GetLastError(), "OrderSend failed");
      return;
     }
   bool ok = false;
   for(int k = 0; k < 3 && !ok; k++)
     {
      if(OrderSelect(ticket, SELECT_BY_TICKET))
         ok = OrderModify(ticket, OrderOpenPrice(), sl, tp, 0, clrNONE);
      if(!ok)
         Sleep(200);
     }
   if(ok)
     {
      Respond(id, "accepted", ticket, 0, "stops attached after fill");
      return;
     }
   int err = GetLastError();
   bool closed = false;
   for(int k = 0; k < 3 && !closed; k++)
     {
      RefreshRates();
      if(OrderSelect(ticket, SELECT_BY_TICKET))
         closed = OrderClose(ticket, OrderLots(), (type == OP_BUY) ? MarketInfo(g_sym, MODE_BID) : MarketInfo(g_sym, MODE_ASK),
                             SlippagePoints, clrNONE);
      if(!closed)
         Sleep(200);
     }
   Respond(id, closed ? "rejected" : "unknown", ticket, err,
           closed ? "broker refused the stops; trade closed" : "broker refused the stops; close failed");
  }

void DoClose(string id, int ticket)
  {
   if(!OrderSelect(ticket, SELECT_BY_TICKET) || OrderCloseTime() != 0)
     {
      Respond(id, "rejected", ticket, 0, "no such open trade");
      return;
     }
   RefreshRates();
   double price = (OrderType() == OP_BUY) ? MarketInfo(OrderSymbol(), MODE_BID) : MarketInfo(OrderSymbol(), MODE_ASK);
   if(OrderClose(ticket, OrderLots(), price, SlippagePoints, clrNONE))
      Respond(id, "accepted", ticket, 0, "");
   else
      Respond(id, "rejected", ticket, GetLastError(), "OrderClose failed");
  }

void DoBars(string id, int count)
  {
   int avail = iBars(g_sym, PERIOD_M15);
   if(count > avail)
      count = avail;
   string tmp = DIR + "w_bars_" + id + ".csv";
   int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h == INVALID_HANDLE)
     {
      Respond(id, "rejected", 0, GetLastError(), "cannot write bars");
      return;
     }
   int dg = (int)MarketInfo(g_sym, MODE_DIGITS);
   for(int i = count - 1; i >= 0; i--)
      FileWriteString(h, IntegerToString((long)iTime(g_sym, PERIOD_M15, i)) + "," + D(iOpen(g_sym, PERIOD_M15, i), dg) + ","
                      + D(iHigh(g_sym, PERIOD_M15, i), dg) + "," + D(iLow(g_sym, PERIOD_M15, i), dg) + ","
                      + D(iClose(g_sym, PERIOD_M15, i), dg) + "\n");
   FileClose(h);
   if(!FileMove(tmp, FILE_COMMON, DIR + "bars_" + id + ".csv", FILE_COMMON | FILE_REWRITE))
     {
      Respond(id, "rejected", 0, GetLastError(), "cannot publish bars");
      return;
     }
   Respond(id, "done", 0, 0, IntegerToString(count));
  }
//+------------------------------------------------------------------+

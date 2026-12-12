//+------------------------------------------------------------------+
//| AshtarBridge.mq5 - lets the ASHTAR app trade this MT5 account.    |
//| Attach to the GOLD chart (XAUUSD, GOLD, XAUUSD.m, ...), any       |
//| timeframe. Turn on "Algo Trading" and tick "Allow Algo Trading".  |
//| It only does what the app asks: report the account, send bars,    |
//| open a market order WITH stop loss and take profit, close one.    |
//| Files: <Common>\Files\AshtarBridge\  (protocol 1, see mt_bridge.py)|
//+------------------------------------------------------------------+
#property copyright "ASHTAR"
#property version   "1.00"

#include <Trade/Trade.mqh>

input int MagicNumber    = 2604271;
input int SlippagePoints = 30;

#define DIR "AshtarBridge\\"
string g_sym;
int    g_ticks = 0;
CTrade g_trade;

int OnInit()
  {
   g_sym = _Symbol;
   g_trade.SetExpertMagicNumber(MagicNumber);
   g_trade.SetDeviationInPoints(SlippagePoints);
   g_trade.SetTypeFillingBySymbol(g_sym);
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
   int dg = (int)SymbolInfoInteger(g_sym, SYMBOL_DIGITS);
   MqlTick tk;
   if(!SymbolInfoTick(g_sym, tk))
      return;
   bool allowed = TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) && MQLInfoInteger(MQL_TRADE_ALLOWED)
                  && AccountInfoInteger(ACCOUNT_TRADE_EXPERT);
   double tv = SymbolInfoDouble(g_sym, SYMBOL_TRADE_TICK_VALUE_LOSS);
   if(tv <= 0)
      tv = SymbolInfoDouble(g_sym, SYMBOL_TRADE_TICK_VALUE);
   string s = "protocol=1\nplatform=mt5\n";
   s += "account=" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + "\n";
   s += "demo=" + (AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_REAL ? "0" : "1") + "\n";
   s += "connected=" + (TerminalInfoInteger(TERMINAL_CONNECTED) ? "1" : "0") + "\n";
   s += "trade_allowed=" + (allowed ? "1" : "0") + "\n";
   s += "currency=" + AccountInfoString(ACCOUNT_CURRENCY) + "\n";
   s += "leverage=" + IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE)) + "\n";
   s += "equity=" + D(AccountInfoDouble(ACCOUNT_EQUITY), 2) + "\n";
   s += "balance=" + D(AccountInfoDouble(ACCOUNT_BALANCE), 2) + "\n";
   s += "symbol=" + g_sym + "\n";
   s += "bid=" + D(tk.bid, dg) + "\n";
   s += "ask=" + D(tk.ask, dg) + "\n";
   s += "tick_time=" + IntegerToString((long)tk.time) + "\n";
   s += "lot_size=" + D(SymbolInfoDouble(g_sym, SYMBOL_TRADE_CONTRACT_SIZE), 4) + "\n";
   s += "lot_step=" + D(SymbolInfoDouble(g_sym, SYMBOL_VOLUME_STEP), 4) + "\n";
   s += "min_lot=" + D(SymbolInfoDouble(g_sym, SYMBOL_VOLUME_MIN), 4) + "\n";
   s += "max_lot=" + D(SymbolInfoDouble(g_sym, SYMBOL_VOLUME_MAX), 4) + "\n";
   s += "tick_size=" + D(SymbolInfoDouble(g_sym, SYMBOL_TRADE_TICK_SIZE), 8) + "\n";
   s += "tick_value=" + D(tv, 8) + "\n";
   s += "profit_currency=" + SymbolInfoString(g_sym, SYMBOL_CURRENCY_PROFIT) + "\n";
   s += "trade_mode=" + (SymbolInfoInteger(g_sym, SYMBOL_TRADE_MODE) == SYMBOL_TRADE_MODE_FULL ? "full" : "limited") + "\n";
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != g_sym)
         continue;
      s += "pos=" + IntegerToString((long)t) + "|" + IntegerToString(PositionGetInteger(POSITION_TYPE)) + "|"
           + D(PositionGetDouble(POSITION_VOLUME), 3) + "|" + D(PositionGetDouble(POSITION_PRICE_OPEN), dg) + "|"
           + D(PositionGetDouble(POSITION_SL), dg) + "|" + D(PositionGetDouble(POSITION_TP), dg) + "\n";
     }
   s += "end=1\n";
   WriteAtomic("state.txt", s);
  }

void Respond(string id, string result, long ticket, long err, string detail)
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
      DoClose(id, (ulong)StringToInteger(ticket));
   else if(action == "bars")
      DoBars(id, count);
   else
      Respond(id, "rejected", 0, 0, "unknown action");
  }

string Verdict(uint rc)
  {
   if(rc == TRADE_RETCODE_DONE || rc == TRADE_RETCODE_PLACED || rc == TRADE_RETCODE_DONE_PARTIAL)
      return("accepted");
   if(rc == TRADE_RETCODE_TIMEOUT || rc == TRADE_RETCODE_CONNECTION)
      return("unknown");
   return("rejected");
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
   int dg = (int)SymbolInfoInteger(g_sym, SYMBOL_DIGITS);
   sl = NormalizeDouble(sl, dg);
   tp = NormalizeDouble(tp, dg);
   if(side == "buy")
      g_trade.Buy(lots, g_sym, 0.0, sl, tp, "ashtar");
   else
      g_trade.Sell(lots, g_sym, 0.0, sl, tp, "ashtar");
   uint rc = g_trade.ResultRetcode();
   Respond(id, Verdict(rc), (long)g_trade.ResultOrder(), (long)rc, g_trade.ResultComment());
  }

void DoClose(string id, ulong ticket)
  {
   if(!PositionSelectByTicket(ticket))
     {
      Respond(id, "rejected", (long)ticket, 0, "no such open position");
      return;
     }
   g_trade.PositionClose(ticket);
   uint rc = g_trade.ResultRetcode();
   Respond(id, Verdict(rc), (long)ticket, (long)rc, g_trade.ResultComment());
  }

void DoBars(string id, int count)
  {
   MqlRates r[];
   int got = CopyRates(g_sym, PERIOD_M15, 0, count, r);
   if(got <= 0)
     {
      Respond(id, "rejected", 0, GetLastError(), "no bars");
      return;
     }
   string tmp = DIR + "w_bars_" + id + ".csv";
   int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h == INVALID_HANDLE)
     {
      Respond(id, "rejected", 0, GetLastError(), "cannot write bars");
      return;
     }
   int dg = (int)SymbolInfoInteger(g_sym, SYMBOL_DIGITS);
   for(int i = 0; i < got; i++)   // oldest first
      FileWriteString(h, IntegerToString((long)r[i].time) + "," + D(r[i].open, dg) + "," + D(r[i].high, dg) + ","
                      + D(r[i].low, dg) + "," + D(r[i].close, dg) + "\n");
   FileClose(h);
   if(!FileMove(tmp, FILE_COMMON, DIR + "bars_" + id + ".csv", FILE_COMMON | FILE_REWRITE))
     {
      Respond(id, "rejected", 0, GetLastError(), "cannot publish bars");
      return;
     }
   Respond(id, "done", 0, 0, IntegerToString(got));
  }
//+------------------------------------------------------------------+

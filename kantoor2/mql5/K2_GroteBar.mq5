//+------------------------------------------------------------------+
//| K2_GroteBar.mq5 — KANTOOR 2 (FTMO-demo), Claude Gold Bot         |
//| Schone nabouw van 'Goud_GroteBar_2028661' (StrategyQuant X,      |
//| aangeleverd door eigenaar 21-12-2026) met ALLEEN ingebouwde      |
//| MQL5-functies (geen SqATR/SqLowest nodig). Regels = broncode,    |
//| getoetst in research/ronde39_grotebar.py (variant S).            |
//| ALLEEN DEMO: op een echt account opent hij niets.                |
//+------------------------------------------------------------------+
#property copyright "Claude Gold Bot — kantoor 2"
#property version   "1.00"
#property strict

#include <Trade/Trade.mqh>

input double InpLots        = 0.01;    // Vaste lot (0,01 = 1 ons)
input double InpBodyATR     = 1.75;    // Grote bar: body > x × ATR20
input double InpSL_ATR      = 2.3;     // Stop = x × ATR14
input double InpTP_ATR      = 1.6;     // Doel = x × ATR14
input int    InpLowestBars  = 30;      // Vervroegd uit: slot < laagste low van N candles
input int    InpMaxBars     = 12;      // Uit na N candles (0 = uit)
input long   InpMagic       = 2028661; // Magic-nummer (alleen eigen posities)
input bool   InpDemoOnly    = true;    // Veiligheid: alleen handelen op een demo-account

CTrade   trade;
datetime lastBar = 0;
datetime lastTradeDay = 0;

double TR(int i)
{
   double h = iHigh(_Symbol, PERIOD_H4, i), l = iLow(_Symbol, PERIOD_H4, i), pc = iClose(_Symbol, PERIOD_H4, i + 1);
   return MathMax(h - l, MathMax(MathAbs(h - pc), MathAbs(l - pc)));
}

double ATR(int period, int shift)      // gemiddelde true range (SMA), candle 'shift' meegeteld
{
   double s = 0;
   for(int i = shift; i < shift + period; i++) s += TR(i);
   return s / period;
}

double LowestLow(int n, int shift)
{
   double m = DBL_MAX;
   for(int i = shift; i < shift + n; i++) m = MathMin(m, iLow(_Symbol, PERIOD_H4, i));
   return m;
}

bool MyPosition(ulong &ticket, datetime &opened)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0 || !PositionSelectByTicket(t)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      ticket = t;
      opened = (datetime)PositionGetInteger(POSITION_TIME);
      return true;
   }
   return false;
}

int OnInit()
{
   if(_Period != PERIOD_H4) { Alert("K2_GroteBar: zet de grafiek op H4."); return INIT_PARAMETERS_INCORRECT; }
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(50);
   Print("K2_GroteBar gestart op ", _Symbol, " · account ", AccountInfoInteger(ACCOUNT_LOGIN),
         " · demo=", (AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO));
   return INIT_SUCCEEDED;
}

void OnTick()
{
   datetime bar = iTime(_Symbol, PERIOD_H4, 0);
   if(bar == lastBar) return;                 // alleen bij opening van een nieuwe H4-candle
   if(Bars(_Symbol, PERIOD_H4) < InpLowestBars + 40) return;
   lastBar = bar;

   ulong ticket; datetime opened;
   if(MyPosition(ticket, opened))
   {
      double c1 = iClose(_Symbol, PERIOD_H4, 1);
      int held = iBarShift(_Symbol, PERIOD_H4, opened);           // aantal candles sinds instap
      bool exitLow  = c1 < LowestLow(InpLowestBars, 2);
      bool exitTime = (InpMaxBars > 0 && held >= InpMaxBars);
      if(exitLow || exitTime)
      {
         if(trade.PositionClose(ticket))
            Print("K2_GroteBar: positie gesloten (", exitLow ? "slot onder laagste low" : "tijdslimiet", ")");
      }
      return;
   }

   if(InpDemoOnly && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
   {
      Print("K2_GroteBar: geen demo-account → geen orders (veiligheid).");
      return;
   }
   MqlDateTime d; TimeToStruct(bar, d); d.hour = 0; d.min = 0; d.sec = 0;
   datetime day = StructToTime(d);
   if(day == lastTradeDay) return;            // max 1 trade per dag

   double o1 = iOpen(_Symbol, PERIOD_H4, 1), c1 = iClose(_Symbol, PERIOD_H4, 1);
   double atr20 = ATR(20, 1), atr14 = ATR(14, 1);
   if(atr20 <= 0 || atr14 <= 0) return;
   if(c1 - o1 <= InpBodyATR * atr20) return; // geen grote stijgende bar

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   int dg = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   double sl = NormalizeDouble(ask - InpSL_ATR * atr14, dg);
   double tp = NormalizeDouble(ask + InpTP_ATR * atr14, dg);
   if(trade.Buy(InpLots, _Symbol, ask, sl, tp, "K2-GroteBar"))
   {
      lastTradeDay = day;
      Print("K2_GroteBar: KOOP ", DoubleToString(InpLots, 2), " @ ", DoubleToString(ask, dg),
            " stop ", DoubleToString(sl, dg), " doel ", DoubleToString(tp, dg));
   }
   else
      Print("K2_GroteBar: order geweigerd, code ", trade.ResultRetcode(), " ", trade.ResultRetcodeDescription());
}

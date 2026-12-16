//+------------------------------------------------------------------+
//| ClaudeGoldBot_AI.mq5                                             |
//| Toont de AI-aantekeningen van Claude Gold Bot in de MT5-grafiek. |
//| ALLEEN TEKENEN: deze indicator handelt nooit, wijzigt geen       |
//| posities en stuurt niets naar de broker.                         |
//| Bron: <Common>\Files\ClaudeGoldBot_AI_<login>.txt (door de bot). |
//+------------------------------------------------------------------+
#property copyright   "Claude Gold Bot"
#property version     "1.00"
#property description "AI-aantekeningen van Claude Gold Bot (alleen tekenen, handelt nooit)."
#property indicator_chart_window
#property indicator_plots 0

input int   MinZoomVoorTekst = 3;                 // Tekst bij markeringen vanaf zoomstand (0 = altijd, 5 = max ingezoomd)
input int   MaxTekstLengte   = 60;                // Max. tekens tekst bij een markering
input color KleurInstap      = C'168,85,247';     // Voorstel uitgevoerd
input color KleurGeweigerd   = C'124,106,153';    // Voorstel door regels tegengehouden
input color KleurNiets       = C'139,127,168';    // AI doet niets (max. 1 per uur)
input color KleurKader       = C'168,85,247';     // Notitiekader linksonder

#define PFX "CGB_AI_"

string   g_file     = "";
datetime g_lastMod  = 0;
long     g_lastZoom = -1;

//+------------------------------------------------------------------+
int OnInit()
  {
   g_file = StringFormat("ClaudeGoldBot_AI_%I64d.txt", AccountInfoInteger(ACCOUNT_LOGIN));
   EventSetTimer(5);
   Redraw(true);
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   ObjectsDeleteAll(0, PFX);
   ChartRedraw();
  }

int OnCalculate(const int rates_total, const int prev_calculated, const datetime &time[],
                const double &open[], const double &high[], const double &low[], const double &close[],
                const long &tick_volume[], const long &volume[], const int &spread[])
  {
   return(rates_total);
  }

void OnTimer()
  {
   Redraw(false);
  }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_CHART_CHANGE)
     {
      long z = ChartGetInteger(0, CHART_SCALE);
      if(z != g_lastZoom)
         Redraw(true);
     }
  }

//+------------------------------------------------------------------+
void Prep(const string nm, const color c, const string tip)
  {
   ObjectSetInteger(0, nm, OBJPROP_COLOR, c);
   ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, nm, OBJPROP_BACK, false);
   if(tip != "")
      ObjectSetString(0, nm, OBJPROP_TOOLTIP, tip);
  }

void DrawMark(const int i, const datetime t, const string act, const string st, const double conf,
              const double price, const string txt, const bool showText)
  {
   string nm = PFX + "m" + IntegerToString(i);
   color c = KleurNiets;
   if(act == "BUY" || act == "SELL")
      c = (st == "instap") ? KleurInstap : KleurGeweigerd;
   string kop = (act == "BUY" || act == "SELL")
                ? StringFormat("AI %s %.1f%s", act, conf, (st == "instap") ? "" : " x " + st)
                : "AI niets";
   string tip = kop + (txt != "" ? " | " + txt : "");
   if(!ObjectCreate(0, nm, OBJ_ARROW, 0, t, price))
      return;
   if(act == "BUY")
     {
      ObjectSetInteger(0, nm, OBJPROP_ARROWCODE, 233);
      ObjectSetInteger(0, nm, OBJPROP_ANCHOR, ANCHOR_TOP);
     }
   else if(act == "SELL")
     {
      ObjectSetInteger(0, nm, OBJPROP_ARROWCODE, 234);
      ObjectSetInteger(0, nm, OBJPROP_ANCHOR, ANCHOR_BOTTOM);
     }
   else
      ObjectSetInteger(0, nm, OBJPROP_ARROWCODE, 159);
   ObjectSetInteger(0, nm, OBJPROP_WIDTH, 2);
   Prep(nm, c, tip);
   if(!showText)
      return;
   string tn = nm + "t";
   string label = (act == "BUY" || act == "SELL") ? kop : "";
   if(txt != "")
      label = (label != "" ? label + " - " : "") + txt;
   if(label == "" || !ObjectCreate(0, tn, OBJ_TEXT, 0, t, price))
      return;
   ObjectSetString(0, tn, OBJPROP_TEXT, StringSubstr(label, 0, MaxTekstLengte));
   ObjectSetString(0, tn, OBJPROP_FONT, "Arial");
   ObjectSetInteger(0, tn, OBJPROP_FONTSIZE, 8);
   ObjectSetInteger(0, tn, OBJPROP_ANCHOR, (act == "BUY") ? ANCHOR_LEFT_UPPER : ANCHOR_LEFT_LOWER);
   Prep(tn, c, tip);
  }

void DrawLevel(const string key, const datetime t, const double price, const string title, const int style)
  {
   string nm = PFX + "p" + key;
   datetime t2 = t + 3600;
   if(!ObjectCreate(0, nm, OBJ_TREND, 0, t, price, t2, price))
      return;
   ObjectSetInteger(0, nm, OBJPROP_STYLE, style);
   ObjectSetInteger(0, nm, OBJPROP_RAY_RIGHT, false);
   ObjectSetInteger(0, nm, OBJPROP_WIDTH, 1);
   Prep(nm, KleurInstap, title);
   string tn = nm + "t";
   if(ObjectCreate(0, tn, OBJ_TEXT, 0, t2, price))
     {
      ObjectSetString(0, tn, OBJPROP_TEXT, title);
      ObjectSetString(0, tn, OBJPROP_FONT, "Arial");
      ObjectSetInteger(0, tn, OBJPROP_FONTSIZE, 8);
      ObjectSetInteger(0, tn, OBJPROP_ANCHOR, ANCHOR_LEFT);
      Prep(tn, KleurInstap, title);
     }
  }

void BoxLine(const int i, const string text, const bool head)
  {
   string nm = PFX + "b" + IntegerToString(i);
   if(!ObjectCreate(0, nm, OBJ_LABEL, 0, 0, 0))
      return;
   ObjectSetInteger(0, nm, OBJPROP_CORNER, CORNER_LEFT_LOWER);
   ObjectSetInteger(0, nm, OBJPROP_ANCHOR, ANCHOR_LEFT_LOWER);
   ObjectSetInteger(0, nm, OBJPROP_XDISTANCE, 10);
   ObjectSetInteger(0, nm, OBJPROP_YDISTANCE, 20 + i * 15);
   ObjectSetString(0, nm, OBJPROP_TEXT, StringSubstr(text, 0, 110));
   ObjectSetString(0, nm, OBJPROP_FONT, head ? "Arial Bold" : "Arial");
   ObjectSetInteger(0, nm, OBJPROP_FONTSIZE, head ? 9 : 8);
   Prep(nm, KleurKader, "");
  }

//+------------------------------------------------------------------+
void Redraw(const bool force)
  {
   if(!FileIsExist(g_file, FILE_COMMON))
     {
      ObjectsDeleteAll(0, PFX);
      BoxLine(0, "Claude Gold Bot AI: nog geen aantekeningen (" + g_file + ")", true);
      ChartRedraw();
      return;
     }
   datetime mod = (datetime)FileGetInteger(g_file, FILE_MODIFY_DATE, true);
   if(!force && mod == g_lastMod)
      return;
   int h = FileOpen(g_file, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ | FILE_SHARE_WRITE,
                    '\t', CP_UTF8);
   if(h == INVALID_HANDLE)
      return;                       // bot schrijft net; volgende ronde opnieuw
   g_lastMod  = mod;
   g_lastZoom = ChartGetInteger(0, CHART_SCALE);
   bool showText = (MinZoomVoorTekst <= 0 || g_lastZoom >= MinZoomVoorTekst);

   ObjectsDeleteAll(0, PFX);
   string notes[];
   int nNotes = 0, nMarks = 0;
   string updated = "";
   while(!FileIsEnding(h))
     {
      string line = FileReadString(h);
      string f[];
      int k = StringSplit(line, '\t', f);
      if(k < 2)
         continue;
      if(f[0] == "H")
         updated = f[1];
      else if(f[0] == "M" && k >= 6)
         DrawMark(nMarks++, (datetime)StringToInteger(f[1]), f[2], f[3], StringToDouble(f[4]),
                  StringToDouble(f[5]), (k >= 7) ? f[6] : "", showText);
      else if(f[0] == "P" && k >= 7)
        {
         datetime t = (datetime)StringToInteger(f[1]);
         DrawLevel("in", t, StringToDouble(f[3]), "AI-plan " + f[2] + " (" + f[6] + ")", STYLE_DOT);
         DrawLevel("sl", t, StringToDouble(f[4]), "AI SL", STYLE_DASH);
         DrawLevel("tp", t, StringToDouble(f[5]), "AI TP", STYLE_DASH);
        }
      else if(f[0] == "N" && k >= 3)
        {
         ArrayResize(notes, nNotes + 1);
         notes[nNotes++] = f[1] + "  " + f[2];
        }
     }
   FileClose(h);

   // kader linksonder: nieuwste notitie onderaan, kop erboven
   int row = 0;
   for(int i = nNotes - 1; i >= 0; i--)
      BoxLine(row++, notes[nNotes - 1 - i], false);
   BoxLine(row, "AI-aantekeningen Claude Gold Bot" + (updated != "" ? " - bijgewerkt " + updated : ""), true);
   ChartRedraw();
  }
//+------------------------------------------------------------------+

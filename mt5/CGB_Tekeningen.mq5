//+------------------------------------------------------------------+
//| CGB_Tekeningen.mq5 — Claude Gold Bot                              |
//| Schrijft de tekeningen (lijnen, zones, tekst) van DEZE grafiek    |
//| naar Common\Files\cgb_tekeningen.json, zodat de bot ze aan je     |
//| handmatige trades kan koppelen. ALLEEN LEZEN: plaatst GEEN orders.|
//+------------------------------------------------------------------+
#property copyright   "Claude Gold Bot"
#property version     "1.00"
#property description "Exporteert grafiektekeningen voor de Claude Gold Bot. Plaatst geen orders."

input int IntervalSeconden = 60;   // hoe vaak opslaan (ook direct bij elke wijziging)

string Esc(string s)
  {
   StringReplace(s, "\\", "\\\\");
   StringReplace(s, "\"", "\\\"");
   StringReplace(s, "\r", " ");
   StringReplace(s, "\n", " ");
   StringReplace(s, "\t", " ");
   return s;
  }

string TypeNaam(long t)
  {
   switch((int)t)
     {
      case OBJ_HLINE:      return "horizontale_lijn";
      case OBJ_VLINE:      return "verticale_lijn";
      case OBJ_TREND:      return "trendlijn";
      case OBJ_RECTANGLE:  return "rechthoek";
      case OBJ_TEXT:       return "tekst";
      case OBJ_LABEL:      return "label";
      case OBJ_FIBO:       return "fibonacci";
      case OBJ_CHANNEL:    return "kanaal";
      case OBJ_ARROW_BUY:  return "pijl_koop";
      case OBJ_ARROW_SELL: return "pijl_verkoop";
     }
   return "type_" + IntegerToString(t);
  }

void Schrijf()
  {
   long cid = ChartID();
   int n = ObjectsTotal(cid, -1, -1);
   string j = "{\"symbool\":\"" + Esc(_Symbol) + "\",\"tijd_server\":\""
              + TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS) + "\",\"objecten\":[";
   int k = 0;
   for(int i = 0; i < n && k < 200; i++)
     {
      string nm = ObjectName(cid, i, -1, -1);
      long tp = ObjectGetInteger(cid, nm, OBJPROP_TYPE);
      double p1 = ObjectGetDouble(cid, nm, OBJPROP_PRICE, 0);
      double p2 = ObjectGetDouble(cid, nm, OBJPROP_PRICE, 1);
      datetime t1 = (datetime)ObjectGetInteger(cid, nm, OBJPROP_TIME, 0);
      datetime t2 = (datetime)ObjectGetInteger(cid, nm, OBJPROP_TIME, 1);
      string tx = ObjectGetString(cid, nm, OBJPROP_TEXT);
      if(k > 0)
         j += ",";
      j += "{\"naam\":\"" + Esc(nm) + "\",\"type\":\"" + TypeNaam(tp)
           + "\",\"prijs1\":" + DoubleToString(p1, _Digits)
           + ",\"prijs2\":" + DoubleToString(p2, _Digits)
           + ",\"tijd1\":\"" + TimeToString(t1) + "\",\"tijd2\":\"" + TimeToString(t2)
           + "\",\"tekst\":\"" + Esc(tx) + "\"}";
      k++;
     }
   j += "]}";
   int h = FileOpen("cgb_tekeningen.tmp", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON, 0, CP_UTF8);
   if(h == INVALID_HANDLE)
     {
      Print("CGB_Tekeningen: kan bestand niet openen, fout ", GetLastError());
      return;
     }
   FileWriteString(h, j);
   FileClose(h);
   if(!FileMove("cgb_tekeningen.tmp", FILE_COMMON, "cgb_tekeningen.json", FILE_COMMON | FILE_REWRITE))
      Print("CGB_Tekeningen: kan bestand niet vervangen, fout ", GetLastError());
  }

int OnInit()
  {
   ChartSetInteger(0, CHART_EVENT_OBJECT_CREATE, true);
   ChartSetInteger(0, CHART_EVENT_OBJECT_DELETE, true);
   EventSetTimer(MathMax(5, IntervalSeconden));
   Schrijf();
   Print("CGB_Tekeningen actief op ", _Symbol, " — alleen lezen, geen orders.");
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
  }

void OnTick()
  {
  }

void OnTimer()
  {
   Schrijf();
  }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_OBJECT_CREATE || id == CHARTEVENT_OBJECT_CHANGE || id == CHARTEVENT_OBJECT_DELETE
      || id == CHARTEVENT_OBJECT_DRAG || id == CHARTEVENT_OBJECT_ENDEDIT)
      Schrijf();
  }
//+------------------------------------------------------------------+

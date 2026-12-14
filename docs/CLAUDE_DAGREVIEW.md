# Claude-dagreview van de AI-poot (geplande taak, ma–za 23:17 NL, tijdens de dagpauze van de markt)

Taakverdeling (besluit eigenaar 14-12-2026): het lokale model (qwen3:8b) beslist elk uur; Claude doet het denkwerk
waar het lokale model aantoonbaar tekortschiet: lessen per gemeten besluit en (zaterdag) het werkboek.

## Stappen
1. Alleen lezen: stage `C:\Claude-Gold-Bot\data\bot.sqlite` + `bot.sqlite-wal` (+ `logs\bot.log`). Kopieer naar een
   eigen map en lees daar. NOOIT `config\secrets.env` lezen. NOOIT bot.sqlite terugschrijven (live database).
2. Neem besluiten uit `ai_decisions` met `schaduw_r IS NOT NULL` en `gereflecteerd IS NOT 2`. Bekijk per besluit:
   tijd (NY), trend, `beeld.h1_slot_laatste_12`, richting, stop/doel, vertrouwen, reden, uitkomst, MFE/MAE.
3. Schrijf per besluit één les (max 200 tekens, Nederlands): concreet, toetsbaar, gekoppeld aan DEZE situatie
   (wat werkte of niet, en waarom). Geen risico-/lotadvies. Vermeld bij kleine aantallen dat het 1 meting is.
4. Zaterdag (of bij ≥15 nieuwe metingen sinds het laatste werkboek): werkboek van max 10 regels, alleen regels die de
   metingen ondersteunen. Minder dan 15 metingen → GEEN werkboek ("werkboek": null).
5. Schrijf `C:\Claude-Gold-Bot\data\claude_inbox\claude_advies.json`:
   `{"versie": "<UTC-tijd>-claude", "lessen": [{"besluit_id": n, "les": "...", "soort": "richting|timing|filter|instap|niets"}],
     "werkboek": null | {"regels": ["..."], "toelichting": "..."}}`
   Controleer na schrijven met md5. De bot leest het binnen 5 minuten in (Telegram: "Claude-advies … ingelezen").
6. Rapporteer in het Nederlands: aantallen, gemiddelde R, kalibratie (vertrouwen → resultaat), opvallende fouten van
   het lokale model, wat Claude heeft overgenomen, + voortgangsgrafiek + modeladvies. Statussen volgens CLAUDE.md.
   Nooit resultaten verzinnen; schaduwmetingen ≠ echte trades.

## Terugval
Geen Claude-lessen > 36 u of geen Claude-werkboek > 8 d → het lokale model doet het weer zelf (automatisch).

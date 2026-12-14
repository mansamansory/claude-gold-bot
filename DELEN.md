# Claude Gold Bot delen (voor de beheerder)

Niet-commercieel, alleen demo. Deelnemers handelen op hun EIGEN demo-account; hun wachtwoorden blijven op hun pc.

## Eenmalig per deelnemer
1. **Pc delen in Tailscale** — open https://login.tailscale.com/admin/machines, klik bij deze pc (100.108.13.54) op
   `…` → **Share…** → kopieer de uitnodigingslink en stuur die naar de deelnemer. Alleen DEZE pc wordt gedeeld,
   niet je telefoon of andere apparaten.
2. **Deelnemer** installeert Tailscale (tailscale.com/download), opent jouw link en accepteert met een eigen
   (gratis) Tailscale-account.
3. **Deelnemer downloadt het pakket**: http://100.108.13.54:8790/download/Claude-Gold-Bot-<versie>.zip
   (versie staat in Telegram na het bouwen) → uitpakken naar `C:\Claude-Gold-Bot` → `Claude Gold Bot.exe`.
   De installatiehulp regelt MT5 (alleen demo), Telegram, deelnemen en de gratis AI (Ollama).
4. Deelnemer zet zelf **delen** aan (installatiehulp of `/deelnemen aan`). Dan komen resultaten (zonder bedragen)
   bij jouw hub binnen; jij ziet ze in `/bewijs` onder "Hoofd-engine".

## Updates
- Na nieuwe code: Claude bouwt een nieuw pakket → jij stuurt `/publiceer <korte notitie>` in Telegram →
  deelnemers zien de update in hun app en kiezen zelf of ze installeren. Intrekken: `/publiceer intrekken`.

## Veiligheid
- Deelnemers bereiken alleen de hub (poort 8790): resultaten uploaden en pakketten downloaden. Jouw dashboard
  (poort 8765) is alleen voor apparaten van jouw eigen Tailscale-account (tailscale whois) + wachtwoord.
- Deelnemerspakket: 0,25% risico/trade, daglimiet 1%, drawdown 3%, delen UIT tot zij het aanzetten, geen geheimen
  (automatisch gecontroleerd bij het bouwen).
- Een deelnemer verwijderen: Tailscale-beheer → Machines → deze pc → Share → toegang intrekken.

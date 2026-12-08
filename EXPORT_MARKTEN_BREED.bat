@echo off
REM Onderzoek andere markten (ronde X): lange D1/H4-historie + spread van valuta, indices, olie, metalen, crypto.
REM Alleen lezen, plaatst geen orders. Start pas NA de uitrol van 11-12 (beschermt de duurtest).
REM Onbekende symboolnamen worden overgeslagen (dan staat er "Geen MT5-verbinding" of "Geen data" bij dat symbool).
cd /d "%~dp0"
call .venv\Scripts\activate.bat
for %%S in (EURUSD GBPUSD USDJPY AUDUSD USDCAD USDCHF NZDUSD EURJPY US500 NAS100 US30 GER40 UK100 JPN225 SpotCrude SpotBrent NatGas XAGUSD XPTUSD XPDUSD BTCUSD ETHUSD) do (
  echo ==== %%S ====
  python tools\export_tf.py D1 25 %%S
  python tools\export_tf.py H4 25 %%S
)
REM Echte spreads (180 dagen) voor de kostenraming:
for %%S in (XAGUSD XPTUSD EURUSD US500 NAS100 SpotCrude) do (
  python tools\export_spread.py 180 %%S
)
echo.
echo Klaar. De bestanden staan in data\history_*_D1.csv, *_H4.csv en spread_*_M1.csv.
pause

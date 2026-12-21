/* Handmatig handelen vanuit dashboard en telefoon (eigenaar 16-12-2026 18:31), compact in cTrader-stijl:
   [SELL bid] [− lot +] [BUY ask] met daaronder SL/TP in USD-afstand. Twee keer tikken = bevestigen (⚡ = één tik).
   Het dashboard legt alleen een verzoek neer; de engine voert uit met vaste controles (alleen demo, lot-plafond,
   verplichte stop-loss). Gebruik: <div id="handelbar"></div>, daarna Handel.tick(bid, ask), Handel.account(acc),
   en in de positielijst Handel.closeBtn(ticket). */
(function () {
  const LS = k => { try { return localStorage.getItem("cgb_h_" + k); } catch (e) { return null; } };
  const SS = (k, v) => { try { localStorage.setItem("cgb_h_" + k, String(v)); } catch (e) {} };
  let bid = null, ask = null, demo = null, lot = Number(LS("lot") || 0.01), sl = Number(LS("sl") || 10),
      tp = Number(LS("tp") || 15), oneClick = LS("een") === "1", armed = null, armT = null, busy = false,
      demo2 = null, kantoor = ["k1", "k2", "beide"].includes(LS("kantoor")) ? LS("kantoor") : "k1";
  const MAXLOT = 0.10;

  const css = document.createElement("style");
  css.textContent = `
  .hb{position:absolute;top:8px;left:8px;z-index:6;font:12px/1.2 Inter,system-ui,sans-serif;user-select:none;
      background:rgba(18,21,27,.92);border:1px solid #2b313b;border-radius:8px;padding:4px;box-shadow:0 4px 14px rgba(0,0,0,.35)}
  .hb .r{display:flex;gap:3px;align-items:stretch}
  .hb .bt{border:0;border-radius:5px;color:#fff;min-width:74px;padding:3px 8px;cursor:pointer;text-align:left;line-height:1.15}
  .hb .bt small{display:block;font-size:10px;opacity:.85;font-weight:600;letter-spacing:.04em}
  .hb .bt b{font-size:14px;font-variant-numeric:tabular-nums}
  .hb .sell{background:#c8383a}.hb .buy{background:#2f6fe0;text-align:right}
  .hb .bt:hover{filter:brightness(1.12)}.hb .bt:disabled{opacity:.4;cursor:not-allowed}
  .hb .bt.arm{outline:2px solid #ffd34d;animation:hbp .6s infinite alternate}
  @keyframes hbp{to{filter:brightness(1.35)}}
  .hb .vol{display:flex;flex-direction:column;align-items:center;justify-content:center;min-width:64px;color:#c9ced6}
  .hb .vol .v{display:flex;align-items:center;gap:2px}
  .hb .vol button{background:#252b34;border:0;color:#c9ced6;width:18px;height:18px;border-radius:4px;cursor:pointer;padding:0;font-size:13px;line-height:18px}
  .hb .vol input{width:38px;background:transparent;border:0;color:#fff;text-align:center;font:600 12px Inter,system-ui;-moz-appearance:textfield}
  .hb .vol .sp{font-size:10px;color:#7d8590}
  .hb .r2{display:flex;gap:6px;align-items:center;margin-top:4px;color:#8b929c;font-size:11px}
  .hb .r2 input{width:34px;background:#1d222a;border:1px solid #2b313b;color:#e6e9ee;border-radius:4px;font-size:11px;padding:1px 3px}
  .hb .r2 .t{margin-left:auto;background:#252b34;border:0;color:#8b929c;border-radius:4px;cursor:pointer;font-size:11px;padding:1px 5px}
  .hb .r2 .t.on{color:#ffd34d}
  .hb .tag{font-size:10px;padding:0 4px;border-radius:3px;background:#1f3a24;color:#6fdc8c}
  .hb .tag.bad{background:#4a1f20;color:#ff8a8a}
  .hb .msg{margin-top:3px;font-size:11px;max-width:250px;display:none}
  .hb .msg.ok{color:#6fdc8c;display:block}.hb .msg.bad{color:#ff8a8a;display:block}.hb .msg.wt{color:#c9ced6;display:block}
  .hb .kz{display:flex;gap:3px;margin-bottom:4px}
  .hb .kz button{flex:1;background:#1d222a;border:1px solid #2b313b;color:#8b929c;border-radius:5px;font-size:10px;padding:2px 4px;cursor:pointer}
  .hb .kz button.on{background:#2a2410;border-color:#d4a72c;color:#ffd34d;font-weight:600}
  .hx{background:#2a2f37;border:0;color:#c9ced6;border-radius:4px;cursor:pointer;font-size:11px;padding:1px 6px;margin-left:6px}
  .hx:hover{background:#c8383a;color:#fff}.hx.arm{background:#c8383a;color:#fff}`;
  document.head.appendChild(css);

  const root = document.getElementById("handelbar");
  if (!root) return;
  root.className = "hb";
  root.innerHTML = `<div class="kz" id="hb-kz"><button data-k="k1">K1 · Pepperstone</button><button data-k="k2">K2 · FTMO</button><button data-k="beide">Beide</button></div>
    <div class="r">
      <button class="bt sell" id="hb-s"><small>SELL</small><b id="hb-bid">—</b></button>
      <div class="vol"><div class="v"><button id="hb-m">−</button><input id="hb-l" inputmode="decimal"><button id="hb-p">+</button></div>
        <span class="sp" id="hb-sp">lot · spr —</span></div>
      <button class="bt buy" id="hb-b"><small>BUY</small><b id="hb-ask">—</b></button></div>
    <div class="r2">SL $<input id="hb-sl" inputmode="decimal"> TP $<input id="hb-tp" inputmode="decimal">
      <span class="tag" id="hb-d">DEMO</span><button class="t" id="hb-1" title="Eén tik = direct uitvoeren">⚡</button></div>
    <div class="msg" id="hb-msg"></div>`;
  const $ = id => document.getElementById(id);
  const f2 = v => v == null ? "—" : Number(v).toFixed(2);
  const setLot = v => { lot = Math.min(MAXLOT, Math.max(0.01, Math.round(v * 100) / 100)); $("hb-l").value = lot.toFixed(2); SS("lot", lot); };
  setLot(lot); $("hb-sl").value = sl; $("hb-tp").value = tp;
  $("hb-1").classList.toggle("on", oneClick);
  $("hb-m").onclick = () => setLot(lot - 0.01);
  $("hb-p").onclick = () => setLot(lot + 0.01);
  $("hb-l").onchange = e => setLot(Number(String(e.target.value).replace(",", ".")) || 0.01);
  $("hb-sl").onchange = e => { sl = Number(String(e.target.value).replace(",", ".")) || 10; SS("sl", sl); };
  $("hb-tp").onchange = e => { tp = Number(String(e.target.value).replace(",", ".")) || 0; SS("tp", tp); };
  $("hb-1").onclick = () => { oneClick = !oneClick; SS("een", oneClick ? "1" : "0"); $("hb-1").classList.toggle("on", oneClick);
    msg(oneClick ? "⚡ Eén tik voert direct uit" : "Twee tikken om te bevestigen", "wt"); };

  function msg(t, cls) { const m = $("hb-msg"); m.textContent = t; m.className = "msg " + cls; }
  function disarm() { if (armed) armed.classList.remove("arm"); armed = null; clearTimeout(armT); }
  function arm(btn, run) {
    if (oneClick || armed === btn) { disarm(); run(); return; }
    disarm(); armed = btn; btn.classList.add("arm");
    msg("Tik nogmaals om te bevestigen", "wt");
    armT = setTimeout(() => { disarm(); msg("", ""); }, 3000);
  }
  async function send(body, label) {
    if (busy) return; busy = true; msg(`${label} … verstuurd`, "wt");
    try {
      const r = await fetch("/api/handel", { method: "POST", headers: { "Content-Type": "application/json", "X-CGB": "1" },
        body: JSON.stringify(body) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.id) throw new Error(j.fout || `fout ${r.status}`);
      for (let i = 0; i < 25; i++) {
        await new Promise(res => setTimeout(res, 700));
        const x = await fetch("/api/handel/resultaat?id=" + j.id).then(r => r.json());
        if (x.status === "ok") { msg("✓ " + x.detail, "ok"); return; }
        if (x.status === "fout") { msg("✗ " + x.detail, "bad"); return; }
      }
      msg("Geen antwoord van de bot (draait hij?). Controleer de posities.", "bad");
    } catch (e) { msg("✗ " + (e.message || e), "bad"); } finally { busy = false; }
  }
  async function één(body) {                      // één verzoek → resultaattekst {ok, detail}
    const r = await fetch("/api/handel", { method: "POST", headers: { "Content-Type": "application/json", "X-CGB": "1" },
      body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok || !j.id) return { ok: false, detail: j.fout || `fout ${r.status}` };
    for (let i = 0; i < 40; i++) {               // K2 start een apart proces: iets meer geduld
      await new Promise(res => setTimeout(res, 700));
      const x = await fetch("/api/handel/resultaat?id=" + j.id).then(r => r.json()).catch(() => ({}));
      if (x.status === "ok") return { ok: true, detail: x.detail };
      if (x.status === "fout") return { ok: false, detail: x.detail };
    }
    return { ok: false, detail: (body.kantoor === "k2" ? "K2" : "K1") + ": geen antwoord (draait het?). Controleer de posities." };
  }
  async function sendMeer(bodies, label) {
    if (busy) return; busy = true; msg(`${label} … verstuurd`, "wt");
    try {
      const res = await Promise.all(bodies.map(b => één(b).catch(e => ({ ok: false, detail: String(e.message || e) }))));
      const m = $("hb-msg"); m.className = "msg " + (res.every(r => r.ok) ? "ok" : "bad");
      m.innerHTML = res.map(r => (r.ok ? "✓ " : "✗ ") + String(r.detail).replace(/[&<>]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]))).join("<br>");
    } finally { busy = false; }
  }
  const order = side => {
    const ks = kantoor === "beide" ? ["k1", "k2"] : [kantoor];
    sendMeer(ks.map(k => ({ soort: "open", side, lot, sl_usd: sl, tp_usd: tp, kantoor: k })),
             `${side} ${lot.toFixed(2)} op ${kantoor === "beide" ? "K1 + K2" : kantoor.toUpperCase()}`);
  };
  root.querySelectorAll("#hb-kz button").forEach(b => b.onclick = () => { kantoor = b.dataset.k; SS("kantoor", kantoor); disarm(); render(); });
  $("hb-s").onclick = () => arm($("hb-s"), () => order("SELL"));
  $("hb-b").onclick = () => arm($("hb-b"), () => order("BUY"));

  function render() {
    $("hb-bid").textContent = f2(bid); $("hb-ask").textContent = f2(ask);
    $("hb-sp").textContent = `lot · spr ${bid != null && ask != null ? (ask - bid).toFixed(2) : "—"}`;
    const ds = kantoor === "k1" ? [demo] : kantoor === "k2" ? [demo2] : [demo, demo2];
    const alle = ds.every(d => d === true), live = ds.some(d => d === false);
    $("hb-s").disabled = !alle; $("hb-b").disabled = !alle;
    $("hb-d").textContent = alle ? "DEMO" : live ? "LIVE: UIT" : "…";
    $("hb-d").className = "tag" + (alle ? "" : " bad");
    root.querySelectorAll("#hb-kz button").forEach(b => b.classList.toggle("on", b.dataset.k === kantoor));
  }
  window.Handel = {
    tick(b, a) { if (b != null) bid = b; if (a != null) ask = a; render(); },
    account2(acc) { if (acc && acc.demo !== undefined) demo2 = !!acc.demo; render(); },
    account(acc) { if (acc && acc.demo !== undefined) demo = !!acc.demo; if (acc && acc.bid && bid == null) { bid = acc.bid; ask = acc.ask ?? ask; } render(); },
    closeBtn(ticket, k) { const kk = k === "k2" ? "k2" : "k1";
      return `<button class="hx" title="Positie sluiten (${kk.toUpperCase()})" onclick="Handel.close(${Number(ticket)}, this, '${kk}')">✕</button>`; },
    close(ticket, btn, k) { const kk = k === "k2" ? "k2" : "k1";
      arm(btn, () => sendMeer([{ soort: "sluit", ticket, kantoor: kk }], `Sluiten ${kk.toUpperCase()} ${ticket}`)); },
  };
  render();
})();

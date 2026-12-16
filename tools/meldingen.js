/* Instapmeldingen (eigenaar 16-12-2026 18:06): banner + geluid + trilling + systeemmelding bij elke ECHT geopende
   bot-positie, met richting, instapzone, SL, TP, geldigheidsvenster en de trend. Alles demo en ONBEWEZEN.
   Gebruik: <script src="/static/meldingen.js"></script>, daarna in de laad-lus Meldingen.update(status). */
(function () {
  const KEY = "cgb_meldingen_gezien", AAN = "cgb_meldingen_aan";
  let seen = new Set(), first = true, audio = null;
  try { seen = new Set(JSON.parse(localStorage.getItem(KEY) || "[]")); } catch (e) {}
  const on = () => { try { return localStorage.getItem(AAN) !== "0"; } catch (e) { return true; } };
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...seen].slice(-200))); } catch (e) {} };
  const f2 = v => (v === null || v === undefined) ? "—" : Number(v).toFixed(2);
  const esc = t => String(t ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  const css = document.createElement("style");
  css.textContent = `#cgb-banner{position:fixed;left:8px;right:8px;top:8px;z-index:9999;display:none;border-radius:12px;
    padding:12px 14px;color:#fff;font:14px/1.35 system-ui,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.45)}
    #cgb-banner.buy{background:#0f7a2a}#cgb-banner.sell{background:#a12a2b}
    #cgb-banner b{font-size:16px}#cgb-banner .x{float:right;background:rgba(255,255,255,.2);border:0;color:#fff;
    border-radius:8px;padding:4px 10px;font-size:14px;margin-left:8px}
    #cgb-banner .w{display:block;margin-top:4px;font-size:12px;opacity:.9}
    #cgb-meldknop{border:1px solid #888;background:transparent;color:inherit;border-radius:8px;padding:4px 10px;font-size:12px;cursor:pointer}`;
  document.head.appendChild(css);
  const ban = document.createElement("div");
  ban.id = "cgb-banner";
  document.body.appendChild(ban);

  function text(m) {
    return `${m.richting} XAUUSD (${m.poot}) · instap ${f2(m.zone[0])}–${f2(m.zone[1])} · SL ${f2(m.sl)} · TP ${f2(m.tp)}` +
      ` · geldig ${m.tijd}–${m.geldig_tot} · trend kort ${m.trend_kort}, middellang ${m.trend_middellang}` +
      (m.tegen_trend ? " · LET OP: tegen de middellange trend" : "") + ` · ${m.label}`;
  }
  function beep() {
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      [0, 0.25].forEach((d, i) => {
        const o = audio.createOscillator(), g = audio.createGain();
        o.frequency.value = i ? 1046 : 784; o.connect(g); g.connect(audio.destination);
        g.gain.setValueAtTime(0.25, audio.currentTime + d); g.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + d + 0.22);
        o.start(audio.currentTime + d); o.stop(audio.currentTime + d + 0.23);
      });
    } catch (e) {}
  }
  async function system(m) {
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    const opt = { body: text(m), tag: m.id, renotify: true, requireInteraction: true };
    try {
      const reg = navigator.serviceWorker && await navigator.serviceWorker.getRegistration();
      if (reg) return reg.showNotification(`🔔 ${m.richting} XAUUSD — instapmelding`, opt);
      new Notification(`🔔 ${m.richting} XAUUSD — instapmelding`, opt);
    } catch (e) {}
  }
  function show(m) {
    ban.className = m.richting === "BUY" ? "buy" : "sell";
    ban.innerHTML = `<button class="x" onclick="this.parentNode.style.display='none'">OK</button>` +
      `<b>🔔 ${esc(m.richting)} XAUUSD · ${esc(m.poot)}</b><br>Instap ${f2(m.zone[0])} – ${f2(m.zone[1])}` +
      ` · SL ${f2(m.sl)} · TP ${f2(m.tp)}${m.rr ? ` (${m.rr}×)` : ""}<br>Geldig ${esc(m.tijd)} – ${esc(m.geldig_tot)} (NL)` +
      ` · trend kort ${esc(m.trend_kort)}, middellang ${esc(m.trend_middellang)}` +
      (m.tegen_trend ? "<br>⚠️ Tegen de middellange trend" : "") +
      `<span class="w">${esc(m.label)} — geen advies; de bot handelt dit zelf al op de demo-account.</span>`;
    ban.style.display = "block";
    beep();
    try { navigator.vibrate && navigator.vibrate([300, 150, 300]); } catch (e) {}
    system(m);
  }
  let pushState = "";
  async function push() {
    // Vergrendeld scherm: Web Push via de service worker. Vereist https + (iPhone) de app vanaf het beginscherm.
    if (!window.isSecureContext || !("serviceWorker" in navigator) || !("PushManager" in window)) {
      pushState = window.isSecureContext ? "push: open de app vanaf het beginscherm (iPhone)" : "push: alleen via het https-adres";
      return;
    }
    try {
      const info = await fetch("/api/push/sleutel").then(r => r.json());
      if (!info.beschikbaar) { pushState = "push: pc nog niet klaar"; return; }
      const reg = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
      await navigator.serviceWorker.ready;
      let sub = await reg.pushManager.getSubscription();
      if (!sub) {
        const k = info.public.replace(/-/g, "+").replace(/_/g, "/"), raw = atob(k + "=".repeat((4 - k.length % 4) % 4));
        sub = await reg.pushManager.subscribe({ userVisibleOnly: true,
          applicationServerKey: Uint8Array.from(raw, ch => ch.charCodeAt(0)) });
      }
      const r = await fetch("/api/push/abonneer", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(sub) }).then(r => r.json());
      pushState = r.ok ? "vergrendeld scherm AAN" : "push: aanmelden mislukt";
    } catch (e) { pushState = "push mislukt: " + (e && e.message ? e.message : e); }
  }
  async function enable() {
    try { localStorage.setItem(AAN, "1"); } catch (e) {}
    beep();                                                   // geluid ontgrendelen met deze klik
    if ("Notification" in window && window.isSecureContext) {
      try { await Notification.requestPermission(); } catch (e) {}
    }
    if ("Notification" in window && Notification.permission === "granted") await push();
    renderKnop();
  }
  async function test() {
    try {
      const r = await fetch("/api/push/test", { method: "POST" }).then(r => r.json());
      pushState = r.ok ? "testmelding verstuurd — vergrendel je scherm" : `test mislukt (${(r.antwoorden || []).join(",") || r.fout || "geen abonnement"})`;
    } catch (e) { pushState = "test mislukt"; }
    renderKnop();
  }
  function renderKnop() {
    const k = document.getElementById("cgb-meldknop");
    if (!k) return;
    const sys = ("Notification" in window) && window.isSecureContext
      ? (Notification.permission === "granted" ? "systeemmelding aan" : "systeemmelding: tik om toe te staan")
      : "systeemmelding niet mogelijk via dit adres (geen https)";
    k.textContent = `🔔 Meldingen: geluid + banner aan · ${sys}` + (pushState ? ` · ${pushState}` : "");
  }
  function list(ms) {
    const el = document.getElementById("cgb-meldlijst");
    if (!el) return;
    el.innerHTML = ms.length ? ms.map(m => `<div class="row"><span><b class="${m.richting === "BUY" ? "up buy" : "dn sell"}">${esc(m.richting)}</b>` +
      ` ${esc(m.poot)} ${esc(m.tijd)}–${esc(m.geldig_tot)}</span><span>${m.geldig ? "geldig" : "verlopen"}</span></div>` +
      `<div class="note" style="text-align:left">instap ${f2(m.zone[0])}–${f2(m.zone[1])} · SL ${f2(m.sl)} · TP ${f2(m.tp)}` +
      ` · trend ${esc(m.trend_kort)}/${esc(m.trend_middellang)}${m.tegen_trend ? " ⚠️" : ""}</div>`).join("")
      : `<div class="note">Nog geen instapmeldingen (laatste 6 uur).</div>`;
  }
  if ("Notification" in window && window.isSecureContext && Notification.permission === "granted")
    push().then(renderKnop);                                  // abonnement bij elke start verversen
  window.Meldingen = {
    enable, test,
    update(s) {
      const ms = (s && s.meldingen) || [];
      list(ms); renderKnop();
      for (const m of ms.slice().reverse()) {
        if (seen.has(m.id)) continue;
        seen.add(m.id);
        if (!first && m.geldig && on()) show(m);   // bij openen van de pagina geen oude meldingen afspelen
      }
      if (first) {
        first = false;
        const fresh = ms.find(m => m.geldig);
        if (fresh && on()) { ban.className = fresh.richting === "BUY" ? "buy" : "sell"; show(fresh); }
      }
      save();
    },
  };
})();

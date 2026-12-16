/* Service worker Claude Gold Bot (eigenaar 16-12-2026): toont pushmeldingen, ook als de iPhone vergrendeld is.
   Alleen tonen; een tik opent de app. Er wordt niets gehandeld vanuit een melding. */
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("push", e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = { title: "Claude Gold Bot", body: e.data ? e.data.text() : "" }; }
  e.waitUntil(self.registration.showNotification(d.title || "Claude Gold Bot", {
    body: d.body || "", tag: d.tag || undefined, data: { url: d.url || "/m" }, icon: "/icon.svg",
  }));
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || "/m";
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(cs => {
    for (const c of cs) { if ("focus" in c) { c.navigate(url); return c.focus(); } }
    return self.clients.openWindow(url);
  }));
});

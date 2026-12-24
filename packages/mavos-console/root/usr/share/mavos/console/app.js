"use strict";
// Toute donnée passe par textContent : les journaux contiennent du texte choisi par des attaquants.
const $ = id => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v != null) k === "class" ? e.className = v : e.setAttribute(k, v);
  for (const c of kids.flat()) if (c != null) e.append(c instanceof Node ? c : String(c));
  return e;
}
function s(tag, attrs, ...kids) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  e.append(...kids); return e;
}
const SEV = { critical: ["▲", "Critique"], high: ["▲", "Élevée"], medium: ["◆", "Moyenne"], low: ["●", "Faible"], info: ["●", "Info"], none: ["✔", "Aucun constat"] };
const sev = k => h("span", { class: "s " + (k === "none" ? "ok" : k) }, (SEV[k] || SEV.info).join(" "));
const flag = (ok, yes, no) => h("span", { class: "s " + (ok ? "ok" : "critical") }, ok ? "✔ " + yes : "✘ " + no);
const human = n => { n = +n || 0; for (const u of ["o", "Kio", "Mio", "Gio", "Tio"]) { if (n < 1024 || u === "Tio") return (u === "o" ? Math.round(n) : n.toFixed(1)) + " " + u; n /= 1024; } };
const when = t => t ? new Date(t).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }) : "—";
const card = (title, ...k) => h("section", { class: "card" }, title && h("h2", {}, title), ...k);
const tile = (k, v, d, extra) => h("div", { class: "card" }, h("div", { class: "k" }, k), h("div", { class: "v" }, v), d && h("div", { class: "d" }, d), extra);
const cmd = c => h("code", {}, c);
const empty = (t, c) => h("p", { class: "note" }, t, c ? " " : null, c ? cmd(c) : null);
function table(heads, rows) {
  return h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, heads.map(x => h("th", { scope: "col" }, x)))),
    h("tbody", {}, rows.map(r => h("tr", {}, r.map(c => h("td", { class: typeof c === "number" ? "num" : null }, c ?? "—")))))));
}
function meter(p) {
  return h("div", { class: "meter" }, s("svg", { viewBox: "0 0 100 6", preserveAspectRatio: "none", "aria-hidden": "true" }, s("rect", { class: "bar", width: Math.max(0, Math.min(100, p || 0)), height: 6 })));
}
function tip(ev, lines) {
  const t = $("tip"); t.replaceChildren(...lines.map(l => h("div", {}, l))); t.hidden = false;
  t.style.left = Math.min(ev.clientX + 14, innerWidth - t.offsetWidth - 8) + "px"; t.style.top = Math.max(8, ev.clientY - t.offsetHeight - 12) + "px";
}
const untip = () => { $("tip").hidden = true; };

function lineChart(points, label, unit, max) {
  const W = 600, H = 150, L = 34, B = 20;
  const pts = points.filter(p => p.y != null);
  if (pts.length < 2) return empty("Historique en cours de constitution (une mesure par minute).");
  const t0 = pts[0].t, t1 = pts.at(-1).t, top = max || Math.max(1, ...pts.map(p => p.y)) * 1.1;
  const X = t => L + (t - t0) / (t1 - t0 || 1) * (W - L - 8), Y = v => 8 + (1 - v / top) * (H - B - 8);
  const cross = s("line", { class: "cross", y1: 8, y2: H - B, visibility: "hidden" });
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${label}, dernière valeur ${pts.at(-1).y} ${unit}` });
  for (const f of [0, .5, 1]) {
    const y = Y(top * f), tx = s("text", { x: L - 6, y: y + 4, "text-anchor": "end" }); tx.textContent = Math.round(top * f);
    svg.append(s("line", { class: "axis", x1: L, x2: W - 8, y1: y, y2: y }), tx);
  }
  for (const [t, a] of [[t0, "start"], [t1, "end"]]) {
    const tx = s("text", { x: X(t), y: H - 5, "text-anchor": a }); tx.textContent = new Date(t).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }); svg.append(tx);
  }
  svg.append(s("path", { class: "line", d: "M" + pts.map(p => X(p.t).toFixed(1) + "," + Y(p.y).toFixed(1)).join("L") }), cross);
  svg.addEventListener("pointermove", ev => {
    const r = svg.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width * W;
    const p = pts.reduce((a, b) => Math.abs(X(b.t) - x) < Math.abs(X(a.t) - x) ? b : a);
    cross.setAttribute("x1", X(p.t)); cross.setAttribute("x2", X(p.t)); cross.setAttribute("visibility", "visible");
    tip(ev, [`${p.y} ${unit}`, new Date(p.t).toLocaleTimeString("fr-FR")]);
  });
  svg.addEventListener("pointerleave", () => { untip(); cross.setAttribute("visibility", "hidden"); });
  return svg;
}
function hourBars(by, hours) {
  const W = 600, H = 150, L = 34, B = 20, v = Array(hours).fill(0);
  for (const r of by) if (r.h >= 0 && r.h < hours) v[r.h] = r.n;
  const top = Math.max(1, ...v), w = (W - L - 8) / hours, now = Date.now();
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `Événements par heure, maximum ${top}` });
  svg.append(s("line", { class: "axis", x1: L, x2: W - 8, y1: H - B, y2: H - B }));
  const tx = s("text", { x: L - 6, y: 14, "text-anchor": "end" }); tx.textContent = top; svg.append(tx);
  v.forEach((n, i) => {
    const bh = n / top * (H - B - 10), g = s("rect", { x: L + i * w, y: 0, width: w, height: H - B, fill: "transparent" });
    if (n) svg.append(s("rect", { class: "bar", x: L + i * w + 1, y: H - B - bh, width: Math.max(1, w - 2), height: bh, rx: 2 }));
    g.addEventListener("pointermove", ev => tip(ev, [`${n} événement(s)`, `il y a ${hours - i} h`])); g.addEventListener("pointerleave", untip); svg.append(g);
  });
  for (const [x, t, a] of [[L, `-${hours} h`, "start"], [W - 8, "maintenant", "end"]]) { const e = s("text", { x, y: H - 5, "text-anchor": a }); e.textContent = t; svg.append(e); }
  return svg;
}
let world;
async function map(rows) {
  world ||= await (await fetch("world.json")).json();
  const svg = s("svg", { viewBox: "0 20 1000 420", role: "img", "aria-label": "Pays estimés des adresses sources" }, s("path", { class: "land", d: world.land }));
  const top = Math.max(1, ...rows.map(r => r.n));
  for (const r of rows) {
    const c = world.countries[r.country]; if (!c) continue;
    const d = s("circle", { class: "dot", cx: c[1], cy: c[2], r: 5 + 15 * Math.sqrt(r.n / top) });
    d.addEventListener("pointermove", ev => tip(ev, [c[0], `${r.n} événement(s), ${r.ips} adresse(s)`])); d.addEventListener("pointerleave", untip); svg.append(d);
  }
  return svg;
}
const countryName = c => c ? (world?.countries[c]?.[0] || c) : "—";

const api = async n => {
  const r = await fetch("/api/v1/" + n);
  if (r.status === 401) { showLogin(); throw new Error("auth"); }
  const d = await r.json(); if (!r.ok) throw new Error(d.error); return d;
};
const down = (d, c) => d.missing ? empty("Pas encore de données.", c) : d.error ? h("p", { class: "bad" }, "Collecte en échec : " + d.error) : null;

const VIEWS = {
  overview: ["Vue d'ensemble", async () => {
    const [m, sec, fw, soc, net, hist] = await Promise.all(["monitor", "security", "firewall", "soc", "network", "history"].map(api));
    if (down(m)) return [down(m, "sudo mavos console collect")];
    stampFresh(m.time);
    const pts = k => hist.metrics.map(x => ({ t: Date.parse(x.time), y: x[k] }));
    const eth = (net.interfaces || []).filter(i => i.name !== "lo");
    const hot = m.temperatures.length ? Math.max(...m.temperatures.map(t => t.celsius)) : null;
    return [
      h("div", { class: "grid" },
        tile("Score de sécurité", sec.missing || sec.score == null ? "—" : `${sec.score}/100`, sec.missing ? "aucun audit" : `${sec.coverage.done}/${sec.coverage.total} contrôles, ${when(sec.time)}`),
        tile("Pare-feu", fw.active ? "Actif" : fw.missing ? "—" : "Inactif", fw.counters ? `${fw.counters.blocked_packets} paquets bloqués` : null),
        tile("Incidents ouverts", soc.open_incidents ?? "—", soc.events != null ? `${soc.events} événements en 24 h` : null),
        tile("Alertes système", m.alerts?.length ?? 0, m.failed_units.length ? `${m.failed_units.length} service(s) en échec` : "aucun service en échec")),
      h("div", { class: "grid" },
        tile("CPU", `${m.cpu_percent} %`, `${m.cpus} cœurs, charge ${m.load[0].toFixed(2)}`, meter(m.cpu_percent)),
        tile("Mémoire", `${m.memory.percent} %`, `${human(m.memory.used)} sur ${human(m.memory.total)}`, meter(m.memory.percent)),
        tile("Température", hot == null ? "—" : `${Math.round(hot)} °C`, hot == null ? "aucun capteur exposé" : "capteur le plus chaud"),
        tile("Débit réseau", human(eth.reduce((a, i) => a + i.rx_rate, 0)) + "/s", `sortant ${human(eth.reduce((a, i) => a + i.tx_rate, 0))}/s`)),
      m.alerts?.length ? card("Alertes", h("ul", {}, m.alerts.map(a => h("li", {}, a.message)))) : null,
      h("div", { class: "grid wide" }, card("CPU (%)", lineChart(pts("cpu"), "CPU", "%", 100)), card("Mémoire (%)", lineChart(pts("memory"), "Mémoire", "%", 100))),
      h("div", { class: "grid wide" },
        card("Stockage", table(["Montage", "Type", "Utilisé", "Total", "%"], m.disks.map(d => [d.mount, d.fs, human(d.used), human(d.total), d.percent])),
          m.smart.length ? table(["Disque", "SMART"], m.smart.map(d => [d.device, d.healthy == null ? "non communiqué" : flag(d.healthy, "sain", "panne annoncée")])) : null),
        card("Processus les plus actifs", table(["PID", "Nom", "CPU %", "Mém. %"], m.top.map(p => [p.pid, p.name, p.cpu, p.mem]))))];
  }],
  security: ["Security Center", async () => {
    const [r, hist] = await Promise.all([api("security"), api("history")]);
    if (down(r)) return [down(r, "sudo mavos security audit")];
    stampFresh(r.time);
    const ST = { fail: "À corriger", unknown: "Non vérifiés", pass: "Conformes", na: "Sans objet" };
    return [
      h("div", { class: "grid" }, tile("SECURITY SCORE", r.score == null ? "—" : `${r.score}/100`, `${r.coverage.done} contrôles faits sur ${r.coverage.total}`, meter(r.score)),
        ...["critical", "high", "medium", "low"].map(k => h("div", { class: "card" }, sev(k), h("div", { class: "v" }, r.counts[k])))),
      ...Object.entries(ST).map(([k, t]) => {
        const l = r.results.filter(x => x.status === k); if (!l.length) return null;
        if (k === "fail") return card(`${t} (${l.length})`, l.map(x => h("div", { class: "finding" }, sev(x.severity), " ", h("strong", {}, x.title),
          h("p", {}, "Constat : " + x.evidence), h("p", {}, x.why), h("p", {}, "Correction : ", cmd(x.fix)))));
        return card(`${t} (${l.length})`, table(["Contrôle", "Constat"], l.map(x => [x.title, x.evidence])));
      }),
      card("Historique", hist.audits.length ? table(["Date", "Score", "Risque", "Échecs"], hist.audits.slice(-15).reverse().map(a => [when(a.time), a.score, sev(a.risk), a.failed.join(", ") || "aucun"])) : empty("Aucun audit enregistré.")),
      h("p", { class: "note" }, "Contrôles approfondis (CVE, SUID, intégrité des paquets) : ", cmd("sudo mavos security audit --deep"))];
  }],
  soc: ["SOC", async () => {
    const d = await api("soc"); if (down(d)) return [down(d, "sudo mavos soc collect")];
    stampFresh(d.time);
    const m = await map(d.by_country);
    return [
      h("div", { class: "grid" }, tile("Événements, 24 h", d.events), tile("Incidents ouverts", d.open_incidents), tile("Adresses sources", d.top_sources.length === 15 ? "15 +" : d.top_sources.length),
        h("div", { class: "card" }, h("div", { class: "k" }, "Sources de données"), Object.entries(d.sources).map(([k, v]) => h("div", {}, h("span", { class: "s " + (v ? "ok" : "off") }, v ? "✔ " : "– "), k + (v ? "" : " (inactive)"))))),
      card("Incidents", d.incidents.length ? table(["N°", "Criticité", "Statut", "Source", "Pays estimé", "Évts", "Résumé", "Dernière activité"],
        d.incidents.map(i => [i.id, sev(i.severity), i.status, i.src_ip, countryName(i.country), i.events, i.summary, when(i.updated)])) : empty("Aucun incident détecté."),
        h("p", { class: "note" }, "Changer un statut : ", cmd("sudo mavos soc incident N investigating"))),
      card("Origine estimée des événements", m, h("p", { class: "note" }, "Estimation par base GeoIP locale. Elle situe le bloc d'adresses, pas l'attaquant : VPN, proxys et machines compromises la faussent."),
        d.by_country.length ? h("details", {}, h("summary", {}, "Voir le tableau"), table(["Pays", "Événements", "Adresses"], d.by_country.map(c => [countryName(c.country), c.n, c.ips]))) : empty("Aucune adresse publique géolocalisée sur la période.")),
      h("div", { class: "grid wide" }, card("Événements par heure", hourBars(d.by_hour, d.hours)),
        card("Principales sources", d.top_sources.length ? table(["Adresse", "Pays estimé", "Évts", "Dernier"], d.top_sources.map(t => [t.src_ip, countryName(t.country), t.n, when(t.last)])) : empty("Aucune."))),
      card("Événements récents", d.recent.length ? table(["Date", "Type", "Criticité", "Source", "Cible", "Port", "Proto", "Machine", "Message"],
        d.recent.map(e => [when(e.time), e.type, sev(e.severity), e.src_ip, e.dst_ip, e.dst_port, e.proto, e.host, e.message])) : empty("Aucun événement collecté."))];
  }],
  network: ["Réseau", async () => {
    const d = await api("network"); if (down(d)) return [down(d, "sudo mavos console collect")];
    stampFresh(d.time);
    return [
      h("div", { class: "grid" }, tile("Passerelle", d.gateways[0] || "—"), tile("DNS", d.dns[0] || "—", d.dns.slice(1).join(", ")), tile("Connexions actives", d.connections.active_total), tile("Ports en écoute", d.connections.listening.length)),
      card("Interfaces", table(["Nom", "État", "Type", "VLAN", "Adresses", "Entrant", "Sortant", "Erreurs"], d.interfaces.map(i => [i.name, i.state, i.kind, i.vlan, i.addresses.join(", ") || "—", human(i.rx_rate) + "/s", human(i.tx_rate) + "/s", (i.rx_err || 0) + (i.tx_err || 0)]))),
      h("div", { class: "grid wide" }, card("Ports en écoute", table(["Proto", "Adresse", "Processus"], d.connections.listening.map(c => [c.proto, c.local, c.process]))),
        card("Routes", table(["Destination", "Passerelle", "Interface", "Métrique"], d.routes.map(r => [r.dst, r.gateway, r.dev, r.metric])))),
      card("Connexions actives", table(["Proto", "Local", "Distant", "État", "Processus"], d.connections.active.slice(0, 60).map(c => [c.proto, c.local, c.peer, c.state, c.process]))),
      h("p", { class: "note" }, "Latence et pertes : ", cmd("mavos network ping"))];
  }],
  firewall: ["Pare-feu", async () => {
    const d = await api("firewall"); if (down(d)) return [down(d, "sudo mavos console collect")];
    const c = d.config;
    return [
      h("div", { class: "grid" }, h("div", { class: "card" }, h("div", { class: "k" }, "État"), flag(d.active, "Actif", "Inactif")), tile("Entrée", c.input_policy), tile("Transfert", c.forward_policy), tile("Sortie", c.output_policy), tile("Paquets bloqués", d.counters?.blocked_packets ?? "—")),
      card("Règles", c.rules.length ? table(["N°", "Sens", "Action", "Proto", "Port", "Réseau", "Interface", "Commentaire"], c.rules.map((r, i) => [i + 1, r.direction === "out" ? "sortie" : "entrée", r.action, r.proto, r.port, r.net || "tous", r.iface || "toutes", r.comment])) : empty("Aucune ouverture : seules les réponses aux connexions sortantes entrent.")),
      h("div", { class: "grid wide" }, card("Liste noire", c.blocked.length ? c.blocked.join(", ") : empty("Vide.")), card("Liste blanche", c.trusted.length ? c.trusted.join(", ") : empty("Vide."))),
      c.forwards.length ? card("Redirections", table(["Interface", "Port", "Vers"], c.forwards.map(f => [f.iface, `${f.port}/${f.proto}`, `${f.to}:${f.to_port}`]))) : null,
      card("Commandes", h("p", {}, cmd("sudo mavos firewall allow 443 --from 192.0.2.0/24")), h("p", {}, cmd("sudo mavos firewall block 203.0.113.7")), h("p", {}, cmd("sudo mavos firewall restore FICHIER --confirm 60")))];
  }],
  services: ["Rôles et machines", async () => {
    const [r, v] = await Promise.all([api("roles"), api("virt")]);
    return [
      card("Rôles serveur", down(r) || table(["Rôle", "État", "Ports", "Contenu", "Installer"], r.map(x => [x.name, x.enabled ? Object.entries(x.services).map(([u, ok]) => h("div", {}, flag(ok, u, u + " arrêté"))) : "non installé", x.ports.map(p => p.port + "/" + p.proto).join(" ") || "—", x.summary, x.enabled ? "" : cmd("sudo mavos role add " + x.id)]))),
      card("Machines virtuelles et conteneurs", down(v) || h("div", {}, h("p", {}, flag(v.kvm, "KVM disponible", "KVM absent")), v.vms.length ? table(["Machine", "État", "CPU", "Mémoire"], v.vms.map(x => [x.name, x.state, x.cpus, x.memory])) : empty("Aucune machine virtuelle."),
        v.containers.length ? table(["Conteneur", "État", "Image"], v.containers.map(x => [x.name, x.state, x.image])) : null))];
  }],
  software: ["Logiciels", async () => {
    const d = await api("catalog"), cats = [...new Set(d.map(t => t.category))].sort(), box = h("div");
    const q = h("input", { type: "search", placeholder: "Filtrer les logiciels", "aria-label": "Filtrer les logiciels" });
    const draw = () => {
      const w = q.value.toLowerCase();
      box.replaceChildren(...cats.map(c => {
        const l = d.filter(t => t.category === c && (t.id + " " + t.summary).toLowerCase().includes(w)); if (!l.length) return "";
        return card(`${c} (${l.filter(t => t.installed).length} installés sur ${l.length})`, table(["Logiciel", "Description", "Licence", "État"], l.map(t => [t.name, t.summary, t.licence,
          t.installed ? flag(true, t.version || "installé") : t.source === "debian" ? cmd("sudo mavos software install " + t.id) : h("span", {}, h("a", { href: t.url, rel: "noreferrer", target: "_blank", class: "low" }, "Site de l'éditeur"), h("div", { class: "note" }, t.note))])));
      }));
    };
    q.addEventListener("input", draw); draw();
    return [h("p", {}, q), box];
  }, true],
};
function stampFresh(t) {
  const age = (Date.now() - Date.parse(t)) / 1000;
  $("fresh").textContent = "Données du " + when(t); $("fresh").className = age > 90000 ? "bad" : "";
}
function showLogin(msg) { $("app").hidden = true; $("login").hidden = false; $("login-error").textContent = msg || ""; $("token").focus(); }
async function login(t) {
  const r = await fetch("/api/v1/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token: t }) });
  if (!r.ok) return showLogin((await r.json()).error);
  $("token").value = ""; start();
}
let current;
async function draw(focus) {
  const k = VIEWS[location.hash.slice(1)] ? location.hash.slice(1) : "overview", [title, fn] = VIEWS[k];
  current = k; untip();
  for (const a of $("nav").children) a.getAttribute("href") === "#" + k ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  try {
    const body = await fn(); if (current !== k) return;
    $("view").replaceChildren(h("h1", {}, title), ...body.filter(Boolean));
  } catch (e) { if (e.message !== "auth") $("view").replaceChildren(h("h1", {}, title), h("p", { class: "bad" }, "Lecture impossible : " + e.message)); }
  if (focus) $("view").focus();
}
async function start() {
  let i; try { i = await api("info"); } catch (e) { if (e.message !== "auth") showLogin(e.message); return; }
  $("login").hidden = true; $("app").hidden = false;
  $("host").textContent = [i.host, i.os, i.profile && "mode " + i.profile].filter(Boolean).join(" · ");
  $("nav").replaceChildren(...Object.entries(VIEWS).map(([k, v]) => h("a", { href: "#" + k }, v[0])));
  draw();
}
addEventListener("hashchange", () => draw(true));
setInterval(() => { if (!$("app").hidden && !document.hidden && !VIEWS[current]?.[2]) draw(); }, 30000);
$("enter").addEventListener("click", () => login($("token").value));
$("token").addEventListener("keydown", e => { if (e.key === "Enter") login($("token").value); });
if (location.hash.startsWith("#token=")) { const t = location.hash.slice(7); history.replaceState(null, "", "/"); login(t); } else start();

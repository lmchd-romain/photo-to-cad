/* Client de l'API photo-to-cad (contrat du dossier server/, préfixe /api/v1).
   - Production : window.MIRE_CONFIG = { apiBase: "https://…/api/v1" } avant ce script. Session web par cookie p2c_session.
   - Sans apiBase : si la page est servie par le serveur p2c (GET healthz répond {ok: true}), l'API du même domaine est utilisée ;
     sinon (artefact, hébergement statique, ou MIRE_CONFIG.mock = true) : mode maquette, données de démonstration en mémoire. */
(function () {
  const cfg = window.MIRE_CONFIG || {};
  let base = cfg.apiBase ? cfg.apiBase.replace(/\/$/, "") : null;

  class ApiError extends Error {
    constructor(status, error, detail) { super(detail || error || "Erreur " + status); this.status = status; this.code = error; }
  }

  async function http(method, path, body) {
    const r = await fetch(base + path, {
      method, credentials: "include",
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    if (r.status === 204) return null;
    let data = null;
    try { data = await r.json(); } catch (_) { /* corps vide */ }
    if (!r.ok) throw new ApiError(r.status, data && data.error, data && data.detail);
    return data;
  }

  /* ---------- Données de démonstration ---------- */
  const DAY = 86400000, now = Date.now();
  const iso = (t) => new Date(t).toISOString();
  const RIG = { box_M: "Boîte M · 240 mm", box_S: "Boîte S · 160 mm", box_L: "Boîte L · 360 mm", sheet_A3: "Feuille A3 imprimée · 40 mm" };

  function plan12() {
    const t = [];
    for (let i = 0; i < 8; i++) t.push({ view: "orbit", tilt: 30, az: i * 45, label: `Orbite basse ${i * 45}°` });
    for (let i = 0; i < 3; i++) t.push({ view: "orbit", tilt: 60, az: 30 + i * 120, label: `Orbite haute ${30 + i * 120}°` });
    t.push({ view: "top", tilt: 90, az: 0, label: "Vue de dessus" });
    return t;
  }
  function plan7() {
    return [0, 60, 120, 180, 240, 300].map((a) => ({ view: "orbit", tilt: 35, az: a, label: `Orbite ${a}°` }))
      .concat([{ view: "top", tilt: 90, az: 0, label: "Vue de dessus" }]);
  }
  function makePhotos(pid, targets, received, t0) {
    let s = pid.length * 13;
    const j = (a) => ((s = (s * 9301 + 49297) % 233280) / 233280 - 0.5) * a;
    return targets.map((tg, i) => {
      const got = i < received;
      return {
        id: `${pid}-p${String(i + 1).padStart(2, "0")}`,
        file: `photos/${String(i + 1).padStart(3, "0")}.jpg`,
        view: tg.view, label: tg.label, width: 4032, height: 3024,
        captured_at: iso(t0 + i * 41000),
        target: { tilt_deg: tg.tilt, azimuth_rel_deg: tg.az },
        measured: got ? {
          tilt_deg: Math.round((tg.tilt + j(6)) * 10) / 10,
          roll_deg: Math.round(j(4) * 10) / 10,
          azimuth_rel_deg: Math.round(((tg.az + j(10) + 360) % 360) * 10) / 10,
        } : null,
        markers_seen: got ? Math.round(14 + Math.abs(j(18))) : 0,
        received: got,
        url: null, thumb_url: null,
      };
    });
  }
  function project(id, object, shape, rig, daysAgo, targets, received, lighting, analyzed) {
    const t0 = now - daysAgo * DAY;
    const photos = makePhotos(id, targets, received, t0);
    return {
      project_id: id, object, shape, rig, lighting,
      created_at: iso(t0), updated_at: iso(t0 + targets.length * 41000),
      status: received < targets.length ? "capturing" : "complete",
      photos: targets.length, photos_received: received, videos: 0, analyzed,
      size_bytes: received * 3.4e6, thumb_url: null, photo_list: photos,
    };
  }
  const db = {
    me: { account_id: "acc_7Q2K9", email: "vous@exemple.fr", plan: "pro", trial_ends_at: null,
      quota: { retention_days: 90, max_projects: 200, storage_bytes_used: 1.31e9, storage_bytes_max: 20e9 },
      billing: { interval: "month", renews_at: iso(now + 17 * DAY), amount_label: "— € / mois (tarif à définir)" },
      credits: { balance: 14, included_monthly: 20, included_left: 14, pack_balance: 0, renews_at: iso(now + 17 * DAY), costs: { full: 2, edit: 1 } },
      devices: [{ name: "iPhone de démonstration", app: "Capture 0.4", last_seen_at: iso(now - 2 * 3600e3) }] },
    projects: [
      project("support-etagere", "Support d'étagère", "bracket", "box_M", 0.2, plan12(), 12, "Module lumière", true),
      project("bouton-lave-linge", "Bouton de lave-linge", "knob", "box_S", 0.05, plan7(), 5, "Lumière ambiante", false),
      project("boitier-esp32", "Boîtier capteur ESP32", "case", "box_M", 2, plan12(), 12, "Module lumière", true),
      project("equerre-fixation", "Équerre de fixation", "angle", "sheet_A3", 6, plan7(), 7, "Lumière ambiante", true),
      project("pied-chaise", "Pied de chaise", "leg", "box_L", 13, plan12(), 12, "Module lumière", false),
    ],
    connections: [
      { id: "con_1", client_name: "Claude · PC atelier", created_at: iso(now - 9 * DAY), last_used_at: iso(now - 3600e3), scopes: ["projects:read", "photos:read"] },
      { id: "con_2", client_name: "Claude · portable", created_at: iso(now - 30 * DAY), last_used_at: iso(now - 21 * DAY), scopes: ["projects:read", "photos:read"] },
    ],
    invoices: [
      { id: "F-2026-011", date: iso(now - 13 * DAY), amount: "— €", status: "Payée" },
      { id: "F-2026-010", date: iso(now - 43 * DAY), amount: "— €", status: "Payée" },
    ],
    generations: [
      { id: "gen_105", project_id: "support-etagere", object: "Support d'étagère", kind: "edit", instruction: "Ajoute deux trous Ø 4,5 mm dans la patte verticale", created_at: iso(now - 0.1 * DAY), status: "done", credits: 1, deviation_mm: 0.12, via: "app", files: ["model.step", "model.stl"] },
      { id: "gen_104", project_id: "support-etagere", object: "Support d'étagère", kind: "full", instruction: null, created_at: iso(now - 0.15 * DAY), status: "done", credits: 2, deviation_mm: 0.14, via: "app", files: ["model.step", "model.stl"] },
      { id: "gen_103", project_id: "boitier-esp32", object: "Boîtier capteur ESP32", kind: "full", instruction: null, created_at: iso(now - 1.9 * DAY), status: "done", credits: 0, deviation_mm: 0.21, via: "claude", files: [] },
      { id: "gen_102", project_id: "equerre-fixation", object: "Équerre de fixation", kind: "full", instruction: null, created_at: iso(now - 5.8 * DAY), status: "done", credits: 2, deviation_mm: 0.33, via: "app", files: ["model.step", "model.stl"] },
      { id: "gen_101", project_id: "equerre-fixation", object: "Équerre de fixation", kind: "full", instruction: null, created_at: iso(now - 5.9 * DAY), status: "failed", credits: 0, deviation_mm: null, via: "app", files: [], error: "Vue de dessous manquante : reprenez une photo à 30° côté gauche." },
    ],
    measurements: {
      "support-etagere": [["Largeur", 84.0, 0.2], ["Profondeur", 42.0, 0.2], ["Hauteur", 64.0, 0.3], ["Épaisseur", 4.0, 0.1]],
      "boitier-esp32": [["Longueur", 70.1, 0.2], ["Largeur", 50.0, 0.2], ["Hauteur", 28.2, 0.3], ["Paroi", 2.0, 0.1]],
      "equerre-fixation": [["Aile A", 60.0, 0.4], ["Aile B", 60.1, 0.4], ["Épaisseur", 5.0, 0.2], ["Hauteur du renfort", 40.0, 0.5]],
      "pied-chaise": [["Section", 40.0, 0.3], ["Hauteur", 120.4, 0.6]],
    },
    session: false,
    waitlist: [],
  };
  try { db.session = sessionStorage.getItem("mire-demo-session") === "1"; } catch (_) { /* stockage indisponible */ }
  const setSession = (v) => { db.session = v; try { sessionStorage.setItem("mire-demo-session", v ? "1" : "0"); } catch (_) {} };
  const wait = (ms = 220) => new Promise((r) => setTimeout(r, ms));
  const need = () => { if (!db.session) throw new ApiError(401, "unauthenticated", "Connectez-vous pour continuer."); };
  const summary = (p) => { const { photo_list, ...rest } = p; return rest; };
  function manifest(p) {
    return {
      format: "photo-to-cad/project", version: 1, project_id: p.project_id, object: p.object,
      created_at: p.created_at, rig: { id: p.rig, boards: "boards/boards.json" }, lighting: p.lighting,
      device: { model: "iPhone de démonstration", app: "Capture 0.4" },
      photos: p.photo_list.filter((x) => x.received).map((x) => ({ file: x.file, view: x.view, label: x.label, width: x.width, height: x.height, captured_at: x.captured_at, target: x.target, measured: x.measured })),
    };
  }

  const mock = {
    async webLoginStart() { await wait(); return { code: "K7F-29Q", qr_url: "https://exemple.invalid/auth/web/K7F-29Q", expires_at: iso(Date.now() + 5 * 60e3) }; },
    async webLoginPoll() { await wait(); setSession(true); return { status: "approved" }; },
    async magicLink(email) { await wait(); return { sent: true, email }; },
    async logout() { await wait(100); setSession(false); return null; },
    async me() { await wait(120); need(); return JSON.parse(JSON.stringify(db.me)); },
    async projects() { await wait(); need(); return { projects: db.projects.map(summary) }; },
    async project(id) {
      await wait(); need();
      const p = db.projects.find((x) => x.project_id === id);
      if (!p) throw new ApiError(404, "not_found", "Ce projet n'existe plus ou a été supprimé.");
      const ms = (db.measurements[id] || []).map(([name, v, u]) => ({ name, value_mm: v, uncertainty_mm: u }));
      return { ...summary(p), manifest: manifest(p), photos: p.photo_list, measurements: p.status === "complete" ? ms : [] };
    },
    zipUrl(id) { return null; },
    async deleteProject(id) { await wait(); need(); db.projects = db.projects.filter((x) => x.project_id !== id); return null; },
    async connections() { await wait(); need(); return { connections: db.connections.slice() }; },
    async revokeConnection(id) { await wait(); need(); db.connections = db.connections.filter((c) => c.id !== id); return null; },
    async authorizeClient(client) { await wait(); need(); const c = { id: "con_" + Date.now(), client_name: client, created_at: iso(Date.now()), last_used_at: null, scopes: ["projects:read", "photos:read"] }; db.connections.unshift(c); return c; },
    async credits() { await wait(120); need(); return { ...db.me.credits }; },
    async generations(projectId) { await wait(); need(); return { generations: db.generations.filter((g) => !projectId || g.project_id === projectId) }; },
    async generate(projectId, kind, instruction) {
      await wait(500); need();
      const c = db.me.credits, cost = c.costs[kind === "edit" ? "edit" : "full"];
      if (c.balance < cost) throw new ApiError(402, "insufficient_credits", "Il ne reste plus assez de crédits. Ajoutez un pack ou attendez le renouvellement.");
      const p = db.projects.find((x) => x.project_id === projectId);
      c.balance -= cost; if (c.included_left >= cost) c.included_left -= cost; else c.pack_balance -= cost;
      const g = { id: "gen_" + Date.now(), project_id: projectId, object: p.object, kind, instruction: instruction || null, created_at: iso(Date.now()), status: "running", credits: cost, deviation_mm: null, via: "app", files: [] };
      db.generations.unshift(g);
      setTimeout(() => { g.status = "done"; g.deviation_mm = 0.1 + Math.round(Math.random() * 15) / 100; g.files = ["model.step", "model.stl"]; }, 4000);
      return g;
    },
    generationFileUrl() { return null; },
    async buyPack() { await wait(); throw new ApiError(501, "not_implemented", "L'achat de crédits n'est pas encore branché."); },
    async invoices() { await wait(); need(); return { invoices: db.invoices }; },
    async checkout() { await wait(); throw new ApiError(501, "not_implemented", "Le paiement Stripe n'est pas encore branché."); },
    async portal() { await wait(); throw new ApiError(501, "not_implemented", "Le portail de paiement Stripe n'est pas encore branché."); },
    async joinWaitlist(entry) { await wait(300); db.waitlist.push(entry); return { ok: true }; },
    // Réservé à la maquette : bascule d'offre pour voir l'espace client en Gratuit / Essai / Pro.
    async generation(id) { await wait(150); return db.generations.find((g) => g.id === id); },
    demoSetPlan(plan) { db.me.plan = plan; Object.assign(db.me.credits, plan === "free" ? { balance: 0, included_left: 0, included_monthly: 0 } : plan === "trial" ? { balance: 4, included_left: 4, included_monthly: 4 } : { balance: 14, included_left: 14, included_monthly: 20 }); db.me.credits.pack_balance = 0; db.me.trial_ends_at = plan === "trial" ? iso(Date.now() + 9 * DAY) : null; },
  };

  const real = {
    webLoginStart: () => http("POST", "/auth/web/start"),
    webLoginPoll: (code) => http("GET", "/auth/web/" + encodeURIComponent(code)),
    magicLink: (email) => http("POST", "/auth/web/magic-link", { email }),
    logout: () => http("POST", "/auth/logout"),
    me: () => http("GET", "/me"),
    projects: () => http("GET", "/projects"),
    project: (id) => http("GET", "/projects/" + encodeURIComponent(id)),
    zipUrl: (id) => base + "/projects/" + encodeURIComponent(id) + "/zip",
    deleteProject: (id) => http("DELETE", "/projects/" + encodeURIComponent(id)),
    connections: () => http("GET", "/connections"),
    revokeConnection: (id) => http("DELETE", "/connections/" + encodeURIComponent(id)),
    authorizeClient: () => { throw new ApiError(400, "oauth", "L'autorisation passe par la page OAuth du serveur."); },
    credits: () => http("GET", "/credits"),
    generations: (projectId) => http("GET", "/generations" + (projectId ? "?project_id=" + encodeURIComponent(projectId) : "")),
    generate: (projectId, kind, instruction) => http("POST", "/projects/" + encodeURIComponent(projectId) + "/generations", { kind, instruction }),
    generation: (id) => http("GET", "/generations/" + encodeURIComponent(id)),
    generationFileUrl: (id, file) => base + "/generations/" + encodeURIComponent(id) + "/files/" + encodeURIComponent(file),
    buyPack: (pack) => http("POST", "/billing/credits", { pack }),
    invoices: () => http("GET", "/billing/invoices"),
    checkout: (plan) => http("POST", "/billing/checkout", { plan }),
    portal: () => http("POST", "/billing/portal"),
    joinWaitlist: (entry) => http("POST", "/waitlist", entry),
    demoSetPlan() {},
  };

  async function detect() {
    if (base || cfg.mock) return;
    try {
      const r = await fetch("healthz", { cache: "no-store" });
      const j = r.ok && (r.headers.get("content-type") || "").includes("json") ? await r.json() : null;
      if (j && j.ok) base = new URL("api/v1", location.href.replace(/[#?].*$/, "").replace(/[^/]*$/, "")).href;
    } catch (_) { /* pas de serveur : maquette */ }
  }
  const API = (window.MireAPI = { ApiError, RIG, MOCK: true, base: null });
  API.init = async () => {
    await detect();
    Object.assign(API, base ? real : mock, { MOCK: !base, base });
    return API;
  };
})();

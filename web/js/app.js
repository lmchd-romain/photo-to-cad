/* Routeur et vues : site public (statique dans index.html) + espace client (rendu ici).
   Routes par ancre simple : #accueil, #fonctionnement, #offres, #kit, #liste, #faq (site) ;
   #connexion, #projets, #projet-<id>, #connecteur, #autoriser, #abonnement, #compte (espace client). */
(function () {
  const api = window.MireAPI, draw = window.MireRender;
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const SITE = ["accueil", "fonctionnement", "offres", "kit", "liste", "faq"];
  const landing = $("#landing"), appRoot = $("#app"), navSite = $("#nav-site"), navApp = $("#nav-app");
  let me = null;

  /* ---------- Formats ---------- */
  const fmtDate = (s) => new Date(s).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
  const fmtDateTime = (s) => new Date(s).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const ago = (s) => {
    if (!s) return "jamais";
    const m = Math.round((Date.now() - new Date(s)) / 60000);
    if (m < 2) return "à l'instant";
    if (m < 60) return `il y a ${m} min`;
    const h = Math.round(m / 60); if (h < 24) return `il y a ${h} h`;
    const d = Math.round(h / 24); return d === 1 ? "hier" : `il y a ${d} jours`;
  };
  const bytes = (n) => n >= 1e9 ? (n / 1e9).toLocaleString("fr-FR", { maximumFractionDigits: 1 }) + " Go" : Math.round(n / 1e6).toLocaleString("fr-FR") + " Mo";
  const deg = (v) => (v == null ? "—" : v.toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "°");
  const PLAN = { free: "Gratuit", trial: "Essai Pro", pro: "Pro" };
  const fmtCred = (n) => n.toLocaleString("fr-FR", { maximumFractionDigits: 1 });
  const credTotal = () => (me && me.credits ? me.credits.balance : 0);
  const cost = (k) => (me && me.credits && me.credits.costs ? me.credits.costs[k] : k === "edit" ? 1 : 2);
  const crLabel = (n) => `${fmtCred(n)} crédit${n > 1 ? "s" : ""}`;
  const mm = (v) => v.toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
  const rigName = (r) => !r ? "—" : typeof r === "string" ? api.RIG[r] || r : r.label || api.RIG[r.board_set || r.id] || r.name || r.board_set || r.id || "—";
  const paid = () => me && (me.plan === "pro" || me.plan === "trial");

  /* ---------- Toast et presse-papiers ---------- */
  let toastTimer;
  function toast(msg) {
    let t = $(".toast");
    if (!t) { t = document.createElement("div"); t.className = "toast"; t.setAttribute("role", "status"); document.body.appendChild(t); }
    t.textContent = msg; t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), 3800);
  }
  async function copy(text, el) {
    try { await navigator.clipboard.writeText(text); toast("Copié dans le presse-papiers."); }
    catch (_) {
      if (el) { const r = document.createRange(); r.selectNodeContents(el); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
      toast("Copie bloquée : le texte est sélectionné, faites Ctrl+C.");
    }
  }

  /* ---------- Site public ---------- */
  function initLanding() {
    // Démo du parcours : la vignette tourne autour de l'objet, les 12 repères se remplissent.
    const phone = $("#demo-phone"), hud = $("#demo-hud"), shots = $("#demo-shots");
    const seq = [[0, 30], [45, 30], [90, 30], [135, 30], [180, 30], [225, 30], [270, 30], [315, 30], [30, 60], [150, 60], [270, 60], [0, 90]];
    shots.innerHTML = seq.map(() => "<i></i>").join("");
    let k = 0;
    const tick = () => {
      const [az, t] = seq[k % 12];
      phone.innerHTML = draw.photo("bracket", az, t);
      hud.innerHTML = `<span>Photo ${(k % 12) + 1}/12</span><span>az ${az}° · incl. ${t}°</span>`;
      [...shots.children].forEach((el, i) => el.classList.toggle("on", i <= k % 12));
      k++;
    };
    tick();
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) setInterval(() => { if (!landing.hidden) tick(); }, 1400);
    else { k = 11; tick(); }
    $("#demo-cad").innerHTML = draw.cad();

    const board = $("#board-canvas");
    const paint = () => draw.board(board);
    paint();
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", paint);
    new MutationObserver(paint).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

    const form = $("#wl-form");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const email = $("#wl-email").value.trim(), err = $("#wl-err");
      err.hidden = true;
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) { err.textContent = "Entrez une adresse e-mail valide, par exemple prenom@exemple.fr."; err.hidden = false; return; }
      if (!$("#wl-rgpd").checked) { err.textContent = "Cochez la case de consentement pour qu'on puisse vous écrire."; err.hidden = false; return; }
      const interests = [...form.querySelectorAll("input[name=interest]:checked")].map((i) => i.value);
      const btn = form.querySelector("button[type=submit]"); btn.disabled = true;
      try {
        await api.joinWaitlist({ email, interests, kickstarter: $("#wl-ks").checked, source: "landing" });
        form.hidden = true; $("#wl-done").hidden = false; $("#wl-done-mail").textContent = email;
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
      finally { btn.disabled = false; }
    });
  }

  /* ---------- Coque de l'espace client ---------- */
  const ICON = {
    projets: '<path d="M3 5h6l2 2h10v12H3z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>',
    modeles: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z M12 12l8-4.5 M12 12v9 M12 12L4 7.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>',
    connecteur: '<path d="M9 7V3M15 7V3M7 7h10v5a5 5 0 0 1-10 0zM12 17v4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    abonnement: '<rect x="3" y="6" width="18" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M3 10h18" stroke="currentColor" stroke-width="1.7"/>',
    compte: '<circle cx="12" cy="8" r="4" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  };
  const NAV = [["projets", "Projets"], ["modeles", "Modèles et crédits"], ["connecteur", "Connecteur Claude"], ["abonnement", "Abonnement"], ["compte", "Compte"]];

  function shell(active, inner) {
    const planPill = `<span class="pill ${paid() ? "pill-accent" : ""}">${PLAN[me.plan]}</span>`;
    const demo = api.MOCK ? `<div class="demo-bar" role="note">Maquette : données de démonstration. Voir l'espace en offre
      <button type="button" data-demo-plan="free">Gratuit</button> · <button type="button" data-demo-plan="trial">Essai</button> · <button type="button" data-demo-plan="pro">Pro</button></div>` : "";
    return `<div class="app">
      <nav class="side" aria-label="Espace client">
        ${NAV.map(([id, l]) => `<a href="#${id}" ${active === id ? 'aria-current="page"' : ""}><svg viewBox="0 0 24 24" aria-hidden="true">${ICON[id]}</svg>${l}</a>`).join("")}
        <div class="side-foot"><span class="mono" style="overflow-wrap:anywhere">${esc(me.email || me.account_id)}</span><span>Offre ${planPill}</span><span class="num">${fmtCred(credTotal())} crédit${credTotal() > 1 ? "s" : ""}</span></div>
      </nav>
      <main class="main" id="main">${demo}${inner}</main>
    </div>`;
  }
  function loading() { appRoot.innerHTML = `<div class="auth"><p class="muted">Chargement…</p></div>`; }
  function failure(ex) {
    appRoot.innerHTML = shell("", `<div class="panel empty"><h2>Impossible d'afficher cette page</h2><p>${esc(ex.message)}</p><a class="btn" href="#projets">Retour aux projets</a></div>`);
  }

  /* ---------- Connexion ---------- */
  async function viewLogin() {
    navApp.hidden = true;
    appRoot.innerHTML = `<div class="auth"><div class="auth-card">
      <div><p class="eyebrow">Espace client</p><h1 style="margin-top:.5rem">Connectez-vous sur ce PC</h1></div>
      <div class="auth-split">
        <div class="qr"><canvas id="login-qr" width="232" height="232" aria-label="QR code de connexion"></canvas></div>
        <div style="display:grid;gap:.5rem">
          <p>Ouvrez l'app de capture sur votre téléphone, touchez <b>Connecter un PC</b> et scannez ce code.</p>
          <p class="muted mono" id="login-code" style="font-size:.8rem">Code …</p>
          <p class="muted" id="login-wait" style="font-size:.8rem">En attente du téléphone…</p>
        </div>
      </div>
      ${api.MOCK ? `<button class="btn btn-primary" id="login-sim" type="button">Simuler le scan du téléphone</button>` : ""}
      <div class="or">ou</div>
      <form id="magic" class="field" novalidate>
        <label for="magic-email">Recevoir un lien de connexion par e-mail</label>
        <div style="display:flex;gap:.5rem"><input id="magic-email" type="email" placeholder="prenom@exemple.fr" autocomplete="email"><button class="btn" type="submit">Envoyer</button></div>
        <p class="muted" id="magic-msg" style="font-size:.8rem" hidden></p>
      </form>
      <p class="muted" style="font-size:.8rem">Pas encore de compte ? Il se crée dans l'app de capture, en un geste. <a href="#liste">Rejoindre la liste d'attente</a></p>
    </div></div>`;
    try {
      const s = await api.webLoginStart();
      draw.qr($("#login-qr"), s.qr_url);
      $("#login-code").textContent = "Code " + s.code + " · expire à " + new Date(s.expires_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
      const done = () => { location.hash = sessionStorageGet("mire-after-login") || "projets"; };
      if (api.MOCK) $("#login-sim").addEventListener("click", async () => { await api.webLoginPoll(s.code); toast("Téléphone reconnu, vous êtes connecté."); done(); });
      else pollLogin(s.code, done);
    } catch (ex) { $("#login-wait").textContent = ex.message; }
    $("#magic").addEventListener("submit", async (e) => {
      e.preventDefault();
      const v = $("#magic-email").value.trim(), m = $("#magic-msg");
      m.hidden = false;
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v)) { m.textContent = "Entrez l'adresse e-mail de votre compte."; return; }
      try { await api.magicLink(v); m.textContent = `Lien envoyé à ${v}. Il reste valable 15 minutes.`; }
      catch (ex) { m.textContent = ex.status === 404 || ex.status === 501 ? "La connexion par e-mail arrive bientôt. Utilisez le QR code." : ex.message; }
    });
  }
  function pollLogin(code, done) {
    const loop = async () => {
      if (location.hash !== "#connexion") return;
      try {
        const r = await api.webLoginPoll(code);
        if (r.status === "approved") return done();
        if (r.status === "expired") { $("#login-wait").textContent = "Le code a expiré. Rechargez la page pour en obtenir un nouveau."; return; }
      } catch (_) { /* réseau : on réessaie */ }
      setTimeout(loop, 2000);
    };
    loop();
  }
  const sessionStorageGet = (k) => { try { return sessionStorage.getItem(k); } catch (_) { return null; } };
  const sessionStorageSet = (k, v) => { try { sessionStorage.setItem(k, v); } catch (_) {} };

  /* ---------- Projets ---------- */
  let filter = { q: "", status: "all" };
  function thumbFor(p, ph) {
    if (ph && ph.thumb_url) return `<img src="${esc(ph.thumb_url)}" alt="" loading="lazy" style="width:100%;height:100%;object-fit:cover">`;
    if (!ph && p.thumb_url) return `<img src="${esc(p.thumb_url)}" alt="" loading="lazy" style="width:100%;height:100%;object-fit:cover">`;
    const a = ph && (ph.measured || ph.target), az = a ? a.azimuth_rel_deg : 35, t = a ? a.tilt_deg : 32;
    return draw.photo(p.shape || "case", az, t);
  }
  function statusPill(p) {
    if (p.status === "capturing") return `<span class="pill pill-warn">Envoi ${p.photos_received}/${p.photos}</span>`;
    if (p.analyzed) return `<span class="pill pill-ok">Mesuré</span>`;
    return `<span class="pill">Prêt pour Claude</span>`;
  }
  async function viewProjects() {
    loading();
    const { projects } = await api.projects();
    const freeNote = !paid() ? `<div class="banner"><p><b>Offre Gratuit :</b> vos photos restent sur le téléphone et partent en zip. Avec Pro, chaque photo arrive ici toute seule et Claude la lit sans transfert.</p><a class="btn btn-primary btn-sm" href="#abonnement">Passer à Pro</a></div>` : "";
    const list = paid() ? projects : [];
    const render = () => {
      const q = filter.q.toLowerCase();
      const rows = list.filter((p) => (!q || p.object.toLowerCase().includes(q)) && (filter.status === "all" || (filter.status === "capturing" ? p.status === "capturing" : p.status === "complete")));
      $("#proj-grid").innerHTML = rows.length ? rows.map((p) => `
        <a class="proj" href="#projet-${esc(p.project_id)}">
          <div class="proj-thumb">${thumbFor(p)}${statusPill(p)}</div>
          <div class="proj-body">
            <h3>${esc(p.object)}</h3>
            <div class="proj-meta"><span>${fmtDate(p.created_at)}</span><span class="num">${p.photos_received} photo${p.photos_received > 1 ? "s" : ""}</span><span>${esc(p.rig_label || rigName(p.rig))}</span></div>
            ${p.status === "capturing" ? `<div class="progress" aria-label="Photos reçues"><i style="width:${Math.round((p.photos_received / p.photos) * 100)}%"></i></div>` : ""}
          </div>
        </a>`).join("") : `<div class="panel empty" style="grid-column:1/-1">${list.length ? "<p>Aucun projet ne correspond à ce filtre.</p>" : `<h3>Aucun projet dans le cloud</h3><p>Les projets pris avec l'app apparaissent ici dès la première photo, avec l'offre Pro. En Gratuit, exportez le zip depuis l'app et glissez-le dans Claude.</p>`}</div>`;
    };
    appRoot.innerHTML = shell("projets", `
      <div class="page-head"><div><h1>Projets</h1><p class="sub">${paid() ? `${projects.length} projets · conservés ${me.quota.retention_days} jours` : "Historique cloud réservé à l'offre Pro"}</p></div>
        <div class="actions"><a class="btn" href="#connecteur">Relier Claude</a></div></div>
      ${freeNote}
      ${paid() ? `<div class="toolbar"><input id="proj-q" type="search" placeholder="Rechercher un objet" value="${esc(filter.q)}" aria-label="Rechercher un projet">
        <div class="seg" role="group" aria-label="Filtrer par état">${[["all", "Tous"], ["complete", "Terminés"], ["capturing", "En cours d'envoi"]].map(([v, l]) => `<button type="button" data-f="${v}" aria-pressed="${filter.status === v}">${l}</button>`).join("")}</div></div>` : ""}
      <div class="proj-grid" id="proj-grid"></div>`);
    render();
    if (paid()) {
      $("#proj-q").addEventListener("input", (e) => { filter.q = e.target.value; render(); });
      appRoot.querySelectorAll("[data-f]").forEach((b) => b.addEventListener("click", () => {
        filter.status = b.dataset.f; appRoot.querySelectorAll("[data-f]").forEach((x) => x.setAttribute("aria-pressed", x === b)); render();
      }));
    }
  }

  /* ---------- Détail d'un projet ---------- */
  async function viewProject(id) {
    if (!paid()) { location.hash = "projets"; return; }
    loading();
    const p = await api.project(id);
    const nTotal = p.photos.length;
    let sel = (p.photos.find((x) => x.received !== false) || p.photos[0] || {}).id;
    const prompt = `Modélise dans Fusion 360 l'objet du projet « ${p.object} » (${p.project_id}) à partir de ses photos et des mesures sur la mire.`;
    const rig = p.rig_label || rigName(p.rig);
    appRoot.innerHTML = shell("projets", `
      <p><a href="#projets" class="muted" style="text-decoration:none">← Projets</a></p>
      <div class="page-head">
        <div><h1>${esc(p.object)}</h1><p class="sub">${fmtDateTime(p.created_at)} · ${esc(rig)} · ${esc(p.lighting && p.lighting.label || p.lighting || "")}</p></div>
        <div class="actions">
          <button class="btn btn-primary" id="ask-claude" type="button">Copier la demande pour Claude</button>
          <button class="btn" id="dl-zip" type="button">Télécharger le zip</button>
          <button class="btn btn-ghost btn-danger" id="del" type="button">Supprimer</button>
        </div>
      </div>
      <div id="del-confirm" hidden></div>
      ${p.status === "capturing" ? `<div class="banner"><p><b>Envoi en cours :</b> ${p.photos_received} photos reçues sur ${nTotal}. Les suivantes arrivent dès que le téléphone a du réseau.</p></div>` : ""}
      <div class="two">
        <section class="panel" aria-labelledby="ms-h">
          <div class="panel-head"><h3 id="ms-h">Cotes mesurées</h3><span class="muted" style="font-size:.8rem">mesurées sur la mire, marge à 95 %</span></div>
          ${p.measurements && p.measurements.length ? `<div class="table-wrap"><table><tbody>${p.measurements.map((m) => `<tr><td>${esc(m.name)}</td><td class="mono num" style="text-align:right"><b>${mm(m.value_mm)}</b> ± ${mm(m.uncertainty_mm)} mm</td></tr>`).join("")}</tbody></table></div>`
            : `<div class="empty"><p>${p.status === "capturing" ? "Les cotes seront calculées quand toutes les photos seront arrivées." : "Pas encore mesuré. Lancez une génération ou demandez à Claude."}</p></div>`}
        </section>
        <section class="panel" aria-labelledby="gen-h">
          <div class="panel-head"><h3 id="gen-h">Modèle 3D</h3><span class="muted num" style="font-size:.8rem">${fmtCred(credTotal())} crédit${credTotal() > 1 ? "s" : ""} disponible${credTotal() > 1 ? "s" : ""}</span></div>
          <div class="panel-pad" style="display:grid;gap:.9rem">
            <div class="actions"><button class="btn btn-primary" id="gen-full" type="button" ${p.status === "capturing" ? "disabled" : ""}>Générer STEP et STL · ${crLabel(cost("full"))}</button></div>
            <form id="gen-edit" class="field" novalidate>
              <label for="gen-instr">Retoucher le dernier modèle · ${crLabel(cost("edit"))}</label>
              <div style="display:flex;gap:.5rem"><input id="gen-instr" type="text" placeholder="Par exemple : allonge la patte de 5 mm" ${p.status === "capturing" ? "disabled" : ""}><button class="btn" type="submit" ${p.status === "capturing" ? "disabled" : ""}>Retoucher</button></div>
            </form>
            <p id="gen-msg" class="muted" style="font-size:.8rem" role="status" hidden></p>
          </div>
          <div id="gen-list"></div>
        </section>
      </div>
      <div class="detail">
        <section class="panel" aria-labelledby="ph-h">
          <div class="panel-head"><h3 id="ph-h">Photos et angles</h3><span class="muted num" style="font-size:.8rem">${p.photos_received}/${nTotal} reçues${p.photos[0] && p.photos[0].width ? ` · ${p.photos[0].width} × ${p.photos[0].height} px` : ""}</span></div>
          <div class="photos" id="photos"></div>
        </section>
        <aside style="display:grid;gap:1.2rem">
          <section class="panel panel-pad polar" aria-labelledby="pol-h">
            <h3 id="pol-h" style="margin-bottom:.6rem">Couverture autour de l'objet</h3>
            <div id="polar"></div>
            <div class="legend" style="margin-top:.6rem"><span><i></i>angle mesuré sur la mire</span><span><i class="t"></i>angle demandé par le guide</span></div>
          </section>
          <section class="panel panel-pad" aria-labelledby="sum-h">
            <h3 id="sum-h" style="margin-bottom:.8rem">Projet</h3>
            <dl class="kv">
              <dt>Identifiant</dt><dd>${esc(p.project_id)}</dd>
              <dt>Mire</dt><dd>${esc(rig)}</dd>
              <dt>Photos</dt><dd class="num">${p.photos_received} / ${nTotal}</dd>
              <dt>Taille du zip</dt><dd class="num">${p.size_bytes ? bytes(p.size_bytes) : "—"}</dd>
              <dt>Mis à jour</dt><dd>${ago(p.updated_at)}</dd>
              <dt>Analyse</dt><dd>${p.analyzed ? "faite par Claude" : "pas encore demandée"}</dd>
            </dl>
          </section>
        </aside>
      </div>
      <section class="panel"><details class="raw"><summary>Contenu de projet.json</summary><pre class="json">${esc(JSON.stringify(p.manifest, null, 2))}</pre></details></section>`);

    const renderPhotos = () => {
      $("#photos").innerHTML = p.photos.map((ph) => {
        const a = ph.measured || ph.target;
        return `<button type="button" class="photo" data-photo="${esc(ph.id)}" aria-pressed="${ph.id === sel}" ${ph.received === false ? "disabled" : ""}>
          <div class="ph">${ph.received === false ? `<svg viewBox="0 0 320 240"><rect class="t-bg" width="320" height="240"/></svg>` : thumbFor(p, ph)}</div>
          <div class="cap">${ph.received === false ? "<span>en attente</span>" : a ? `<span>az ${deg(a.azimuth_rel_deg)}</span><span>incl. ${deg(a.tilt_deg)}</span>` : `<span>${esc(ph.label || ph.view || ph.file)}</span>`}</div>
        </button>`;
      }).join("");
      $("#polar").innerHTML = draw.polar(p.photos, sel);
    };
    renderPhotos();
    const renderGens = async () => {
      const { generations } = await api.generations(p.project_id);
      const el = $("#gen-list"); if (!el) return;
      el.innerHTML = generations.map((g) => genRow(g, false, true)).join("");
      bindDownloads(el);
      if (generations.some((g) => g.status === "running")) setTimeout(() => { if (location.hash === "#projet-" + p.project_id) renderGens(); }, 1500);
    };
    renderGens();
    const runGen = async (kind, instruction) => {
      const m = $("#gen-msg"); m.hidden = false; m.style.color = "";
      m.textContent = kind === "edit" ? "Retouche demandée…" : "Génération demandée…";
      try {
        await api.generate(p.project_id, kind, instruction);
        me = await api.me(); me.credits = await api.credits().catch(() => me.credits); $("#gen-h").nextElementSibling.textContent = `${fmtCred(credTotal())} crédit${credTotal() > 1 ? "s" : ""} disponible${credTotal() > 1 ? "s" : ""}`;
        m.textContent = "En cours : mesure, construction du modèle, puis vérification sur les photos. Comptez une à deux minutes.";
        renderGens();
      } catch (ex) { m.style.color = "var(--danger)"; m.innerHTML = (ex.status === 501 ? "La génération STEP et STL arrive bientôt. Aucun crédit n'a été débité. En attendant, demandez le modèle à Claude par le connecteur." : esc(ex.message)) + (ex.status === 402 ? ' <a href="#modeles">Ajouter des crédits</a>' : ""); }
    };
    $("#gen-full").addEventListener("click", () => runGen("full"));
    $("#gen-edit").addEventListener("submit", (e) => {
      e.preventDefault(); const v = $("#gen-instr").value.trim();
      if (!v) { const m = $("#gen-msg"); m.hidden = false; m.textContent = "Décrivez la retouche, par exemple « perce un trou de 4 mm au centre »."; return; }
      runGen("edit", v); $("#gen-instr").value = "";
    });
    const open = (pid) => { sel = pid; renderPhotos(); showPhoto(p, p.photos.find((x) => x.id === pid)); };
    $("#photos").addEventListener("click", (e) => { const b = e.target.closest("[data-photo]"); if (b && !b.disabled) open(b.dataset.photo); });
    $("#polar").addEventListener("click", (e) => { const c = e.target.closest("[data-photo]"); if (c) open(c.dataset.photo); });
    $("#ask-claude").addEventListener("click", () => copy(prompt));
    $("#dl-zip").addEventListener("click", () => {
      const url = api.zipUrl(p.project_id);
      if (url) { location.href = url; toast("Téléchargement du zip lancé."); }
      else toast("Maquette : le zip (photos/ + projet.json + boards.json) se télécharge ici en production.");
    });
    $("#del").addEventListener("click", () => {
      const box = $("#del-confirm");
      box.hidden = false;
      box.innerHTML = `<div class="inline-confirm"><span>Supprimer « ${esc(p.object)} » et ses ${p.photos_received} photos du cloud ? Les copies sur votre téléphone ne sont pas touchées.</span>
        <button class="btn btn-sm btn-danger-solid" id="del-yes" type="button">Supprimer définitivement</button><button class="btn btn-sm" id="del-no" type="button">Annuler</button></div>`;
      $("#del-no").addEventListener("click", () => (box.hidden = true));
      $("#del-yes").addEventListener("click", async () => { await api.deleteProject(p.project_id); toast(`« ${p.object} » supprimé.`); location.hash = "projets"; });
    });
  }
  function showPhoto(p, ph) {
    if (!ph) return;
    const ov = document.createElement("div");
    ov.className = "overlay";
    const m = ph.measured;
    ov.innerHTML = `<div class="viewer" role="dialog" aria-modal="true" aria-label="${esc(ph.label)}">
      <div class="ph">${ph.url ? `<img src="${esc(ph.url)}" alt="${esc(ph.label)}" style="width:100%;height:100%;object-fit:contain">` : thumbFor(p, ph)}</div>
      <div class="viewer-side">
        <div style="display:flex;justify-content:space-between;gap:1rem;align-items:start"><div><p class="eyebrow">${esc(ph.file)}</p><h3 style="margin-top:.4rem">${esc(ph.label)}</h3></div><button class="btn btn-sm" type="button" data-close>Fermer</button></div>
        <dl class="kv">
          <dt>Vue</dt><dd>${ph.view === "top" ? "dessus" : "orbite"}</dd>
          <dt>Azimut demandé</dt><dd>${deg(ph.target && ph.target.azimuth_rel_deg)}</dd>
          <dt>Azimut mesuré</dt><dd>${deg(m && m.azimuth_rel_deg)}</dd>
          <dt>Inclinaison demandée</dt><dd>${deg(ph.target && ph.target.tilt_deg)}</dd>
          <dt>Inclinaison mesurée</dt><dd>${deg(m && m.tilt_deg)}</dd>
          <dt>Roulis</dt><dd>${deg(m && m.roll_deg)}</dd>
          ${ph.markers_seen != null ? `<dt>Marqueurs vus</dt><dd class="num">${ph.markers_seen}</dd>` : ""}
          <dt>Résolution</dt><dd class="num">${ph.width} × ${ph.height}</dd>
          <dt>Prise</dt><dd>${fmtDateTime(ph.captured_at)}</dd>
        </dl>
        <p class="muted" style="font-size:.8rem">Inclinaison : angle sous l'horizontale, 90° = vue de dessus. Azimut : autour de l'objet, 0° = côté ouvert de la boîte.</p>
      </div></div>`;
    const close = () => { ov.remove(); document.removeEventListener("keydown", onKey); };
    const onKey = (e) => { if (e.key === "Escape") close(); };
    ov.addEventListener("click", (e) => { if (e.target === ov || e.target.closest("[data-close]")) close(); });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(ov);
    ov.querySelector("[data-close]").focus();
  }

  /* ---------- Modèles générés et crédits ---------- */
  function genRow(g, withProject, compact) {
    const what = g.kind === "edit" ? `Retouche : ${esc(g.instruction)}` : "Génération complète";
    const st = g.status === "running" ? `<span class="pill pill-warn">en cours</span>` : g.status === "failed" ? `<span class="pill" style="color:var(--danger)">échec</span>` : `<span class="pill pill-ok">écart ${mm(g.deviation_mm)} mm</span>`;
    const files = g.files.length ? g.files.map((f) => `<button class="btn btn-sm" type="button" data-dl="${esc(g.id)}" data-file="${esc(f)}">${f.endsWith(".stl") ? "STL" : "STEP"}</button>`).join(" ") : g.via === "claude" ? `<span class="muted" style="font-size:.75rem">dans Fusion 360</span>` : "";
    if (compact) return `<div class="gen"><div class="gen-line"><b>${what}</b>${st}</div>${g.error ? `<span class="muted">${esc(g.error)}</span>` : ""}<div class="gen-line"><span class="muted">${fmtDateTime(g.created_at)} · ${g.via === "claude" ? "par Claude" : "dans l'app"} · <span class="mono">${g.credits ? "−" + fmtCred(g.credits) : "0"} cr.</span></span><span>${files}</span></div></div>`;
    return `<tr>
      <td>${withProject ? `<a href="#projet-${esc(g.project_id)}"><b>${esc(g.object)}</b></a><br>` : ""}<span>${what}</span>${g.error ? `<br><span class="muted" style="font-size:.75rem">${esc(g.error)}</span>` : ""}<br><span class="muted" style="font-size:.75rem">${fmtDateTime(g.created_at)} · ${g.via === "claude" ? "par Claude (connecteur)" : "dans l'app"}</span></td>
      <td>${st}</td>
      <td class="mono num" style="white-space:nowrap">${g.credits ? "−" + fmtCred(g.credits) : "0"} cr.</td>
      <td style="text-align:right;white-space:nowrap">${files}</td></tr>`;
  }
  function bindDownloads(el) {
    el.querySelectorAll("[data-dl]").forEach((b) => b.addEventListener("click", () => {
      const url = api.generationFileUrl(b.dataset.dl, b.dataset.file);
      if (url) location.href = url; else toast(`Maquette : ${b.dataset.file} se télécharge ici en production.`);
    }));
  }
  async function viewModels() {
    loading();
    const [cr, { generations }] = await Promise.all([api.credits(), api.generations()]);
    const PACKS = [[10, "Pack 10"], [30, "Pack 30"], [100, "Pack 100"]];
    appRoot.innerHTML = shell("modeles", `
      <div class="page-head"><div><h1>Modèles et crédits</h1><p class="sub">Un modèle STEP et STL complet coûte ${crLabel(cr.costs ? cr.costs.full : 2)}, une retouche ${crLabel(cr.costs ? cr.costs.edit : 1)}. Ce que Claude construit par le connecteur ne consomme pas de crédit.</p></div></div>
      <div class="two">
        <section class="panel panel-pad" style="display:grid;gap:1rem">
          <p class="eyebrow">Solde</p>
          <p class="big num">${fmtCred(cr.balance)} <span class="muted" style="font:400 var(--s-sm) var(--f-body)">crédits</span></p>
          <dl class="kv">
            <dt>Inclus dans l'offre</dt><dd>${paid() ? `${fmtCred(cr.included_left ?? cr.balance)} sur ${cr.included_monthly} ce mois-ci` : "aucun en Gratuit"}</dd>
            <dt>Renouvellement</dt><dd>${paid() ? fmtDate(cr.renews_at) : "—"}</dd>
            <dt>Crédits de packs</dt><dd>${fmtCred(cr.pack_balance || 0)} · valables 12 mois</dd>
          </dl>
          ${paid() ? `<div class="meter"><div class="bar"><i style="width:${Math.min(100, ((cr.included_left ?? cr.balance) / (cr.included_monthly || 1)) * 100)}%"></i></div></div>` : `<a class="btn btn-primary" href="#abonnement">Passer à Pro : 10 modèles par mois</a>`}
        </section>
        <section class="panel panel-pad" style="display:grid;gap:1rem">
          <h3>Ajouter des crédits</h3>
          <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.6rem">
            ${PACKS.map(([n, l]) => `<button class="btn" type="button" data-pack="${n}" style="display:grid;gap:.3rem;padding:.9rem .6rem"><span class="big num" style="font-size:1.5rem">${n}</span><span class="muted" style="font-size:.75rem;font-weight:400">${l} · prix à définir</span></button>`).join("")}
          </div>
          <p class="muted" id="pack-msg" style="font-size:.8rem">Paiement par Stripe. Les crédits de packs servent après ceux de l'offre.</p>
        </section>
      </div>
      <section class="panel">
        <div class="panel-head"><h3>Historique des générations</h3><span class="muted" style="font-size:.8rem">${generations.length} au total</span></div>
        ${generations.length ? `<div class="table-wrap"><table><thead><tr><th>Projet et demande</th><th>Vérification</th><th>Crédits</th><th style="text-align:right">Fichiers</th></tr></thead><tbody>${generations.map((g) => genRow(g, true)).join("")}</tbody></table></div>` : `<div class="empty"><p>Aucun modèle généré. Ouvrez un projet et cliquez sur Générer.</p></div>`}
      </section>`);
    bindDownloads(appRoot);
    appRoot.querySelectorAll("[data-pack]").forEach((b) => b.addEventListener("click", async () => {
      const m = $("#pack-msg");
      try { const r = await api.buyPack("pack_" + b.dataset.pack); if (r && r.url) location.href = r.url; }
      catch (ex) { m.textContent = ex.status === 501 ? "L'achat de crédits ouvrira avec le lancement. Rien n'a été débité." : ex.message; }
    }));
  }

  /* ---------- Connecteur Claude ---------- */
  const mcpUrl = () => (window.MIRE_CONFIG && window.MIRE_CONFIG.mcpUrl) || (api.MOCK ? "https://mcp.exemple.invalid/mcp" : new URL("mcp", api.base.replace(/api\/v1\/?$/, "")).href);
  async function viewConnector() {
    loading();
    const { connections } = paid() ? await api.connections() : { connections: [] };
    appRoot.innerHTML = shell("connecteur", `
      <div class="page-head"><div><h1>Connecteur Claude</h1><p class="sub">Claude lit vos projets directement, sans export ni glisser-déposer.</p></div></div>
      ${paid() ? `
      <section class="panel" aria-labelledby="cx-h">
        <div class="panel-head"><h3 id="cx-h">Accès accordés</h3><span class="muted" style="font-size:.8rem">${connections.length} actif${connections.length > 1 ? "s" : ""}</span></div>
        ${connections.length ? `<div class="table-wrap"><table>
          <thead><tr><th>Application</th><th>Lié le</th><th>Dernière utilisation</th><th>Droits</th><th></th></tr></thead>
          <tbody>${connections.map((c) => `<tr data-row="${esc(c.id)}">
            <td><b>${esc(c.client_name)}</b></td><td>${fmtDate(c.created_at)}</td><td>${ago(c.last_used_at)}</td>
            <td class="mono" style="font-size:.72rem">${c.scopes.map(esc).join(" ")}</td>
            <td style="text-align:right"><button class="btn btn-sm btn-ghost btn-danger" type="button" data-revoke="${esc(c.id)}">Révoquer</button></td></tr>`).join("")}</tbody></table></div>`
        : `<div class="empty"><p>Aucun Claude n'a accès à vos projets. Suivez les étapes ci-dessous pour en relier un.</p></div>`}
        <div id="revoke-confirm" style="padding:0 1.2rem 1.2rem" hidden></div>
      </section>
      <div class="two">
        <section class="panel panel-pad" aria-labelledby="add-h">
          <h3 id="add-h" style="margin-bottom:1rem">Relier un nouveau Claude</h3>
          <ol class="howto">
            <li>Dans Claude, ouvrez <b>Paramètres › Connecteurs</b> et choisissez <b>Ajouter un connecteur personnalisé</b>.</li>
            <li>Collez cette adresse :<div class="copyrow"><code id="mcp-url">${esc(mcpUrl())}</code><button class="btn btn-sm" type="button" id="copy-mcp">Copier</button></div></li>
            <li>Claude ouvre une page de connexion. Si vous êtes déjà connecté ici, il suffit de cliquer sur <b>Autoriser</b>. Sinon, scannez le QR code avec l'app.</li>
            <li>Demandez à Claude : « Modélise mon dernier projet dans Fusion 360 ».</li>
          </ol>
          ${api.MOCK ? `<p style="margin-top:1rem"><a class="btn btn-sm" href="#autoriser">Voir la page d'autorisation</a></p>` : ""}
        </section>
        <section class="panel panel-pad" aria-labelledby="sec-h">
          <h3 id="sec-h" style="margin-bottom:1rem">Ce que Claude peut faire</h3>
          <ul class="scopes">
            <li>Lister vos projets et lire leurs photos et projet.json</li>
            <li>Lancer les mesures sur la mire (poses, cotes avec marge)</li>
            <li class="no">Supprimer ou modifier un projet</li>
            <li class="no">Voir votre abonnement ou vos factures</li>
          </ul>
          <p class="muted" style="margin-top:1rem;font-size:.8rem">Révoquer un accès coupe Claude immédiatement. Vos projets restent intacts.</p>
        </section>
      </div>` : `
      <div class="banner"><p><b>Offre Gratuit :</b> le connecteur distant est réservé à Pro. Vous pouvez quand même travailler avec Claude en local.</p><a class="btn btn-primary btn-sm" href="#abonnement">Passer à Pro</a></div>
      <div class="two">
        <section class="panel panel-pad"><h3 style="margin-bottom:.8rem">Avec le zip</h3><p class="muted">Dans l'app, touchez <b>Exporter le zip</b>, envoyez-le sur votre PC, puis glissez-le dans une conversation Claude. Le zip contient les photos, projet.json et la description des mires.</p></section>
        <section class="panel panel-pad"><h3 style="margin-bottom:.8rem">Avec le serveur local</h3><p class="muted">Le serveur MCP local lit les zips d'un dossier de votre PC. Rien ne passe par le cloud. Instructions d'installation dans la documentation du dépôt.</p></section>
      </div>`}`);
    const cm = $("#copy-mcp"); if (cm) cm.addEventListener("click", () => copy(mcpUrl(), $("#mcp-url")));
    appRoot.querySelectorAll("[data-revoke]").forEach((b) => b.addEventListener("click", () => {
      const c = connections.find((x) => x.id === b.dataset.revoke), box = $("#revoke-confirm");
      box.hidden = false;
      box.innerHTML = `<div class="inline-confirm"><span>Révoquer l'accès de « ${esc(c.client_name)} » ? Claude ne pourra plus lire vos projets depuis ce poste.</span>
        <button class="btn btn-sm btn-danger-solid" type="button" id="rv-yes">Révoquer</button><button class="btn btn-sm" type="button" id="rv-no">Annuler</button></div>`;
      $("#rv-no").addEventListener("click", () => (box.hidden = true));
      $("#rv-yes").addEventListener("click", async () => { await api.revokeConnection(c.id); toast(`Accès de « ${c.client_name} » révoqué.`); viewConnector(); });
    }));
  }

  /* Page de consentement OAuth (servie par le serveur en production, maquettée ici). */
  async function viewAuthorize() {
    navApp.hidden = false;
    appRoot.innerHTML = `<div class="auth"><div class="auth-card">
      <div><p class="eyebrow">Autorisation</p><h1 style="margin-top:.5rem">Claude demande l'accès à vos projets</h1></div>
      <p>Connecté en tant que <b class="mono">${esc(me.email || me.account_id)}</b>.</p>
      <ul class="scopes"><li>Lire la liste de vos projets</li><li>Lire les photos et projet.json</li><li>Lancer les mesures sur la mire</li><li class="no">Supprimer quoi que ce soit</li></ul>
      <div class="field"><label for="client-name">Nom de ce poste (pour le retrouver plus tard)</label><input id="client-name" type="text" value="Claude · PC bureau"></div>
      <div class="actions"><button class="btn btn-primary" id="az-yes" type="button">Autoriser</button><a class="btn" href="#connecteur">Refuser</a></div>
      <p class="muted" style="font-size:.8rem">Vous pourrez révoquer cet accès à tout moment depuis Connecteur Claude.</p>
    </div></div>`;
    $("#az-yes").addEventListener("click", async () => {
      await api.authorizeClient($("#client-name").value.trim() || "Claude");
      toast("Claude est relié. Vous pouvez revenir dans Claude."); location.hash = "connecteur";
    });
  }

  /* ---------- Abonnement ---------- */
  async function viewBilling() {
    loading();
    const inv = paid() ? (await api.invoices().catch(() => ({ invoices: [] }))).invoices : [];
    const q = me.quota, used = q.storage_bytes_used || 0, max = q.storage_bytes_max || 20e9;
    const head = me.plan === "pro" ? `<p class="eyebrow">Offre actuelle</p><p class="big" style="margin-top:.4rem">Pro</p><p class="muted" style="margin-top:.4rem">${esc(me.billing ? me.billing.amount_label : "")} · renouvellement le ${me.billing ? fmtDate(me.billing.renews_at) : "—"}</p>`
      : me.plan === "trial" ? `<p class="eyebrow">Offre actuelle</p><p class="big" style="margin-top:.4rem">Essai Pro</p><p class="muted" style="margin-top:.4rem">Se termine le ${fmtDate(me.trial_ends_at)}. Sans paiement, le compte repasse en Gratuit et garde vos zips sur le téléphone.</p>`
      : `<p class="eyebrow">Offre actuelle</p><p class="big" style="margin-top:.4rem">Gratuit</p><p class="muted" style="margin-top:.4rem">Capture guidée, export zip, mires PDF et serveur MCP local.</p>`;
    appRoot.innerHTML = shell("abonnement", `
      <div class="page-head"><div><h1>Abonnement</h1><p class="sub">Paiement sécurisé par Stripe. Résiliable à tout moment.</p></div></div>
      <div class="two">
        <section class="panel panel-pad" style="display:grid;gap:1.2rem">
          <div>${head}</div>
          <div class="actions">
            ${me.plan === "pro" ? `<button class="btn" type="button" data-bill="portal">Gérer le paiement et les factures</button><button class="btn btn-ghost" type="button" data-bill="annual">Passer en annuel</button>`
              : `<button class="btn btn-primary" type="button" data-bill="checkout">${me.plan === "trial" ? "Garder Pro" : "Passer à Pro"}</button>`}
          </div>
          <p class="muted" id="bill-msg" style="font-size:.8rem" hidden></p>
        </section>
        <section class="panel panel-pad" style="display:grid;gap:1.1rem">
          <h3>Utilisation</h3>
          <div class="meter"><div style="display:flex;justify-content:space-between"><span class="label">Stockage des photos</span><span class="mono num" style="font-size:.8rem">${paid() ? `${bytes(used)} / ${bytes(max)}` : "sur le téléphone"}</span></div><div class="bar"><i style="width:${paid() ? Math.min(100, (used / max) * 100).toFixed(1) : 0}%"></i></div></div>
          <dl class="kv"><dt>Conservation</dt><dd>${paid() ? q.retention_days + " jours" : "—"}</dd><dt>Projets max.</dt><dd class="num">${paid() ? q.max_projects : "illimité en local"}</dd><dt>Connecteur distant</dt><dd>${paid() ? "inclus" : "non inclus"}</dd></dl>
        </section>
      </div>
      ${paid() ? `<section class="panel"><div class="panel-head"><h3>Factures</h3></div>${inv.length ? `<div class="table-wrap"><table><thead><tr><th>Numéro</th><th>Date</th><th>Montant</th><th>État</th></tr></thead><tbody>${inv.map((f) => `<tr><td class="mono">${esc(f.id)}</td><td>${fmtDate(f.date)}</td><td class="num">${esc(f.amount)}</td><td><span class="pill pill-ok">${esc(f.status)}</span></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty"><p>Aucune facture pour l'instant.</p></div>`}</section>` : ""}`);
    appRoot.querySelectorAll("[data-bill]").forEach((b) => b.addEventListener("click", async () => {
      const m = $("#bill-msg"); m.hidden = false; m.textContent = "Redirection vers Stripe…";
      try {
        const r = b.dataset.bill === "portal" ? await api.portal() : await api.checkout(b.dataset.bill === "annual" ? "pro_year" : "pro_month");
        if (r && r.url) location.href = r.url;
      } catch (ex) { m.textContent = ex.status === 501 ? "Le paiement en ligne n'est pas encore ouvert. Il arrive avec le lancement de l'offre Pro." : ex.message; }
    }));
  }

  /* ---------- Compte ---------- */
  async function viewAccount() {
    const dev = me.devices || [];
    appRoot.innerHTML = shell("compte", `
      <div class="page-head"><div><h1>Compte</h1><p class="sub">Identifiant ${esc(me.account_id)}</p></div><div class="actions"><button class="btn" id="logout" type="button">Se déconnecter</button></div></div>
      <div class="two">
        <section class="panel panel-pad" style="display:grid;gap:1rem">
          <h3>Coordonnées</h3>
          <div class="field"><label for="acc-email">E-mail (pour les factures et la connexion par lien)</label><input id="acc-email" type="email" value="${esc(me.email || "")}" placeholder="prenom@exemple.fr"></div>
          <div class="actions"><button class="btn" type="button" id="acc-save">Enregistrer</button></div>
        </section>
        <section class="panel" aria-labelledby="dev-h">
          <div class="panel-head"><h3 id="dev-h">Téléphones connectés</h3></div>
          ${dev.length ? `<div class="table-wrap"><table><tbody>${dev.map((d) => `<tr><td><b>${esc(d.name)}</b><br><span class="muted">${esc(d.app)}</span></td><td style="text-align:right" class="muted">vu ${ago(d.last_seen_at)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty"><p>Aucun téléphone. Connectez-vous dans l'app de capture.</p></div>`}
        </section>
      </div>
      <section class="panel panel-pad" style="display:grid;gap:.8rem">
        <h3>Vos données</h3>
        <p class="muted">Les photos sont chiffrées et hébergées dans l'Union européenne, puis effacées après ${me.quota.retention_days} jours. Vous pouvez tout récupérer ou tout supprimer.</p>
        <div class="actions"><button class="btn" type="button" id="export">Exporter toutes mes données</button><button class="btn btn-ghost btn-danger" type="button" id="del-acc">Supprimer mon compte</button></div>
        <div id="del-acc-confirm" hidden></div>
      </section>`);
    $("#logout").addEventListener("click", async () => { await api.logout(); me = null; location.hash = "accueil"; });
    $("#acc-save").addEventListener("click", () => toast(api.MOCK ? "Maquette : l'e-mail serait enregistré." : "E-mail enregistré."));
    $("#export").addEventListener("click", () => toast("Un zip de tous vos projets est en préparation. Vous recevrez un lien par e-mail."));
    $("#del-acc").addEventListener("click", () => {
      const box = $("#del-acc-confirm"); box.hidden = false;
      box.innerHTML = `<div class="inline-confirm"><span>Supprimer le compte, tous les projets du cloud et les accès de Claude ? L'abonnement est arrêté. Cette action est définitive.</span><button class="btn btn-sm btn-danger-solid" type="button" id="da-yes">Supprimer le compte</button><button class="btn btn-sm" type="button" id="da-no">Annuler</button></div>`;
      $("#da-no").addEventListener("click", () => (box.hidden = true));
      $("#da-yes").addEventListener("click", () => toast(api.MOCK ? "Maquette : rien n'a été supprimé." : "Demande de suppression envoyée."));
    });
  }

  /* ---------- Routeur ---------- */
  async function route() {
    const h = (location.hash || "#accueil").slice(1) || "accueil";
    const isSite = SITE.includes(h);
    landing.hidden = !isSite; appRoot.hidden = isSite;
    navSite.hidden = !isSite; navApp.hidden = isSite;
    if (isSite) {
      if (h !== "accueil") { const t = document.getElementById("s-" + h); if (t) t.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); }
      else window.scrollTo(0, 0);
      return;
    }
    window.scrollTo(0, 0);
    if (h === "connexion") return viewLogin();
    try {
      me = await api.me();
      try { me.credits = await api.credits(); } catch (_) { /* crédits indisponibles */ }
    } catch (ex) {
      if (ex.status === 401) { sessionStorageSet("mire-after-login", h); location.hash = "connexion"; return; }
      return failure(ex);
    }
    try {
      if (h === "projets") return await viewProjects();
      if (h.startsWith("projet-")) return await viewProject(h.slice(7));
      if (h === "modeles") return await viewModels();
      if (h === "connecteur") return await viewConnector();
      if (h === "autoriser") return await viewAuthorize();
      if (h === "abonnement") return await viewBilling();
      if (h === "compte") return await viewAccount();
      location.hash = "projets";
    } catch (ex) { failure(ex); }
  }

  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-demo-plan]");
    if (b) { api.demoSetPlan(b.dataset.demoPlan); toast("Maquette : offre " + PLAN[b.dataset.demoPlan] + "."); route(); }
  });
  window.addEventListener("hashchange", route);
  initLanding();
  api.init().then(route);
})();

/* Dessins générés : vignettes simulant les photos sur la mire, carte des angles, rendu CAO, QR et planche ChArUco.
   Les vraies vignettes viendront de GET /projects/{id}/files/{chemin}?w=320 ; ces dessins servent à la maquette
   et de repli quand une photo n'est pas encore reçue. */
(function () {
  const R = (window.MireRender = {});
  const rad = (d) => (d * Math.PI) / 180;
  const pts = (a) => a.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");

  // Formes simplifiées des objets de démonstration (mm, repère du plateau, origine au centre).
  R.SHAPES = {
    bracket: [ { x: -42, y: -21, w: 84, d: 42, h: 4 }, { x: -42, y: 17, w: 84, d: 4, h: 64 } ],
    case: [ { x: -35, y: -25, w: 70, d: 50, h: 28 } ],
    knob: [ { x: -18, y: -18, w: 36, d: 36, h: 14 }, { x: -6, y: -6, w: 12, d: 12, h: 26 } ],
    angle: [ { x: -30, y: -30, w: 60, d: 12, h: 5 }, { x: -30, y: -30, w: 12, d: 60, h: 5 }, { x: -30, y: -30, w: 12, d: 12, h: 40 } ],
    leg: [ { x: -20, y: -20, w: 40, d: 40, h: 120 } ],
  };

  /* Photo simulée : planche 9 × 6 cases de 30 mm vue depuis l'azimut az (0 = face avant ouverte)
     et l'inclinaison tilt (degrés sous l'horizontale, 90 = vue de dessus), projection orthographique. */
  R.photo = function (shapeKey, az, tilt, opt = {}) {
    const W = 320, H = 240, s = opt.scale || 0.82, cx = W / 2, cy = H / 2 + 22;
    const ca = Math.cos(rad(az)), sa = Math.sin(rad(az));
    const st = Math.sin(rad(Math.max(tilt, 8))), ct = Math.cos(rad(tilt));
    const P = (x, y, z) => {
      const xr = x * ca + y * sa, d = -x * sa + y * ca;
      return [cx + xr * s, cy - d * st * s - z * ct * s];
    };
    let out = `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><rect class="t-bg" width="${W}" height="${H}"/>`;
    const cols = 9, rows = 6, c = 30, x0 = -135, y0 = -90, m = 22 / 30;
    for (let i = 0; i < cols; i++) for (let j = 0; j < rows; j++) {
      const x = x0 + i * c, y = y0 + j * c, dark = (i + j) % 2 === 0;
      out += `<polygon class="${dark ? "t-dark" : "t-light"}" points="${pts([P(x, y, 0), P(x + c, y, 0), P(x + c, y + c, 0), P(x, y + c, 0)])}"/>`;
      if (!dark) {
        const o = (c * (1 - m)) / 2, k = c * m;
        out += `<polygon class="t-dark" points="${pts([P(x + o, y + o, 0), P(x + o + k, y + o, 0), P(x + o + k, y + o + k, 0), P(x + o, y + o + k, 0)])}"/>`;
        const q = k / 5, b = ((i * 7 + j * 3) % 5) + 0, b2 = ((i * 3 + j * 5) % 3) + 1;
        const cell = (u, v) => `<polygon class="t-light" points="${pts([P(x + o + u * q, y + o + v * q, 0), P(x + o + (u + 1) * q, y + o + v * q, 0), P(x + o + (u + 1) * q, y + o + (v + 1) * q, 0), P(x + o + u * q, y + o + (v + 1) * q, 0)])}"/>`;
        out += cell(1 + (b % 3), 1) + cell(1 + (b2 % 3), 2) + cell(1 + ((b + b2) % 3), 3);
      }
    }
    const boxes = (R.SHAPES[shapeKey] || R.SHAPES.case).slice().sort((A, B) => {
      const dA = -(A.x + A.w / 2) * sa + (A.y + A.d / 2) * ca, dB = -(B.x + B.w / 2) * sa + (B.y + B.d / 2) * ca;
      return dB - dA || A.h - B.h;
    });
    for (const b of boxes) {
      const base = [[b.x, b.y], [b.x + b.w, b.y], [b.x + b.w, b.y + b.d], [b.x, b.y + b.d]];
      const z0 = b.z || 0, z1 = z0 + b.h;
      for (let k = 0; k < 4; k++) {
        const p = base[k], q = base[(k + 1) % 4];
        const nx = q[1] - p[1], ny = -(q[0] - p[0]); // normale sortante (sens horaire vu de dessus)
        const nd = -nx * sa + ny * ca;
        if (nd < 0) {
          const shade = Math.abs(nx * ca + ny * sa) > Math.abs(nd) ? "t-side2" : "t-side";
          out += `<polygon class="${shade}" points="${pts([P(p[0], p[1], z0), P(q[0], q[1], z0), P(q[0], q[1], z1), P(p[0], p[1], z1)])}"/>`;
        }
      }
      out += `<polygon class="t-top" points="${pts(base.map((p) => P(p[0], p[1], z1)))}"/>`;
    }
    return out + "</svg>";
  };

  /* Carte des angles : centre = vue de dessus (90°), bord = horizon (0°), 0° d'azimut en bas (côté ouvert). */
  R.polar = function (photos, selectedId) {
    const S = 260, c = S / 2, Rr = 105;
    const pos = (az, tilt) => {
      const r = ((90 - tilt) / 90) * Rr;
      return [c + r * Math.sin(rad(az)), c + r * Math.cos(rad(az))];
    };
    let o = `<svg viewBox="-24 0 ${S + 48} ${S}" role="img" aria-label="Carte des angles de prise de vue">`;
    for (const t of [0, 30, 60]) o += `<circle class="ring" cx="${c}" cy="${c}" r="${((90 - t) / 90) * Rr}"/>`;
    for (let a = 0; a < 360; a += 45) {
      const p = pos(a, 0);
      o += `<line class="axis" x1="${c}" y1="${c}" x2="${p[0]}" y2="${p[1]}"/>`;
    }
    for (const t of [0, 30, 60]) o += `<text class="lbl" x="${c + 4}" y="${c - ((90 - t) / 90) * Rr + 12}">${t}°</text>`;
    const lab = [[0, "0°"], [90, "90°"], [180, "180°"], [270, "270°"]];
    for (const [a, l] of lab) { const p = pos(a, -14); o += `<text class="lbl" x="${p[0]}" y="${p[1] + 3}" text-anchor="middle">${l}</text>`; }
    for (const ph of photos) {
      if (!ph.target) continue;
      const p = pos(ph.target.azimuth_rel_deg, ph.target.tilt_deg);
      o += `<circle class="pt target" cx="${p[0]}" cy="${p[1]}" r="7"/>`;
    }
    for (const ph of photos) {
      if (!ph.measured) continue;
      const p = pos(ph.measured.azimuth_rel_deg, ph.measured.tilt_deg);
      o += `<circle class="pt${ph.id === selectedId ? " sel" : ""}" data-photo="${ph.id}" cx="${p[0]}" cy="${p[1]}" r="5.5"><title>${ph.label}</title></circle>`;
    }
    return o + "</svg>";
  };

  /* Vue isométrique du support d'étagère avec ses cotes, comme Claude la construirait dans Fusion 360. */
  R.cad = function () {
    const c30 = Math.cos(rad(30)), s30 = 0.5, k = 1.55, ox = 175, oy = 40;
    const P = (x, y, z) => [ox + (x - y) * c30 * k, oy + ((x + y) * s30 - z) * k + 100];
    const box = (x, y, z, w, d, h) => {
      const top = [P(x, y, z + h), P(x + w, y, z + h), P(x + w, y + d, z + h), P(x, y + d, z + h)];
      const fx = [P(x + w, y, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x + w, y, z + h)];
      const fy = [P(x, y + d, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x, y + d, z + h)];
      return `<polygon class="face-c edge" points="${pts(fy)}"/><polygon class="face-b edge" points="${pts(fx)}"/><polygon class="face-a edge" points="${pts(top)}"/>`;
    };
    let g = "";
    for (let i = -6; i <= 6; i++) {
      const a = P(i * 20, -60, 0), b = P(i * 20, 120, 0), d = P(-60, i * 20, 0), e = P(150, i * 20, 0);
      g += `<line class="grid" x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}"/><line class="grid" x1="${d[0]}" y1="${d[1]}" x2="${e[0]}" y2="${e[1]}"/>`;
    }
    const dim = (p, q, label, dx, dy) => {
      const m = [(p[0] + q[0]) / 2 + dx, (p[1] + q[1]) / 2 + dy];
      return `<line class="dimline" x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}"/><circle cx="${p[0]}" cy="${p[1]}" r="1.8" fill="currentColor" style="color:var(--dim)"/><circle cx="${q[0]}" cy="${q[1]}" r="1.8" style="fill:var(--dim)"/><text class="dimtxt" x="${m[0]}" y="${m[1]}" text-anchor="middle">${label}</text>`;
    };
    const body = box(0, 0, 0, 84, 42, 4) + box(0, 0, 4, 84, 4, 60);
    const d1 = dim(P(0, 52, 0), P(84, 52, 0), "84,0", -10, 16);
    const d2 = dim(P(94, 0, 0), P(94, 42, 0), "42,0", 22, 6);
    const d3 = dim(P(94, -6, 0), P(94, -6, 64), "64,0", 22, 0);
    return `<svg viewBox="0 0 360 270" role="img" aria-label="Modèle 3D coté du support d'étagère"><g>${g}</g><g class="draw">${body}${d1}${d2}${d3}</g><text class="dimtxt" x="12" y="258">ép. 4,0 · mm</text></svg>`;
  };

  /* Planche ChArUco décorative (motifs pseudo-aléatoires, pas un vrai dictionnaire). */
  R.board = function (canvas) {
    const css = getComputedStyle(document.documentElement);
    const dark = css.getPropertyValue("--chk-dark").trim(), light = css.getPropertyValue("--chk-light").trim();
    const dimc = css.getPropertyValue("--dim").trim(), font = css.getPropertyValue("--f-mono").trim();
    const cols = 6, rows = 4, cell = 60, pad = 40, W = cols * cell + pad * 2, H = rows * cell + pad + 46;
    canvas.width = W * 2; canvas.height = H * 2;
    const g = canvas.getContext("2d");
    g.scale(2, 2); g.clearRect(0, 0, W, H);
    let seed = 7;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    for (let i = 0; i < cols; i++) for (let j = 0; j < rows; j++) {
      const x = pad + i * cell, y = pad + j * cell;
      g.fillStyle = (i + j) % 2 === 0 ? dark : light; g.fillRect(x, y, cell, cell);
      if ((i + j) % 2) {
        const k = cell * 22 / 30, o = (cell - k) / 2, q = k / 7;
        g.fillStyle = dark; g.fillRect(x + o, y + o, k, k);
        g.fillStyle = light;
        for (let u = 1; u < 6; u++) for (let v = 1; v < 6; v++) if (rnd() > 0.5) g.fillRect(x + o + u * q, y + o + v * q, q + 0.3, q + 0.3);
      }
    }
    g.strokeStyle = dimc; g.fillStyle = dimc; g.lineWidth = 1; g.font = `500 11px ${font}`; g.textAlign = "center";
    const y0 = pad - 14;
    g.beginPath(); g.moveTo(pad, y0); g.lineTo(pad + cell, y0); g.moveTo(pad, y0 - 5); g.lineTo(pad, y0 + 5); g.moveTo(pad + cell, y0 - 5); g.lineTo(pad + cell, y0 + 5); g.stroke();
    g.fillText("30 mm", pad + cell / 2, y0 - 6);
    const k = cell * 22 / 30, o = (cell - k) / 2, xm = pad + cell, yb = pad + rows * cell + 16;
    g.beginPath(); g.moveTo(xm + o, yb); g.lineTo(xm + o + k, yb); g.moveTo(xm + o, yb - 5); g.lineTo(xm + o, yb + 5); g.moveTo(xm + o + k, yb - 5); g.lineTo(xm + o + k, yb + 5); g.stroke();
    g.fillText("22 mm", xm + cell / 2, yb + 16);
    g.textAlign = "left"; g.fillText("ID 0–26 · DICT_5X5_100", pad + cell * 3, yb + 16);
  };

  /* QR de démonstration : ressemble à un QR mais n'encode rien. En production, qr_url vient de POST /auth/web/start. */
  R.qr = function (canvas, seedText) {
    const n = 29, px = 8; canvas.width = canvas.height = n * px;
    const g = canvas.getContext("2d");
    g.fillStyle = "#fff"; g.fillRect(0, 0, n * px, n * px);
    let h = 0; for (const ch of seedText) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    const rnd = () => ((h = (h * 1103515245 + 12345) >>> 0) / 4294967296);
    g.fillStyle = "#111";
    const finder = (x, y) => { g.fillRect(x * px, y * px, 7 * px, 7 * px); g.fillStyle = "#fff"; g.fillRect((x + 1) * px, (y + 1) * px, 5 * px, 5 * px); g.fillStyle = "#111"; g.fillRect((x + 2) * px, (y + 2) * px, 3 * px, 3 * px); };
    const inFinder = (i, j) => (i < 8 && j < 8) || (i > n - 9 && j < 8) || (i < 8 && j > n - 9);
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) if (!inFinder(i, j) && rnd() > 0.52) g.fillRect(i * px, j * px, px, px);
    finder(0, 0); finder(n - 7, 0); finder(0, n - 7);
  };
})();

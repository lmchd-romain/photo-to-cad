// Rend les vues de scene.html (servie en local) en PNG avec le Chromium préinstallé.
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const shots = JSON.parse(process.argv[2]);
  for (const s of shots) {
    const p = await b.newPage({ viewport: { width: s.w || 1600, height: s.h || 1200 } });
    p.on('console', m => { if (m.type() === 'error') console.log('ERR', m.text()); });
    await p.goto(`http://localhost:8765/scene.html?${s.q}&w=${s.w || 1600}&h=${s.h || 1200}`);
    await p.waitForFunction(() => window.__ready === true, null, { timeout: 240000 });
    await p.screenshot({ path: s.out });
    console.log('ok', s.out);
    await p.close();
  }
  await b.close();
})();

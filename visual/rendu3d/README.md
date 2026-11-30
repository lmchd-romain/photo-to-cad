# Maquettes 3D de la boîte

Rendus three.js de la boîte (socle, murs, corniches, palets, plateau tournant, pièce d'exemple) texturés avec les vrais fichiers d'impression. Ce sont des maquettes de présentation, pas des photos ni des rendus de validation.

```bash
cd visual/rendu3d
npm install                                   # three 0.160.0
python textures.py tex S M L                  # textures depuis vsys.py
python -m http.server 8765 --bind 127.0.0.1 &
node shoot.js '[{"q":"size=M&view=hero&theta=0","out":"../apercu/3d/hero_M.png"}]'
```

Paramètres de `scene.html` : `size` (S, M, L), `view` (hero, phone, detail, top), `theta` (angle du plateau en degrés), `obj=0` pour retirer la pièce, `w` et `h` en pixels. `shoot.js` utilise Playwright et Chromium.

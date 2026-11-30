# Marque (nom provisoire « mire »)

Direction « Atelier neutre », reprise de la proposition S (+ ombre) de la charte Tangify (dépôt lmchd-romain/tangify, non validée à ce jour) : blanc-gris neutre avec un grain de papier très fin, pièces blanches posées avec une ombre franche, un seul accent chêne, Schibsted Grotesk + IBM Plex Mono.

Charte graphique visuelle : https://claude.ai/artifact/P5b8jAuMW1nXFes2TDYQmT (source : `charte/charte.html`).

| Dossier | Contenu |
|---|---|
| `logo/` | Logo horizontal, vertical, symbole, logotype ; versions couleur, inversée, noire, blanche ; `construction.svg` (zone de protection = 1 case = moitié du symbole) |
| `app-icon/` | Icône d'app 1024 px (sombre, claire), favicon |
| `tokens/` | `tokens.json` (format W3C, source de vérité) et `tokens.css` (mêmes noms de variables que `web/css/styles.css`) |
| `icons/` | 16 icônes 24 px, trait 1,5, + `sprite.svg` |
| `motif/` | Trame damier, bande de mesure, faux marqueurs décoratifs |
| `kit/` | Vue isométrique de principe du kit M |
| `tools/` | `build_brand.py` (régénère tout), `build_charte.py` (assemble la charte) |

## Règles à ne pas oublier

- **Marqueurs** : à l'intérieur de la boîte, noir N100 / blanc mat uniquement, pas de symbole ; seul le logotype gris N45 (≤ 25 mm en M) dans la bande avant droite du plateau fixe. En communication, seulement des *faux* marqueurs (bordure entaillée), à passer au détecteur avant diffusion.
- **Couleurs** : page `#F7F7F5`, aplat `#DDDCDA`, pièce `#FFFFFF`, encre `#1D1D1B`, gris `#6B6A66`, chêne `#A67B52` (moins de 3 % d'une surface, graphisme seulement), chêne foncé `#7A5634` pour le petit texte. Un seul bouton plein par vue, en encre, ombre franche 6 px à 45°. Pas de bleu de marque : les bleus/verts des disques (`#0072BC`, `#00A651`) appartiennent au moteur de mesure.
- **Kit** : coque blanc-gris ≈ RAL 9016 mat, plateau tournant encre ≈ RAL 9005, molette en chêne massif.
- **Polices** : Schibsted Grotesk (tout : 400 texte, 500 titres, 600 étiquettes), IBM Plex Mono (cotes, n° de série). SIL OFL.

## Changer de nom

Modifier `WORD` dans `tools/build_brand.py`, puis :

```sh
pip install fonttools
python brand/tools/build_brand.py "SchibstedGrotesk[wght].ttf"   # police depuis Google Fonts
python brand/tools/build_charte.py
```

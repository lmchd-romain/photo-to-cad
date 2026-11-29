# Marque (nom provisoire « mire »)

Charte graphique visuelle : https://claude.ai/artifact/P5b8jAuMW1nXFes2TDYQmT (source : `charte/charte.html`).

| Dossier | Contenu |
|---|---|
| `logo/` | Logo horizontal, vertical, symbole, logotype ; versions couleur, inversée, noire, blanche ; `construction.svg` (zone de protection = 1 case = moitié du symbole) |
| `app-icon/` | Icône d'app 1024 px (sombre, claire), favicon |
| `tokens/` | `tokens.json` (format W3C, source de vérité) et `tokens.css` (mêmes noms de variables que `web/css/styles.css`) |
| `icons/` | 16 icônes 24 px, trait 1,75, + `sprite.svg` |
| `motif/` | Trame damier, bande de mesure, faux marqueurs décoratifs |
| `kit/` | Vue isométrique de principe du kit M |
| `tools/` | `build_brand.py` (régénère tout), `build_charte.py` (assemble la charte) |

## Règles à ne pas oublier

- **Marqueurs** : à l'intérieur de la boîte, noir N100 / blanc mat uniquement, pas de symbole ; seul le logotype gris N45 (≤ 25 mm en M) dans la bande avant droite du plateau fixe. En communication, seulement des *faux* marqueurs (bordure entaillée), à passer au détecteur avant diffusion.
- **Orange** : `#D9661A` pour le graphisme et le kit (≈ RAL 2010), `#B4520F` pour le texte et les boutons sur fond clair (contraste AA).
- **Bleu `#1F78A3`** : réservé aux cotes. Les bleus/verts des disques de segmentation (`#0072BC`, `#00A651`) appartiennent au moteur de mesure, pas à la marque.
- **Polices** : Archivo (titres, largeur 112–125 %), IBM Plex Sans (texte), IBM Plex Mono (cotes). Toutes SIL OFL.

## Changer de nom

Modifier `WORD` dans `tools/build_brand.py`, puis :

```sh
pip install fonttools
python brand/tools/build_brand.py "Archivo[wdth,wght].ttf"   # police depuis Google Fonts
python brand/tools/build_charte.py
```

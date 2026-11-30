# Marque (nom provisoire « mire »)

Direction « Papier d'atelier », reprise de la charte Tangify : papier chaud, encre, un seul accent minium, Instrument Sans + IBM Plex Mono, filets plutôt qu'ombres.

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
- **Couleurs** : papier `#F4F0E8`, encre `#1C1B19`, minium `#E2552B` (moins de 3 % d'une surface, ≈ RAL 2004 sur le kit), minium foncé `#A83A18` pour le petit texte. Un seul bouton plein par vue, en encre. Pas de bleu de marque : les bleus/verts des disques (`#0072BC`, `#00A651`) appartiennent au moteur de mesure.
- **Kit** : coque papier ≈ RAL 9001 mat, plateau tournant encre, minium sur la molette, les index et les connecteurs.
- **Polices** : Instrument Sans (tout), IBM Plex Mono (libellés de données). SIL OFL.

## Changer de nom

Modifier `WORD` dans `tools/build_brand.py`, puis :

```sh
pip install fonttools
python brand/tools/build_brand.py "InstrumentSans[wdth,wght].ttf"   # police depuis Google Fonts
python brand/tools/build_charte.py
```

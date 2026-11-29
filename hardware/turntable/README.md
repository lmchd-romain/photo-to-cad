# Prototype MVP : scanner à plateau tournant

Premières modélisations du prototype décrit dans le cahier des charges (plateau Ø 200 mm sur socle Ø 250 mm, bras pivotant de 0 à 90° au rayon caméra de 300 mm).

![Bras à 0°, 45° et 90°](renders/planche.png)

## Principe

- **Socle** creux de Ø 250 × 50 mm qui loge le moteur du plateau et l'électronique.
- **Plateau tournant** Ø 200 mm sur roulement lazy susan, entraîné par courroie GT2 (couronne dentée sous le plateau, réduction environ 1:5).
- **Mires ChArUco** : anneau fixe sur le socle et disque sur le plateau, pour lire la rotation.
- **Bras en L** en profilé alu 20 × 20 qui pivote autour d'un axe horizontal passant par le centre de l'objet, à 60 mm au-dessus du plateau. Le téléphone décrit un vrai arc de cercle de 0° (côté) à 90° (dessus). Contrepoids à l'arrière.
- **Tour de pivot** sur le côté, avec deux roulements 608 et un motoréducteur à vis sans fin irréversible (le bras tient sans courant).

Ce sont des volumes d'encombrement pour valider l'architecture et les dégagements, pas encore des pièces prêtes à imprimer.

## Fichiers

| Chemin | Contenu |
| --- | --- |
| `params.py` | Toutes les cotes (mm) |
| `cadquery/model.py` | Modèle CadQuery, exporte les STEP |
| `cadquery/render_vtk.py` | Rendus PNG |
| `step/` | Un STEP par pièce + `assemblage_el30.step` (s'importent dans Fusion 360) |
| `fusion360/TurntableScanner/` | Script Fusion 360 paramétrique (paramètres utilisateur + un composant par pièce) |

## Utilisation

```bash
pip install cadquery
python cadquery/model.py --elevation 30   # STEP
python cadquery/render_vtk.py             # rendus (VTK hors écran)
```

Dans Fusion 360 : **Utilitaires > Scripts et compléments > +**, choisir le dossier `fusion360/TurntableScanner`, puis **Exécuter**. Les cotes se changent dans **Modifier > Paramètres**. Le script n'a pas encore été exécuté dans Fusion : les STEP sont l'alternative sûre (Fichier > Ouvrir).

## Prochaines étapes

1. Découper le socle et la tour en pièces imprimables (plateau d'impression 256 mm), ajouter fixations et inserts.
2. Dessiner la couronne GT2 et le support de galet tendeur.
3. Choisir le réducteur à vis sans fin réel et adapter la tour.
4. Pince téléphone réglable, avec glissière pour centrer l'objectif.

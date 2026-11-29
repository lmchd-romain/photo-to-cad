# Scanner à plateau tournant : gamme S, M, L et module bras

Premières modélisations de la gamme décrite dans le cahier des charges. Ce sont des volumes d'encombrement pour valider l'architecture et les dégagements, pas encore des pièces prêtes à imprimer.

![Taille M, bras à 0°, 45° et 90°](renders/planche.png)

## Gamme

| Taille | Boîte 3 faces | Plateau tournant | Objet max | Case de mire | Rayon du bras | Axe au-dessus du plateau |
| --- | --- | --- | --- | --- | --- | --- |
| S | A5 : 148 × 210 × 148 mm | Ø 100 mm | ~8 cm | 20 mm | 200 mm | 40 mm |
| M (lancement) | A4 : 210 × 297 × 210 mm | Ø 160 mm | ~15 cm | 30 mm | 300 mm | 60 mm |
| L | A3 : 297 × 420 × 297 mm | Ø 250 mm | ~25 cm | 40 mm | 450 mm | 100 mm |

![Gamme S, M, L à la même échelle](renders/gamme_S_M_L.png)

## Bras en module optionnel

La base motorisée (socle, plateau, boîte) fonctionne seule. Le module bras (tour, motoréducteur, bras, attache téléphone) se fixe sur la face +Y du socle par un **rail en queue d'aronde**, avec **deux goupilles de centrage**, une **vis à molette** et un **connecteur à 4 contacts** (12 V, masse, liaison série). Le module embarque sa propre petite carte (driver, capteur d'angle, microcontrôleur).

![Base seule, puis avec le module bras](renders/modulaire.png)

![Interface rail et connecteur, sans puis avec le module](renders/interface_module.png)

## Principe (taille M)

- **Deux plateaux** : un **plateau fixe** (le dessous de la boîte, damier ChArUco) percé au centre, dans lequel tourne le **plateau tournant** Ø 160 mm (son propre damier). Le plateau fixe donne une référence immobile sur toutes les photos, le plateau tournant donne l'angle de rotation.
- **Boîte 3 faces** : dessous, arrière et côté, au format 297 × 210 × 210 mm, comme le kit Starter manuel. La caméra est toujours du côté ouvert (+X) : les murs restent derrière l'objet sur chaque photo, quel que soit l'angle du bras.
- **Socle** de 230 × 317 × 50 mm sous la boîte (10 mm de débord autour de la boîte), qui loge le moteur du plateau (courroie GT2, réduction environ 1:5) et l'électronique.
- **Bras pivotant** en profilé alu 20 × 20 autour d'un axe horizontal passant par le centre de l'objet, à 60 mm au-dessus du plateau tournant. L'objectif décrit un arc de rayon 300 mm, de 0° (côté) à 90° (dessus). La tour et le motoréducteur à vis sans fin sont hors de la boîte, côté +Y, sur le rail.
- **Téléphone en paysage, écran vers l'utilisateur**, objectif vers l'objet et placé sur l'axe. Le cadre du bras passe sous le téléphone pour laisser l'écran et l'objectif dégagés. En portrait, le téléphone descendrait sous le sol à 0°.
- **Deux accessoires** sur une attache rapide commune : un **palet MagSafe** (Ø 56 mm) et une **pince classique** qui tient les grands bords.

| MagSafe | Pince classique |
| --- | --- |
| ![MagSafe](renders/telephone_magsafe.png) | ![Pince](renders/telephone_pince.png) |

Sur chaque image : à gauche le côté utilisateur (écran), à droite le côté objet (objectif et accessoire).

## Fichiers

| Chemin | Contenu |
| --- | --- |
| `params.py` | Toutes les cotes (mm), par taille : `select("S" | "M" | "L")` |
| `cadquery/model.py` | Modèle CadQuery, exporte les STEP |
| `cadquery/render_vtk.py` | Rendus PNG |
| `step/S`, `step/M`, `step/L` | Un STEP par pièce + l'assemblage de chaque taille (s'importent dans Fusion 360) |
| `fusion360/TurntableScanner/` | Script Fusion 360 paramétrique, taille M par défaut |

## Utilisation

```bash
pip install cadquery
python cadquery/model.py --taille toutes --elevation 30 --accessoire magsafe   # STEP
python cadquery/render_vtk.py             # rendus (VTK hors écran)
```

Dans Fusion 360 : **Utilitaires > Scripts et compléments > +**, choisir le dossier `fusion360/TurntableScanner`, puis **Exécuter**. Les cotes se changent dans **Modifier > Paramètres**. Le script n'a pas encore été exécuté dans Fusion : les STEP sont l'alternative sûre (Fichier > Ouvrir).

## Prochaines étapes

1. Découper le socle, la tour et les panneaux en pièces imprimables (plateau d'impression 256 mm), ajouter fixations et inserts. Rendre les murs démontables pour le rangement.
2. Dessiner la couronne GT2 et le support de galet tendeur.
3. Choisir le réducteur à vis sans fin réel et adapter la tour.
4. Glissière sur l'attache rapide pour centrer l'objectif de chaque modèle de téléphone, et dessin réel des deux accessoires.

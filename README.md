# photo-to-cad

Mesurer un objet à partir de photos prises sur une mire ArUco/ChArUco, pour le modéliser ensuite dans Fusion 360.

## Contenu

| Dossier | Rôle |
| --- | --- |
| `capture/` | Appli web mobile de prise de vues guidée (caméra, angles du téléphone en direct, export zip + json) |
| `boards/` | Planches ChArUco imprimables (PDF), plan de la boîte de capture 3 faces, configuration `boards.json` |

## 1. Imprimer la mire

Les PDF sont dans [`boards/pdf/`](boards/pdf/) :

- `box_fond_A4.pdf`, `box_arriere_A4.pdf`, `box_cote_A4.pdf` : les trois faces de la boîte (cases de 30 mm, marqueurs de 22 mm, dictionnaire `DICT_5X5_100`).
- `box_plan.pdf` : débit des panneaux, montage et repère 3D de la boîte.
- `sheet_A3_40mm.pdf` : une mire simple au format A3 pour les objets plus gros.

Imprimer en **taille réelle (100 %)** et vérifier la règle de 100 mm au bas de chaque feuille. Chaque face a sa propre plage d'identifiants (0-26, 27-53, 54-71), donc une photo qui voit deux faces suffit à situer l'objectif dans le repère de la boîte.

Pour régénérer les planches :

```bash
pip install -r requirements.txt
python boards/generate_boards.py
```

Le script vérifie que tous les coins ChArUco sont détectés sur le rendu et que chaque mire tient dans sa face, puis écrit `boards/boards.json` (taille des cases, identifiants, pose nominale de chaque mire dans le repère de la boîte).

## 2. Prendre les photos

`capture/index.html` est une page autonome. Elle a besoin du HTTPS pour accéder à la caméra et aux capteurs d'orientation : l'activer avec GitHub Pages (dossier `capture/`), ou la servir derrière n'importe quel hébergement HTTPS. `capture/app.html` est la même page sans l'enveloppe HTML, publiée comme artefact claude.ai ; `python capture/build_standalone.py` régénère `index.html` après une modification.

La page guide 9 vues : face, droite, arrière, gauche, dessus, dessous (objet retourné), puis trois vues à 45°. Pour chaque vue elle affiche :

- **Inclinaison** : angle de l'axe optique sous l'horizontale (0° visée horizontale, 90° visée vers le bas) ;
- **Roulis** : rotation autour de l'axe optique, à garder à 0° (niveau à bulle pour les vues de dessus) ;
- **Azimut relatif** : rotation autour de l'objet par rapport à la vue de face, via la boussole (indicatif, ±5°).

Le cadre passe au vert à 3° près ; un déclenchement automatique est possible. Le mode vidéo enregistre les angles 10 fois par seconde. L'export produit un zip `photos/`, `videos/` et `metadata.json` (schéma `photo-to-cad/capture@1`).

## 3. Profondeur et perspective : le principe

Les angles du téléphone ne servent que de guide. La mesure vient de la mire :

1. **Calibration de l'objectif** (une fois par téléphone) : une vingtaine de photos de la mire sous des angles variés donnent la focale et la distorsion (`cv2.aruco.calibrateCameraCharuco`).
2. **Pose par photo** : les coins ChArUco détectés ont des positions connues au millimètre ; `solvePnP` donne la position et l'orientation exactes de l'objectif dans le repère de la boîte. C'est là que la perspective est « défaite ».
3. **Cotes** : sur une vue orthogonale, on redresse l'image sur le plan de la mire (homographie) et on mesure directement en mm. Pour les hauteurs et les détails hors plan, on triangule le même point vu sur deux photos dont la pose est connue.
4. **Fusion 360** : les vues redressées s'importent comme *canvas* à l'échelle, ou les cotes s'exportent en esquisse.

Les étapes 1 à 4 restent à écrire ; ce dépôt fournit pour l'instant la capture et les mires.

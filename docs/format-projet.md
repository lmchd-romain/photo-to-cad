# Format de projet `photo-to-cad/project@2`

Un projet de capture a **la même arborescence partout** : dans le zip exporté par l'appli, dans le cloud et
dans le dossier du serveur MCP local. Un zip glissé dans Claude, importé par le MCP local ou envoyé
photo par photo au cloud donne donc exactement le même résultat.

```
<objet>_<date>/
  projet.json            manifeste (ce document, schéma JSON : format/project.schema.json)
  photos/01_face.jpg     une photo par vue de la séquence guidée, numérotée dans l'ordre
  photos/02_droite.jpg
  …
  videos/video_01.mp4    vidéos éventuelles (mode orbite)
  analysis/              ajouté par l'analyse, jamais par l'appli (facultatif)
    analysis.json        détections, calibration, pose de chaque photo (schéma photo-to-cad/analysis@1)
    rectified/*.png      vues redressées à l'échelle
    model.json           cotes retenues et description du modèle
    fusion/<nom>.py      scripts Fusion 360 générés
```

## `projet.json`

| Champ | Contenu |
| --- | --- |
| `schema` | `"photo-to-cad/project@2"` |
| `project_id` | UUID créé par l'appli au début du projet ; c'est la clé dans le cloud |
| `object` | `{name, notes}` saisis par l'utilisateur |
| `created_at`, `updated_at` | dates ISO 8601 UTC |
| `status` | `capturing` pendant la prise de vue, `complete` quand toutes les vues sont prises |
| `app` | `{name, version, user_agent}` |
| `rig` | **géométrie complète des mires** (jeu `board_set`, type `box-3-faces`, `sheet` ou `none`, dictionnaire ArUco, dimensions intérieures de la boîte, et pour chaque mire : cases, marqueurs, plage d'identifiants et pose `pose_in_world` {R, t_mm}). Le projet s'analyse sans autre fichier, même si les mires évoluent plus tard. |
| `lighting` | `{mode: ambient | box-led | flash | mixed | unknown, notes}` |
| `camera` | `{device_label, intrinsics}` ; `intrinsics` = `{K, dist, image_size}` si l'objectif est déjà calibré, sinon `null` et la calibration est calculée sur les photos du projet |
| `conventions` | définition des angles, en clair |
| `reference_heading_deg` | cap boussole de la vue de face (référence d'azimut) |
| `sequence` | les vues prévues, avec inclinaison et azimut cibles, et si elles sont prises |
| `photos[]` | voir ci-dessous |
| `videos[]` | `{file, mime, duration_s, samples[]}` : angles relevés 10 fois par seconde |

Chaque photo :

| Champ | Contenu |
| --- | --- |
| `id` | `01_face` (nom du fichier sans extension) |
| `file` | `photos/01_face.jpg` |
| `view`, `label` | identifiant et libellé de la vue (`face`, `droite`, `arriere`, `gauche`, `dessus`, `dessous`, `iso-ad`, `iso-ag`, `iso-arg`) |
| `object_pose` | `upright`, ou `flipped` pour la vue de dessous (objet retourné : ses points ne se mélangent pas avec les autres vues) |
| `width`, `height`, `bytes`, `mime`, `sha256` | description du fichier |
| `captured_at`, `source` | date, et `camera` (caméra de l'appli) ou `appareil-photo-natif` |
| `target` | angles visés `{tilt_deg, azimuth_rel_deg, roll_deg}` |
| `measured` | angles relevés par le téléphone `{tilt_deg, roll_deg, azimuth_rel_deg, heading_deg, raw}`, ou `null` sans capteurs |
| `alignment` | `ok`, `warn`, `bad` ou `unknown` : écart aux angles visés au déclenchement |

Les angles du téléphone guident la prise de vue. **La mesure vient des mires** : l'analyse recalcule la pose
exacte de chaque photo et compare (`angle_check`).

## Repère et unités

Millimètres, repère de la boîte : origine au coin intérieur avant-gauche du fond, X vers la droite, Y vers
l'arrière, Z vers le haut. Pour une mire seule posée à plat : origine au coin avant-gauche de la mire.

## Compatibilité

- Le premier format de l'appli (`photo-to-cad/capture@1`, fichier `metadata.json`) est lu et converti
  automatiquement (`p2c.project.upgrade`).
- Une évolution compatible (champ ajouté) garde `@2`. Une évolution incompatible passe à `@3`, avec une
  fonction de conversion dans `upgrade`.
- `capture/build_standalone.py` recopie la géométrie des mires de `boards/boards.json` dans l'appli ;
  un test vérifie que les copies sont à jour.

# Démo de bout en bout photo-to-cad

Généré par `python demo/run_demo.py`.

## Déroulé

- Serveur cloud de test : http://127.0.0.1:45695
- Téléphone : compte 0ae5d34dcd5b494a8693 créé (offre trial)
- Téléphone : 7 photos envoyées au fil de la prise de vue, projet f9edeefc terminé
- PC : Claude ouvre la page d'autorisation, qui affiche le QR code et le code FFTE-Q26R
- Téléphone : scan du QR, « Autoriser Claude ? » -> validé
- PC : jeton OAuth obtenu (PKCE vérifié), connecteur lié au compte
- Espace client : 1 connexion(s) : Claude
- Outils MCP exposés : analyze_project, check_overlay, delete_project, fusion_script, get_modeling_guide, get_project, list_projects, measure_on_plane, measure_points, rectify_plane, save_measurements, view_photo, zoom_photo
- list_projects -> 1 projet(s) : bloc avec bossage (7 photos reçues)
- analyze_project -> calibration project-photos (RMS 1.03 px), 7/7 photos situées, erreur médiane 0.83 px
- Position des prises de vue vs vérité : écart moyen 0.79 mm, max 1.08 mm
- measure_points -> 10 points triangulés, écart 3D moyen 0.46 mm, max 0.79 mm
- fusion_script -> script de 229 lignes, enregistré dans le projet
- Export zip du projet : 3.0 Mo (même arborescence que le cloud, analyses comprises)
- Script Fusion exécuté contre un faux module adsk : 8 paramètres, 3 extrusions, message « Modèle « bloc_bossage » créé : 8 paramètres, 3 opérations. »

## Cotes mesurées vs vérité terrain

| Cote | Vérité (mm) | Mesure (mm) | Écart (mm) |
| --- | ---: | ---: | ---: |
| bloc_l | 90.0 | 90.23 | +0.23 |
| bloc_p | 60.0 | 60.05 | +0.05 |
| bloc_h | 40.0 | 40.21 | +0.21 |
| boss_d | 30.0 | 30.12 | +0.12 |
| boss_h | 25.0 | 24.96 | -0.04 |
| trou_d | 12.0 | 12.02 | +0.02 |
| boss_cx | 45.0 | 45.03 | +0.03 |
| boss_cy | 30.0 | 30.03 | +0.03 |

Paramètres retenus pour Fusion 360 (arrondis au 0,5 mm) : `{"bloc_l": 90.0, "bloc_p": 60.0, "bloc_h": 40.0, "boss_d": 30.0, "boss_h": 25.0, "trou_d": 12.0, "boss_cx": 45.0, "boss_cy": 30.0}`

Images : `vue_iso_reperes.jpg` (coins détectés et axes de la boîte), `dessus_redresse_z40.jpg` (vue redressée à l'échelle), `zoom_face.png` (pointage au pixel près), script : `bloc_bossage_fusion.py`.

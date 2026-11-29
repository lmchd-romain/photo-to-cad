# Module lumière

Le module lumière éclaire l'objet de façon **connue et reproductible** : un éclairage diffus pour les photos de photogrammétrie, et des spots dont la position, la direction et l'intensité sont connues pour mesurer le relief fin (stéréo photométrique) et les hauteurs (ombres portées). Chaque photo porte dans ses métadonnées l'état d'éclairage réellement appliqué, que l'agent IA peut lire.

![Vue intérieure : corniches, palets rasants, mât avant droit](renders/interieur.png)

## Ce qui est décidé

- **Trois groupes de sources**, tous à IRC ≥ 95 et 5000 K :
  - **diffus** : deux corniches à ruban COB posées sur le haut des murs arrière (D1) et de côté (D2), plus un bandeau d'appoint optionnel sous le téléphone, sur le bras (D3) ;
  - **6 spots hauts** (élévation 42 à 63°) pour la stéréo photométrique : B1-B3 dans la corniche arrière, C1-C2 dans la corniche de côté, M1 en haut d'un mât au coin avant droit ;
  - **4 spots rasants** (élévation 5 à 6° sur le plateau) pour les ombres et le relief fin : R1-R3 dans des palets posés aux coins du plateau fixe, R4 en bas du mât.
- **Aucune LED n'est hachée** : tous les canaux sont à courant constant, avec une consigne analogique. Pas de bandes sur les photos, quelle que soit la vitesse d'obturation.
- **Un seul spot allumé à la fois**, servi par un driver commun et aiguillé par des MOSFET. C'est le besoin de la stéréo photométrique, et ça divise le coût des drivers par dix.
- **Une petite carte lumière à ESP32-C3** sur le port 2 du bus d'accessoires de la base (V+ 15 V nominal, série 115 200 bauds). Sans base (kit Starter), la même carte parle directement en BLE à l'appli.
- **12 W crête** demandés sur le port 2, accepté par le fil du plateau.
- La lumière structurée est reportée en V2, avec une préférence pour un **projecteur DLP à LED** plutôt qu'un laser (voir plus bas).

## Architecture

| MagSafe, bras à 0°, 45° et 90° |
| --- |
| ![Planche](renders/planche.png) |

| Coin des corniches, vu de l'intérieur par en dessous | Directions des spots vues de l'objet |
| --- | --- |
| ![Corniches](renders/corniche.png) | ![Azimuts](renders/azimuts.png) |

**Corniches.** Profilé imprimé posé à cheval sur le haut du mur (agrafes intérieure et extérieure), en porte-à-faux de 36 mm vers l'intérieur. Le ruban COB est collé sous le capot, la lumière sort par une plaque opale horizontale. Une **lèvre** descend à 10 mm sous le haut du mur, côté intérieur : elle cache les LED à la caméra pour les vues basses (bras < 20°), qui regardent le haut du mur arrière de face. Les spots B et C sont logés dans la corniche, inclinés vers la cible, et passent par des trous de la plaque opale.

**Mât.** Tube alu Ø 10 mm fixé par les deux inserts M4 de la face +X du socle, en x = +110, y = +150 (taille M), hauteur 275 mm. Il reste à y ≤ 155 mm, hors du plan balayé par le bras (y de 160,5 à 180,5 mm), et sous la limite de 350 mm donnée par le fil du plateau. Il apporte les seules directions côté caméra (azimut +54°), sans lesquelles les spots se concentreraient dans le demi-espace arrière.

**Palets rasants.** Cylindres Ø 26 × 32 mm posés dans trois coins du plateau fixe, hors du plateau tournant (LED à 17 mm au-dessus du plateau tournant). Ils masquent une case de mire chacun, à une position connue.

**Cible des spots.** Tous les spots hauts visent le point situé à 40 mm au-dessus du centre du plateau tournant (centre d'un objet de 80 mm) ; les rasants visent le centre du plateau tournant. Le pare-soleil de chaque spot coupe le faisceau à un demi-angle de 32° : cela couvre un objet de 15 cm et garde la caméra hors du faisceau à toutes les élévations du bras.

### Positions nominales (taille M, repère boîte)

Repère boîte = celui des mires : origine au coin intérieur avant-gauche du fond, X vers la droite, Y vers l'arrière, Z vers le haut. Azimut 0° = côté caméra.

| Spot | Rangée | Position (mm) | Distance à la cible | Élévation | Azimut |
| --- | --- | --- | --- | --- | --- |
| B1 | haute | (48, 190, 216) | 213 mm | 52° | -130° |
| B2 | haute | (148, 190, 216) | 188 mm | 63° | 180° |
| B3 | haute | (248, 190, 216) | 213 mm | 52° | 130° |
| C1 | haute | (20, 135, 216) | 214 mm | 52° | -103° |
| C2 | haute | (20, 35, 216) | 223 mm | 49° | -61° |
| M1 | haute | (294, -1, 212) | 244 mm | 42° | 54° |
| R1 | rasante | (13, 197, 25) | 165 mm | 6° | -124° |
| R2 | rasante | (284, 197, 25) | 165 mm | 6° | 124° |
| R3 | rasante | (13, 13, 25) | 165 mm | 6° | -56° |
| R4 | rasante | (294, -1, 25) | 181 mm | 5° | 54° |

Fichiers complets (positions, axes, profils) : [`sources/sources_M.json`](sources/sources_M.json), et les versions S et L mises à l'échelle depuis la taille M en attendant leur CAO.

### Contrôle d'éblouissement

`python cadquery/lumiere.py --verif` calcule, pour chaque spot et chaque élévation du bras, si la LED est dans l'image (objectif 26 mm équivalent, 4:3 paysage, lèvre des corniches prise en compte) et l'angle entre l'axe du spot et la caméra. Aucun spot n'a la caméra dans son faisceau (angle toujours > 32°).

| Spot | bras 0° | bras 15° | bras 30° | bras 45° | bras 60° | bras 75° | bras 90° |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B1 | - 42° | - 50° | - 59° | - 69° | - 79° | - 90° | - 101° |
| B2 | - 42° | - 52° | - 63° | - 75° | - 89° | - 104° | - 124° |
| B3 | - 42° | - 50° | - 59° | - 69° | - 79° | - 90° | - 101° |
| C1 | image 51° | - 60° | - 68° | - 77° | - 87° | - 95° | - 101° |
| C2 | - 68° | - 77° | - 87° | - 95° | - 101° | - 101° | - 95° |
| M1 | - 69° | - 78° | - 86° | - 91° | - 93° | - 90° | - 83° |
| R1 | image 39° | image 42° | image 47° | image 53° | image 58° | image 64° | image 70° |
| R2 | image 39° | image 42° | image 47° | image 53° | image 58° | image 64° | image 70° |
| R3 | image 92° | image 92° | image 90° | image 87° | image 82° | image 76° | image 70° |
| R4 | - 90° | - 90° | image 88° | image 84° | image 79° | image 74° | image 68° |

« image » = la LED est dans le champ ; le nombre = angle entre l'axe du spot et la direction de la caméra. R1 et R2 sont dans l'image aux vues basses avec 7 à 10° de marge sur le faisceau : l'appli les écarte en dessous de 15° d'élévation si des reflets apparaissent sur les essais.

## Choix des LED

| Critère | Choix | Pourquoi |
| --- | --- | --- |
| Rendu des couleurs | IRC (Ra) ≥ 95, R9 ≥ 80 | Albédo et couleurs fidèles pour la texture ; un IRC 80 creuse les rouges. |
| Température de couleur | 5000 K, même lot (bin) pour toutes les LED | Neutre pour la balance des blancs ; 6500 K sur-éclaire le bleu (risque photobiologique plus élevé, bruit dans le rouge). Le même lot évite qu'une source teinte l'albédo. |
| Spots | LED 3535 IRC 95 sur étoile alu 20 mm, sans optique, pare-soleil imprimé noir mat (ex. Nichia 219F R9080 ou Luminus SST-20 IRC 95, à confirmer sur échantillons) | Source quasi ponctuelle (émetteur ~2 mm), émission lambertienne simple à modéliser (profil cos^n). Environ 1 700 lux à 20 cm sous 700 mA, assez pour ISO 100 au 1/60 s. |
| Diffus | Ruban COB 12 V IRC 95, 5000 K, 10 W/m, derrière une plaque opale PMMA 2 mm | Pas de points lumineux visibles, éclairage homogène sur la longueur du mur. |

## Drivers et alimentation

Aucune variation par PWM sur les LED : un capteur de téléphone en obturation rapide (1/1000 s) verrait des bandes. Chaque canal est un **driver abaisseur à courant constant** (AL8860, ou PT4115 sur les modules du commerce), commandé par une tension sur sa broche CTRL. La consigne vient d'une PWM 20 kHz de l'ESP32-C3, filtrée par deux cellules RC (2 × 1 ms) : c'est le driver qui régule le courant, la LED ne voit qu'un courant continu (ondulation du driver à plusieurs centaines de kHz, invisible).

```
V+ 15 V (bus, port 2) ─┬─ AL8860 #1 ── ruban COB D1 (corniche arrière, 250 mA max)
                       ├─ AL8860 #2 ── ruban COB D2 (corniche de côté, 180 mA max)
                       ├─ AL8860 #3 ── anode commune des spots (700 mA max)
                       │                 └─ B1 … R4 ── 10 MOSFET côté masse (AO3400) ← PCA9555 (I²C)
                       └─ abaisseur 3,3 V ── ESP32-C3 SuperMini, PCA9555, NTC
ESP32-C3 : PWM 20 kHz → RC → CTRL des 3 AL8860 ; UART ↔ bus ; I²C ↔ PCA9555 ; ADC ← NTC
```

| Poste | Puissance |
| --- | --- |
| D1 (277 mm de ruban à 10 W/m) | 2,8 W |
| D2 (190 mm) | 1,9 W |
| Un spot à 700 mA (rendement du driver 90 %) | 2,4 W |
| D3 sur le bras (alimenté par la carte du bras) | 1,5 W |
| Électronique | 0,5 W |
| **Total crête** | **9,1 W, arrondi à 12 W demandés sur le port 2** |

Le bus passe en 15 V nominal (plage 9 à 20 V) : USB PD 12 V est optionnel et absent de nombreux chargeurs. En 15 V, les AL8860 alimentent le ruban 12 V à son courant nominal.

**Changement de spot.** Le firmware met la consigne du driver commun à zéro, attend 2 ms, change de MOSFET, puis remonte le courant : pas de pointe dans la LED nouvellement connectée. L'éclairage est déclaré stable 20 ms après tout changement.

**Sécurité.** Chien de garde (extinction sans commande au bout de 120 s par défaut), limitation des spots à 50 % au-dessus de 60 °C sur la carte, coupure à 70 °C.

## Intégration ESP32 et protocole

- La base (ESP32-S3) reste le seul interlocuteur BLE de l'appli. Elle relaie les trames Lumière vers la carte lumière sur le bus d'accessoires (COBS + CRC-16, 115 200 bauds, standard du bus pour tous les accessoires).
- La carte lumière s'annonce au branchement (type 0x02, version, 12,0 W crête, 13 sources).
- Sans base, la carte lumière expose elle-même le service BLE Lumière.
- La scène est **atomique** (`SET_SCENE` décrit toutes les sources allumées) et l'état renvoyé porte les **niveaux appliqués**, le courant, la température et un bit « stable ». L'appli déclenche la photo seulement après ce bit.

Spécification : [`firmware/lumiere/PROTOCOLE.md`](../../firmware/lumiere/PROTOCOLE.md). Implémentation de référence testée : [`firmware/lumiere/protocole/lumiere_proto.py`](../../firmware/lumiere/protocole/lumiere_proto.py). Firmware : [`firmware/lumiere/lumiere/lumiere.ino`](../../firmware/lumiere/lumiere/lumiere.ino), dont la syntaxe est vérifiée et dont le CRC et le COBS donnent les mêmes octets que la version Python ; il n'a pas encore été compilé pour l'ESP32-C3 ni essayé sur carte.

## Métadonnées d'éclairage

Deux niveaux, dans le dossier de capture déjà défini par le cahier des charges :

1. **`lumiere.json`** (un par projet, recopié par l'appli depuis la carte lumière) : la liste des sources avec position, axe, profil d'émission, flux relatif par niveau, température de couleur, et la calibration de l'appareil (date, méthode, erreur résiduelle). Format identique à [`sources/sources_M.json`](sources/sources_M.json), complété par la calibration.
2. **Champ `eclairage` de chaque ligne de `poses.jsonl`** : l'état réellement appliqué pour cette photo. Schéma : [`schemas/eclairage.schema.json`](../../schemas/eclairage.schema.json), exemples validés : [`schemas/exemples/poses_ps.jsonl`](../../schemas/exemples/poses_ps.jsonl).

```json
{"photo": "A_el90_az000_B1.dng", "azimut_deg": 0.0, "elevation_deg": 90.1,
 "eclairage": {"etat_seq": 41, "role": "ps", "groupe_ps": "A_el90_az000",
   "sources": [{"id": "B1", "niveau": 1.0, "courant_mA": 700}], "stable": true,
   "ambiant": {"photo_noir": "A_el90_az000_noir.dng"},
   "camera_verrouillee": {"exposition_s": 0.01, "iso": 100, "balance_blancs_k": 5000, "mise_au_point": 0.62, "format": "dng"},
   "temperature_c": 29.8}}
```

`role` vaut `diffus`, `ps`, `rasant`, `noir`, `manuel` ou `structure`. `groupe_ps` relie les photos d'une même vue prises sous des spots différents. Une source mobile (D3 sur le bras) porte sa position calculée à partir de l'angle mesuré du bras.

L'outil MCP `request_view(azimut, élévation, lumière)` du cahier des charges prend comme `lumière` soit un rôle (`diffus`, `ps`, `rasant`), soit une liste d'identifiants de sources.

## Calibration des sources

1. **Positions nominales** issues de la CAO (`sources_M.json`).
2. **Positions mesurées** : une bille chromée Ø 20 mm au centre du plateau. Sous chaque spot, le reflet spéculaire vu depuis deux élévations du bras (poses connues par la mire) donne deux rayons, qui se croisent à la source. Contrôle par un pion d'ombre de 30 mm : la droite pion → ombre passe par la source. Objectif ±2 mm.
3. **Flux relatif et profil** : une photo du plateau fixe (plan connu, cases blanches mates) sous chaque spot ; on ajuste flux et exposant n du modèle E = flux × cos^n(angle à l'axe) / d².
4. Résultat rangé dans la mémoire de la carte lumière et recopié dans chaque projet. Une photo de contrôle du plateau en début de session signale une dérive de flux supérieure à 3 %.

Le vignettage de l'objectif multiplie toutes les images d'une vue par le même facteur en chaque pixel : il fausse l'albédo, pas les normales.

## Méthode d'analyse

Code : [`analyse/lumiere/photometric_stereo.py`](../../analyse/lumiere/photometric_stereo.py), tests : [`analyse/lumiere/test_photometric_stereo.py`](../../analyse/lumiere/test_photometric_stereo.py).

**Stéréo photométrique, pour une vue** (caméra et plateau immobiles) :

1. Photos linéaires : DNG/ProRAW de préférence ; à défaut, JPEG linéarisé et validé sur une charte de gris.
2. Soustraction de la photo « noir » (tous spots éteints) : la boîte est ouverte sur deux côtés, la lumière de la pièce n'est pas négligeable.
3. Points 3D de départ : le plan du plateau, ou le maillage grossier de la photogrammétrie.
4. **Champ proche** : les spots sont à 16-25 cm d'un objet qui peut faire 15 cm, la direction et l'atténuation 1/d² changent d'un pixel à l'autre. Pour chaque pixel, on calcule direction et éclairement de chaque spot, on résout les normales et l'albédo par moindres carrés pondérés, en écartant les mesures dans l'ombre, saturées ou spéculaires, puis on intègre les normales en hauteur (Frankot-Chellappa) et on recommence 2 à 3 fois.
5. Le relief fin vient de la stéréo photométrique, la forme d'ensemble de la photogrammétrie : on garde les hautes fréquences de l'une et les basses de l'autre.

**Ombres** (spots rasants) : un point d'une arête est à l'intersection du rayon caméra vers l'arête et de la droite spot → bord de l'ombre sur une surface connue (plateau, mire). Sur une surface plane, une marche de hauteur h projette une ombre de longueur h / tan(élévation) : à 6°, 1 mm de haut donne 9,5 mm d'ombre, ce qui amplifie les petites hauteurs.

**Résultats sur données synthétiques** (6 spots hauts aux positions nominales, flux dispersés de ±20 %, bruit 0,2 %, vue de dessus à 0,1 mm/pixel) :

| Test | Résultat |
| --- | --- |
| Erreur médiane sur les normales, hypothèse « sources lointaines » | 6,3° |
| Même chose avec le modèle champ proche | **0,3°** |
| Hauteur d'une bosse de 1,000 mm retrouvée | 1,000 mm |
| Hauteur d'arête par l'ombre, erreur d'un pixel sur le bord | < 0,1 mm |

Ces chiffres valident la chaîne de calcul, pas la précision réelle. Sur de vraies pièces, trois effets vont dégrader le résultat : les reflets des matières brillantes, la lumière renvoyée par les murs blancs de la boîte (inter-réflexions), et l'erreur sur la position des spots. Ils seront mesurés en phase 2 sur les pièces étalons.

**Ce que reçoit l'agent** pour une vue PS : carte de normales (PNG 16 bits), albédo, hauteur (TIFF float32, mm, grille alignée sur la mire), carte d'écart à un plan ou à la CAO, et un `rapport.json` (planéité, profondeur des gravures, incertitude estimée).

## Variantes

| | Manuelle « diffus » | Manuelle « diffus + spots » | Pilotée |
| --- | --- | --- | --- |
| Diffus | D1, D2, interrupteur | D1, D2, interrupteur | D1, D2 réglables, D3 en option (bras) |
| Spots | aucun | B1, B3, C2, M1 + R1, R3 sur un sélecteur rotatif à 8 positions | 6 hauts + 4 rasants, un à la fois |
| Commande | aucune | l'appli dit « tournez sur 3 », puis vérifie sur l'image quel spot est allumé | BLE (direct ou via la base) |
| Alimentation | USB-C PD 15 V | USB-C PD 15 V | Bus d'accessoires 15 V, ou USB-C PD 15 V sans base |
| Courant constant | 1 AL8860 fixe | + 6 régulateurs linéaires AMC7135 (350 mA) sur 5 V | 3 AL8860 réglables |
| Métadonnées | `role: manuel`, sources déclarées par l'appli | idem, spot identifié par l'image | état renvoyé par la carte |
| Pour | Starter, photos à main levée | Starter, premiers essais de relief | Base motorisée et Pro |

La variante pilotée ne coûte qu'une vingtaine d'euros de plus que la manuelle avec spots (l'ESP32-C3 coûte 3 €). On recommande de ne pas développer la version manuelle avec spots, et de vendre aux clients du Starter la carte pilotée en mode BLE direct.

## Nomenclature (taille M)

Prix unitaires indicatifs, approximatifs, à confirmer sur devis (petites quantités, hors port).

**Pilotée**

| Composant | Qté | Rôle | Prix |
| --- | --- | --- | --- |
| ESP32-C3 SuperMini | 1 | Contrôleur, BLE, UART du bus | ~3 € |
| Module driver abaisseur AL8860 / PT4115, 1 A, entrée CTRL | 3 | D1, D2, spots | ~2 € pièce |
| Module PCA9555 (16 E/S I²C) | 1 | Aiguillage des spots | ~3 € |
| MOSFET AO3400 + résistances | 10 | Aiguillage côté masse | ~2 € le lot |
| LED 3535 IRC 95, 5000 K, sur étoile 20 mm | 10 | Spots | ~3,5 € pièce |
| Ruban COB 12 V IRC 95, 5000 K, 1 m | 1 | D1 + D2 (0,47 m utiles) | ~12 € |
| Plaque opale PMMA 2 mm, 2 bandes | 1 lot | Diffuseurs | ~4 € |
| Corniches, palets, pare-soleil imprimés PETG (~150 g) | 1 lot | Mécanique | ~4 € |
| Tube alu Ø 10 × 300 mm + collier | 1 | Mât | ~4 € |
| Câbles, connecteurs JST-XH, nappe | 1 lot | Câblage | ~8 € |
| NTC 10 kΩ, condensateurs, résistances | 1 lot | Mesure, filtres RC | ~1 € |
| Bille chromée Ø 20 + pion d'ombre | 1 | Calibration | ~3 € |
| **Total** | | | **~85 €** |

**Manuelle « diffus »** : déclencheur USB-C PD 15 V (~3 €), 1 driver AL8860 (~2 €), interrupteur (~1 €), ruban COB (~12 €), opale (~4 €), corniches imprimées (~3 €), câbles (~4 €) : **~30 €**.

**Manuelle « diffus + spots »** : la précédente + 6 spots (~21 €), 6 AMC7135 (~1 €), abaisseur 5 V (~2 €), sélecteur rotatif (~3 €), palets et mât (~6 €) : **~63 €**.

## Lumière structurée (V2)

But : un nuage de points dense et absolu sur les surfaces sans texture, en complément de la photogrammétrie.

| Option | Principe | Coût indicatif | Sécurité |
| --- | --- | --- | --- |
| **Projecteur DLP à LED** (module pico, ex. famille TI DLP) — recommandé | Franges à décalage de phase et codes de Gray, plein champ, caméra fixe | ~100 à 200 € (approximatif) | Pas de classe laser ; évaluation photobiologique IEC 62471, faible risque. |
| Ligne laser 650 nm classe 1 | Une ligne balayée par la rotation du plateau, triangulation | ~10 € | Classe 1 (≤ 0,39 mW en continu) obligatoire : la boîte est ouverte sur deux côtés, on ne peut pas confiner le faisceau. |
| Grille laser (élément diffractif) | Grille projetée, une image suffit | ~10 € | Souvent classe 2 ou plus : à éviter pour un produit grand public sans capot. |

**Enjeux laser** si l'option laser est retenue : classement du **produit fini** selon IEC/EN 60825-1 (le module seul ne suffit pas), viser la classe 1 ; émission seulement pendant la photo, durée bornée par le firmware et par un monostable matériel qui coupe le laser si le microcontrôleur se bloque ; verrou par contact quand le capot ou le bras n'est pas en place ; étiquetage ; pour les États-Unis, déclaration à la FDA (21 CFR 1040.10). Le projecteur à LED évite tout ce dossier, c'est pourquoi on le recommande.

## Fichiers

| Chemin | Contenu |
| --- | --- |
| `params_lumiere.py` | Cotes et positions des sources, passage repère CAO ↔ repère boîte |
| `cadquery/lumiere.py` | Modèle CadQuery (s'appuie sur `hardware/turntable`), STEP, fichiers de sources, contrôle d'éblouissement |
| `cadquery/render_lumiere.py` | Rendus PNG et carte des directions |
| `step/` | Une pièce par fichier + `assemblage_lumiere_el30.step` (boîte, bras et module lumière) |
| `sources/sources_{S,M,L}.json` | Sources nominales en repère boîte |
| `../../firmware/lumiere/` | Protocole, implémentation de référence, firmware ESP32-C3 |
| `../../analyse/lumiere/` | Stéréo photométrique et ombres |
| `../../schemas/` | Schéma des métadonnées d'éclairage et exemples |

```bash
pip install cadquery matplotlib numpy jsonschema pytest
python hardware/lumiere/cadquery/lumiere.py            # STEP + sources/*.json
python hardware/lumiere/cadquery/lumiere.py --verif    # tableaux de positions et d'éblouissement
xvfb-run -a python hardware/lumiere/cadquery/render_lumiere.py   # rendus (VTK a besoin d'un affichage)
python -m pytest analyse/lumiere firmware/lumiere/protocole schemas -q
```

## Points ouverts

1. **Mires** : la lèvre des corniches masque les 10 mm du haut des murs, et chaque palet rasant une case du fond. À intégrer dans le dessin des mires (fil « système visuel ») : pas de marqueur dans la bande haute des murs, coins du fond sans marqueur.
2. **Diamètre du plateau tournant** : le cahier des charges indique Ø 160 mm pour la taille M, la CAO du prototype Ø 200 mm. Les positions des palets rasants dépendent de cette cote.
3. **Inter-réflexions** sur les murs blancs : à mesurer sur pièce réelle. Si elles faussent trop la stéréo photométrique, prévoir un fond gris neutre amovible pour les séries PS.
4. **Échantillons de LED** : confirmer le modèle (IRC, R9, lot) et le flux à 700 mA sur trois références avant de commander.
5. **Tailles S et L** : positions mises à l'échelle seulement ; refaire le contrôle d'éblouissement quand leur CAO existera (bras de 200 et 450 mm).
6. **Firmware** : compiler pour l'ESP32-C3 et l'essayer sur carte ; relier le relais BLE ↔ bus dans le firmware de la base.

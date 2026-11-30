# Système visuel du plateau — spécification v2 (motif Tangify codé)

Ce dossier définit tout ce qui est imprimé dans la boîte de capture : le plateau fixe, le plateau tournant (anneau gradué et disque de pose amovible), le mur arrière et le mur de côté, pour les trois tailles S, M et L. Il fournit les fichiers prêts à imprimer, le fichier de configuration lu par la chaîne de mesure, et un banc de validation OpenCV sur rendus.

Un seul script (`vsys.py`) produit à la fois le dessin et la description géométrique lue par le moteur. Ce qui est imprimé et ce que le logiciel croit imprimé ne peuvent donc pas diverger.

**v2 (30 novembre 2026)** : plus aucun marqueur ArUco, ni sur le plateau fixe, ni sur les murs, ni sur le disque. Toute la boîte porte un seul motif, celui de Tangify (zd-2, « pièces de A + ombre »), et **c'est le motif lui-même qui code la position** : n'importe quel bloc de 4 × 4 cases dit où il se trouve dans la boîte, dans quel sens, et de quelle taille de kit il vient. Le motif zd-2 n'est pas validé côté marque : s'il change, on reprend `motif/dessin.py`.

![Maquette 3D de la boîte M](apercu/3d/hero_M.jpg)

![Plateau M](apercu/plateau_M.png)

## 1. Principe : un motif qui est le code, et des couches de lecture

| Couche | Où | Rôle | Lu par |
| --- | --- | --- | --- |
| Motif codé | plateau fixe, murs, disque (ton sur ton) | décor de marque, pose de la caméra, taille du kit, angle du plateau (méthode A), texture pour la photogrammétrie | notre moteur seulement |
| Angle | anneau du plateau tournant | angle du plateau, précis et absolu, sans le disque | OpenCV, et l'humain |
| Segmentation | disque de pose bleu ou vert | détourer l'objet par la couleur | OpenCV |
| Couleur et échelle | bande avant du plateau fixe, croix de contrôle | balance des blancs, correction couleur, contrôle de cote | OpenCV, contrôle qualité |
| Série | marge arrière du plateau fixe, pied du mur arrière | numéro de l'exemplaire, calibration liée | notre moteur |
| Lecture humaine | graduations, chiffres, vernier, index, règles, logo | régler et vérifier à l'œil | l'humain |

Règles graphiques communes : noir pur sur blanc mat pour tout ce qui doit être lu, une seule couleur saturée (le bleu de pose) réservée à la segmentation, gris pour tout ce qui est purement informatif (textes, logo). Le motif ne touche jamais l'anneau, la bande fixe, la bande de série, les pastilles, les textes, le logo ni les palets : ces zones sont réservées (masquées en blanc).

## 2. Tailles et cotes (mm)

| | S | M | L |
| --- | --- | --- | --- |
| Boîte intérieure (cube) | 160 | 240 | 360 |
| Plateau tournant Ø | 100 | 160 | 250 |
| Trou du plateau fixe Ø (R + 3) | 106 | 166 | 256 |
| Anneau gradué (R−2 à R−2−l), largeur l | 48 → 40, l = 8 | 78 → 66, l = 12 | 123 → 107, l = 16 |
| Disque de pose amovible Ø | 80 | 132 | 214 |
| Bande fixe de référence (R+3 à R+3+l) | 53 → 61 | 83 → 95 | 128 → 144 |
| Dessus du plateau tournant au-dessus du plateau fixe | 5 | 5 | 5 |
| Motif : pas des cases (20 cases par face) | 8 | 12 | 18 |
| Motif : trait des pièces / filet / ombre | 2,8 / 0,55 / 1,6 | 4,2 / 0,8 / 2,4 | 6,3 / 1,2 / 3,5 |
| Bloc lu (4 × 4 cases) | 32 | 48 | 72 |
| Pastilles couleur | 6 | 8 | 12 |

Les zones mécaniques (anneau, disque, bande fixe, trou, hauteur) viennent du fil « Concevoir le scanner à plateau tournant ». Le disque se pose dans un creux de 1 mm, tenu par 3 aimants Ø 6 × 2 à 0,3 × son rayon (à 15°, 135° et 255° du 0 mécanique), avec une languette détrompeur de 4 × 2 mm au 0.

La gamme est en boîtes cubiques (le papier A5/A4/A3 reste réservé au Starter à imprimer, hors de cette spécification). Sur le plateau fixe, le trou du plateau tournant et sa bande occupent l'essentiel de la surface, et les palets d'éclairage prennent trois coins : il y reste peu de blocs 4 × 4 entiers. Ce n'est pas gênant : la position se lit sur les murs, puis chaque coin de case du sol est prédit et mesuré (section 13).

## 3. Repères

**Repère boîte** (celui de `kit_<taille>.json`) : origine au coin intérieur avant-gauche du plateau fixe, X vers la droite le long du mur arrière, Y vers l'arrière, Z vers le haut. Mur arrière en Y = D, mur de côté en X = 0. La caméra est à l'avant (Y < 0). C'est le repère des mires de la PR #1.

**Repère plateau** : centré sur l'axe, (p, q) = (x, −y) de la feuille du disque ou de l'anneau, au-dessus du plateau fixe de `platter_h`. Un point du plateau vaut, dans le repère boîte : `centre + Rz(θ)·(p, q, 0)`, avec `centre = (W/2, D/2, 5)`.

**Angle θ** : rotation du plateau autour de Z, sens trigonométrique vu de dessus. La valeur lue sur le cadran en face de l'index avant vaut θ.

**Lien avec le repère mécanique** (`hardware/turntable/params.py`, PR #2 : origine au centre du plateau tournant, caméra vers +X, mur arrière en −X, mur de côté en −Y) : `X_méca = −(Y_boîte − D/2)`, `Y_méca = X_boîte − W/2` (W = D = H = côté du cube), `Z_méca = Z_boîte + dessus du plateau fixe`. Le 0° mécanique (+X, vers la caméra) est la direction de l'index avant : à θ = 0, le 0 du cadran, la languette du disque et l'index sont alignés.

## 4. Le motif codé

**Le dessin.** C'est le motif zd-2 de Tangify, repris tel quel (`motif/dessin.py`, géométrie copiée de `marque/exploration/zd-motif-ombre/scripts/zd.py`) : une grille de cases carrées ; chaque case porte 0, 2 ou 4 « bras » qui traversent ses côtés en leur milieu ; deux bras voisins font le pied de A (coude au pan coupé), quatre font la croix de A (équerre et fût dos à dos, joint « \ »). Les pièces sont des plaques posées, éclairées d'en haut à gauche : ombre franche de 26 unités (pour une case de 132), filet de 9. Avec une face de la couleur du fond, seule l'encre s'imprime (filet + ombre), en N100 sur le blanc, ton sur ton sur le disque.

**Le code.** Ce qui est tiré, ce sont les coins de la grille : un bit par coin. Les bras d'une case se déduisent des 4 coins qui l'entourent (un bras traverse un côté quand ses deux coins diffèrent), d'où 0, 2 ou 4 bras, jamais de bout perdu. Le champ de bits est choisi (recherche locale, `motif/champ.py`) pour que :

1. aucune case ne soit un fût droit, et aucune fenêtre 3 × 3 ne soit toute vide ou toute en croix (règles du motif zd-2) ;
2. aucune fenêtre alignée ne fasse un moulinet (quart de tour sans miroir) ;
3. **chaque bloc de 4 × 4 cases d'une face soit unique** dans les trois tailles réunies, **rotations comprises**, et différent de ses propres rotations.

Résultat : 2 601 blocs (3 tailles × 3 faces × 17 × 17), tous différents, rotations comprises. Le bloc lu donne donc la taille du kit, la face, la position absolue et le sens, sans s'appuyer sur l'ombre. Chaque case a un nombre pair de bras : un bras mal lu se voit tout de suite (contrôle de parité). 88 % des blocs diffèrent de tous les autres d'au moins 4 bras (2 au minimum) ; les blocs voisins se recoupent, et le vote entre eux écarte une lecture fausse.

**Contrôle anti-moulinet de Tangify** (le leur, au pixel, sur cinq calques : pièces, faces, ombre, silhouette, encre ; fenêtres de 1 à 10 cases centrées sur chaque coin et chaque centre de case) : 0 moulinet et 0 pièce fermée qui tourne sur les 9 faces. Le témoin de Tangify (croix gammée dessinée exprès) est bien attrapé.

**La boîte dépliée.** Une seule grille de 40 × 40 cases couvre la boîte dépliée : plateau fixe en bas à droite, mur arrière rabattu au-dessus, mur de côté rabattu à gauche (le quart haut-gauche n'existe pas). Coin (j, i) en coordonnées dépliées (u, v) = (−C + i·p, 2C − j·p), avec C le côté du cube et p le pas ; (u, v) = (X, Y) sur le plateau fixe, (X, D + Z) sur le mur arrière, (−Z, Y) sur le mur de côté. Le motif passe d'une face à l'autre sans raccord. Le disque porte le motif du plateau fixe qu'il recouvre : **à θ = 0, le motif du disque prolonge celui du plateau fixe**.

**Taille du kit.** Chaque taille a son propre champ (`motif/champ_S.npy`, `champ_M.npy`, `champ_L.npy`) : le bloc lu dit de quel kit il vient.

## 5. Protection : un visuel inexploitable sans notre moteur

Objectif : quelqu'un qui imprime nos visuels, ou une IA tierce qui les voit sur une photo, ne doit pas pouvoir s'en servir pour mesurer.

1. **Système de repère inventé** : aucun détecteur existant (ArUco, AprilTag, ChArUco, QR) ne lit le motif. Rien n'y ressemble à un marqueur : c'est le décor de la marque.
2. **Clé secrète** : sans les champs de bits (`motif/champ_*.npy`), le motif ne dit rien : on voit des pièces de A, pas des coordonnées. Les champs restent côté moteur (dépôt privé, serveur), jamais dans l'appli mobile ni dans un document public. Le fichier `kit_<taille>.json` décrit le dépliage et le pas, pas le code.
3. **Numéro de série par exemplaire** : une bande de 40 cellules dans la marge arrière du plateau fixe et une autre sur le mur arrière (`1101` + 24 bits de série + 8 bits de contrôle + `1011`), lue automatiquement grâce à la pose de la caméra. Chaque exemplaire a sa calibration mesurée en fin de fabrication (échelle réelle, couleurs du lot, excentricité et voile du plateau), stockée côté serveur et liée au compte du client. `python generate.py --serie 123456` produit les fichiers d'un exemplaire.
4. **Anneau d'angle maison** : séquence de 72 secteurs propre au produit (section 8).

Limite assumée : quelqu'un de déterminé peut relever tout le motif sur des photos nettes et reconstruire la carte. Ces protections rendent l'usage sans notre logiciel long et pénible, pas impossible. La vraie valeur reste le moteur et la calibration par exemplaire.

## 6. Aperçus

![Boîte M dépliée](apercu/boite_depliee_M.png)

| θ = 0° : le motif du disque prolonge le plateau fixe | θ = 37° : décalé |
| --- | --- |
| ![θ = 0](apercu/3d/detail0_M.jpg) | ![θ = 37](apercu/3d/detail37_M.jpg) |

## 7. Plateau fixe

- **Motif codé** partout où il reste de la place : hors trou et bande fixe, palets, bande avant, marge arrière (section 4).
- **Bande fixe de référence** (R+3 à R+3+l), face à l'anneau tournant :
  - un **vernier** de 11 traits espacés de 0,9° devant l'index avant : la graduation du plateau qui coïncide donne le dixième de degré (lecture humaine au 0,1° en M et L, plutôt 0,2 à 0,5° en S) ;
  - un **index principal** (triangle) au bout du trait 0 du vernier, et trois index secondaires à 90°, 180° et 270° pour lire de n'importe quel côté ;
  - des traits fixes tous les 10° en gris.
- **Bande avant** (côté utilisateur) : 14 pastilles couleur sur deux rangées, le logo discret, une règle de 100 mm (50 mm en S) et la pastille de taille.
- **Marge arrière** : deux croix de contrôle à distance nominale imprimée (entre les palets d'éclairage) et, au centre, la bande codée du numéro de série, visible des vues plongeantes.
- **Palets d'éclairage rasant** (module lumière, PR #3) : trois palets Ø 26 mm posés dans les coins arrière et avant-gauche, centres à 13 mm des deux murs concernés, soit (13, 13), (C−13, C−13) et (13, C−13) pour un cube de côté C (confirmé par le module lumière, `hardware/lumiere/sources/sources_{S,M,L}.json`). Le motif s'arrête à 1 mm de chaque palet et leur emplacement est tracé en pointillé gris.

## 8. Plateau tournant

### Anneau gradué et codé (étiquette annulaire, R−2 à R−2−l)

De l'extérieur vers l'intérieur :

1. **Graduations au degré**, longueurs 0,16 l (1°), 0,24 l (5°), 0,30 l (10°), traits de 0,18 à 0,28 mm selon la taille (0,3 à 0,45 mm pour les dizaines).
2. **Chiffres tous les 10°**, hauteur de capitale 0,2 l (1,6 / 2,4 / 3,2 mm), gras aux multiples de 90°, pied tourné vers l'extérieur pour être lisible depuis l'avant. Les valeurs croissent dans le sens horaire vu de dessus, comme un cadran.
3. **Code d'angle absolu** : 72 secteurs de 5°, noir = 1. La séquence est cyclique et toute fenêtre de 7 secteurs consécutifs (35°) est unique : n'importe quel arc de 35° visible donne l'angle à 5° près, sans marqueur. Elle compte au plus 4 secteurs identiques d'affilée et 34 secteurs noirs sur 72.

```
001011000100001011110010100100010101110100111101101100110000110100011001
```

Le secteur s couvre les valeurs de cadran [5s, 5s+5[. La valeur v est dessinée à l'angle plateau `φ = −90° − v`.

### Disque de pose amovible

- Fond **bleu de pose** plein, jusqu'au bord du disque. Une variante **verte** se pose à la place pour les objets bleus. Le logiciel sait quel disque est posé par sa couleur.
- **Motif codé ton sur ton** (bleu foncé `#00467F` sur le bleu, vert foncé `#007E3E` sur le vert) : le motif du plateau fixe qu'il recouvre. Plus de marqueurs ni de tuiles blanches.
- Repère de centrage : petite croix bleu clair.
- Triangle clair au 0 pour aligner la languette à l'œil.

## 9. Murs

Motif codé sur toute la hauteur utile (section 4), continu avec le plateau fixe au pied du mur. Les 10 mm du haut de chaque mur sont masqués par la lèvre des corniches d'éclairage (module lumière) : rien d'utile n'y est imprimé, rien n'y est imprimé. Pied du mur arrière : bande du numéro de série et logotype. Marge gauche : règle de hauteur Z depuis le pied du mur (traits tous les 5 mm, cotes tous les 50 mm). Bandeau bas : deux croix de contrôle à distance nominale imprimée. Le bord bas de chaque mur repose sur le plateau fixe.

## 10. Couleurs et segmentation

| Teinte | Usage | Impression | Écran (sRGB) |
| --- | --- | --- | --- |
| Noir | motif, graduations, code | N100 seul, jamais de noir quadri | `#000000` |
| Motif du disque | ton sur ton | bleu : C100 M60 N25 env. ; vert : C100 J100 N25 env. | `#00467F` / `#007E3E` |
| Blanc | fond | blanc du PVC mat, ou blanc de soulignement mat | `#FFFFFF` |
| Bleu de pose | disque standard | C100 M45 J0 N0 (L\*a\*b\* visé ≈ 47 / 2 / −50) | `#0072BC` |
| Vert de pose | disque pour objets bleus | C100 J100 | `#00A651` |
| Gris texte | légendes | N75 | `#5A5A5A` |
| Gris logo | logo, pastille de taille | N45 | `#9A9A9A` |

Pourquoi un bleu moyen et pas un fond blanc ou noir : les pièces mécaniques sont surtout grises, noires ou blanches. Un bleu de luminance moyenne (L\* ≈ 47) se distingue de toutes par la teinte, et des blanches et des noires aussi par la luminance. Le vert sert de repli pour les objets bleus.

Le motif du disque reste dans la teinte du fond (écart a\*b\* ≈ 10 en bleu, ≈ 12 en vert, sous le seuil de 22) : il ne change pas le détourage. La segmentation se fait dans le plan (a\*, b\*) : la couleur de référence est mesurée sur l'image même (médiane des pixels saturés du disque), puis tout pixel du disque à plus de 22 unités de cette référence est l'objet.

Les murs restent en noir et blanc. Pour les vues de côté où l'objet se découpe sur un mur, la chaîne de mesure peut soustraire l'image attendue du mur, puisqu'elle connaît sa pose et son dessin exact.

## 11. Calibration couleur et échelle

- **Pastilles** (bande avant du plateau fixe) : blanc, 4 gris (N8 à N3,5, dont un gris moyen ≈ 18 %), noir, bleu de pose, rouge, vert, bleu, cyan, magenta, jaune, orange. Leur centre est dans le fichier de configuration. Usage : balance des blancs sur les gris, puis matrice 3 × 3 de correction couleur ajustée sur les 14 pastilles.
- **Valeurs de référence** : les sRGB du fichier sont nominaux. Chaque lot d'impression doit être mesuré au spectrophotomètre (L\*a\*b\* D50) et ces valeurs remplacent `colors.patches` dans le `kit_<taille>.json` livré avec le lot.
- **Échelle** : la taille réelle vient des coins des cases du motif, pas de la règle. La règle et les croix servent au contrôle d'impression : mesurer la distance entre croix au pied à coulisse, et si l'écart dépasse la tolérance, inscrire le facteur d'échelle mesuré dans le fichier du lot.

## 12. Impression

- **Support** : PVC expansé blanc mat 3 mm (plateau fixe, murs), étiquette vinyle mat ou impression directe pour l'anneau et le disque (creux de 1 mm), impression UV à plat, 1 200 dpi minimum.
- **Finition** : mate impérative (brillance < 10 GU à 60°). Un vernis brillant crée des reflets qui effacent le motif.
- **Fichiers** : SVG et PDF vectoriels à l'échelle 1:1, textes vectorisés (aucune police à installer). Calques : `fond`, `trame` (le motif codé), `motif` (graduations, index, pastilles), `texte`, et `decoupe` en ton direct magenta « CutContour », 0,1 mm, à ne pas imprimer. Repères de coupe à 3 mm hors format.
- **Tolérances** :

| Grandeur | Tolérance |
| --- | --- |
| Échelle globale (croix de contrôle) | ± 0,1 % (± 0,24 mm sur 240) |
| Position de l'impression par rapport à la découpe | ± 0,5 mm (sans effet sur la mesure, qui utilise le motif imprimé) |
| Concentricité anneau / axe, disque / axe | ± 0,2 mm (contrôlée par l'excentricité mesurée) |
| Planéité des panneaux | ≤ 0,5 mm |
| Trait le plus fin | 0,18 mm (graduations S) ; filet du motif 0,55 mm (S) |
| Texte le plus petit | 1,2 mm de capitale |
| Noir | densité ≥ 1,6, N100 seul |

## 13. Chaîne de mesure (lecteur : `motif/lecteur.py`, assemblage : `validate.py`)

1. **Lecture du motif** : sur des imagettes de 160 px qui se recouvrent, l'histogramme des orientations des bords donne les deux directions de la grille, et la périodicité des bords parallèles le long de leur normale donne le pas (tous les bords parallèles d'une case sont aux mêmes positions modulo le pas). La grille est calée en cherchant le décalage qui laisse les coins des cases vides (les bras ne passent jamais par un coin). Chaque milieu de côté est lu (bras ou pas), chaque case doit avoir un nombre pair de bras, et chaque bloc 4 × 4 lu est cherché dans la table (rotations comprises). Dans une imagette, les blocs doivent s'accorder (même taille, même rotation, même translation).
2. **Taille du kit** par vote des blocs lus, puis **numéro de série** grâce à la pose.
3. **Pose de la caméra** : par face lue, homographie robuste, puis chaque coin de case est **affiné au dixième de pixel** par corrélation avec le dessin attendu, déformé par l'homographie (le motif est connu au trait près). Première pose par `solvePnPRansac` + Levenberg-Marquardt ; puis **tous les coins de toutes les faces fixes visibles**, y compris le sol où peu de blocs sont entiers, sont prédits par la pose, affinés de la même façon, et la pose est recalculée (deux tours). De 450 à 800 points par vue en M.
4. **Angle, méthode A** (principale) : l'image est redressée sur le plan du plateau grâce à la pose, puis comparée au dessin du disque : angle grossier par corrélation circulaire (déroulé polaire), puis angle et centre par recalage ECC (rotation + translation), l'objet posé étant exclu par sa couleur. Enfin chaque coin de case du disque est prédit, affiné par corrélation, et `solvePnP` donne la pose 6 degrés de liberté du disque : θ, centre réel et voile. Sans ce dernier pas, un voile de 0,15° coûtait jusqu'à 0,56° en vue rasante sur le banc réaliste.
5. **Angle, méthode B** (secours, sans le disque) : échantillonnage de l'anneau codé le long du cercle médian, corrélation avec la séquence pour l'angle à 5° près, puis phase de la composante de Fourier à 360 cycles par tour sur les graduations au degré pour la fraction de degré. Le centre du plateau vient de la méthode A (ou de la calibration de l'exemplaire).
6. **Segmentation** de l'objet sur le disque par distance chromatique.

## 14. Validation sur rendus

`validate.py` rend la boîte vue par un téléphone virtuel (champ horizontal 66°, 2000 × 1500 px, soit un quart des pixels d'un téléphone récent : cas défavorable), avec un objet cylindrique au centre, à 4 élévations (12°, 30°, 50°, 70°) et des azimuts tirés entre −35° et +35°, θ tiré au hasard. Dégradations appliquées : éclairage non uniforme, flou de mise au point, bruit capteur, compression JPEG. Le mode `--realiste` ajoute une excentricité de 0,3 mm, un voile du plateau de 0,15° et une calibration caméra imparfaite (focale ± 0,5 %, centre optique ± 3 px).

| Taille | Mode | Taille reconnue | N° de série lu | Angle A moy. (°) | Angle A max (°) | Angle B moy. (°) | Angle B max (°) | Reproj. RMS (px) | IoU moy. | IoU min |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S | idéal | 16/16 | 16/16 | 0,01 | 0,04 | 0,01 | 0,02 | 0,26 | 0,989 | 0,974 |
| S | réaliste | 16/16 | 16/16 | 0,04 | 0,16 | 0,01 | 0,04 | 0,55 | 0,990 | 0,974 |
| M | idéal | 16/16 | 16/16 | 0,01 | 0,04 | 0,00 | 0,01 | 0,34 | 0,990 | 0,975 |
| M | réaliste | 16/16 | 16/16 | 0,02 | 0,04 | 0,01 | 0,03 | 0,51 | 0,990 | 0,976 |
| L | idéal | 16/16 | 16/16 | 0,02 | 0,05 | 0,01 | 0,03 | 0,47 | 0,990 | 0,975 |
| L | réaliste | 16/16 | 16/16 | 0,03 | 0,09 | 0,03 | 0,12 | 0,74 | 0,991 | 0,976 |

Objectif du cahier des charges : 1° ou mieux. Pire cas mesuré (v2, motif Tangify codé, sans aucun marqueur) : 0,16° (méthode A, motif du disque) et 0,12° (méthode B, anneau seul), contre 0,14° et 0,10° en v1.1 avec marqueurs. Le motif est lu sur les 96 vues : taille du kit et numéro de série trouvés partout, 600 points mesurés par vue en moyenne (contre 100 à 200 coins de marqueurs), position de la caméra retrouvée à 0,01 à 0,04 mm près en mode idéal (en mode réaliste, l'erreur de focale de ± 0,5 % domine). Les objets testés sont gris alu, blanc, noir (disque bleu) et bleu (disque vert). Détail par vue : `validation/results_ideal.json` et `validation/results_realiste.json`. Rendus annotés (coins mesurés en vert, détourage en jaune) : `validation/rendu_*.jpg`.

![Rendu M, élévation 30°](validation/rendu_M_1_el30.jpg)

Ces chiffres valent pour des rendus : ils montrent que le dessin est lisible et que la géométrie est cohérente, pas la précision finale du produit. Il reste à confirmer sur photos réelles (distorsion de l'objectif, flou de bougé, reflets, planéité réelle).

## 15. Fichiers et utilisation

| Chemin | Contenu |
| --- | --- |
| `vsys.py` | paramètres, mise en page, export SVG, description du kit |
| `motif/dessin.py` | géométrie du motif zd-2 de Tangify (pièces, ombre, filet) |
| `motif/champ.py` | règles du code et génération des champs |
| `motif/champ_S.npy`, `champ_M.npy`, `champ_L.npy` | **la clé** : champs de bits du motif (secret, côté moteur uniquement) |
| `motif/lecteur.py` | décodeur : image → coins de cases et position absolue |
| `generate.py` | génère `out/<taille>/` |
| `validate.py` | rendus synthétiques et mesures OpenCV |
| `out/<taille>/plateau_fixe, arriere, cote, anneau, disque_bleu, disque_vert` `.svg` / `.pdf` | fichiers d'impression |
| `out/<taille>/kit_<taille>.json` | configuration lue par la chaîne de mesure |
| `validation/` | résultats et rendus annotés |
| `apercu/` | aperçus PNG, boîte dépliée, maquettes 3D (`apercu/3d/`) |
| `rendu3d/` | scène three.js des maquettes 3D (présentation, pas validation) |

```bash
pip install opencv-contrib-python numpy matplotlib cairosvg shapely
python visual/generate.py           # S, M, L
python visual/validate.py --n 16    # puis --realiste
```

## 16. Points ouverts

- Charte de la PR #6 intégrée (direction « atelier neutre ») : logotype recoloré en N45 (`logotype.svg`, recadré sur l'encre), textes en IBM Plex Mono, chiffres cardinaux de l'anneau en Schibsted Grotesk SemiBold, index fixes en noir (l'accent chêne `#A67B52` reste hors du champ caméra : molette, socle), corps du plateau tournant en encre `#1D1D1B`. Si le nom « mire » change, reprendre `brand/logo/logotype-noir.svg`, recadrer son viewBox et relancer `generate.py`.
- Motif : le zd-2 n'est pas validé côté Tangify. S'il change (trait, ombre, règles), reprendre `motif/dessin.py`, régénérer les champs si les règles changent (`motif/champ.py`) et relancer la validation.
- Faire valider le rendu imprimé du motif (filet de 0,55 mm en S, noir sur PVC mat) sur un premier tirage M.
- Lecteur : environ 15 s par photo de 3 Mpx en Python ; à porter et accélérer côté serveur.
- Reprendre l'appli de capture et `boards/` (PR #1) pour lire `kit_<taille>.json` à la place de `boards.json`.
- Mesurer les couleurs du premier lot imprimé et le facteur d'échelle réel.
- Valider sur photos réelles d'un prototype M.
- Prévoir, si besoin, un disque neutre gris moyen pour les objets très colorés ou réfléchissants.

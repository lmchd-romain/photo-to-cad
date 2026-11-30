# Système visuel du plateau — spécification v1.1

Ce dossier définit tout ce qui est imprimé dans la boîte de capture : le plateau fixe, le plateau tournant (anneau gradué et disque de pose amovible), le mur arrière et le mur de côté, pour les trois tailles S, M et L. Il fournit les fichiers prêts à imprimer, le fichier de configuration lu par la chaîne de mesure, et un banc de validation OpenCV sur rendus.

Un seul script (`vsys.py`) produit à la fois le dessin et les coordonnées 3D de chaque coin. Ce qui est imprimé et ce que le logiciel croit imprimé ne peuvent donc pas diverger.

![Maquette 3D de la boîte M](apercu/3d/hero_M.jpg)

![Plateau M](apercu/plateau_M.png)

## 1. Principe : cinq couches, chacune avec un rôle

| Couche | Où | Rôle | Lu par |
| --- | --- | --- | --- |
| Référence fixe | plateau fixe, murs | pose de la caméra dans le repère boîte (constellations de marqueurs) | OpenCV |
| Trame | toute la boîte, disque compris | esthétique, camouflage des marqueurs, texture pour la photogrammétrie, repère du 0 | l'œil, et la reconstruction 3D |
| Angle | anneau du plateau tournant + disque | angle du plateau, précis et absolu | OpenCV, et l'humain |
| Segmentation | disque de pose bleu ou vert | détourer l'objet par la couleur | OpenCV |
| Couleur et échelle | bande avant du plateau fixe, croix de contrôle | balance des blancs, correction couleur, contrôle de cote | OpenCV, contrôle qualité |
| Lecture humaine | graduations, chiffres, vernier, index, règles, logo | régler et vérifier à l'œil | l'humain |

Règles graphiques communes : noir pur sur blanc mat pour tout ce qui doit être détecté, une seule couleur saturée (le bleu de pose) réservée à la segmentation, gris pour tout ce qui est purement informatif (textes, logo). La trame de points (section 6) est le seul élément décoratif : elle ne touche jamais une zone de silence de marqueur, l'anneau, la bande fixe, la bande de série ni les pastilles.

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
| Murs : constellation, marqueur, nombre par mur | 15, 24 | 22, 24 | 30, 32 |
| Plateau fixe : constellation, marqueur, nombre | 9, 15 | 11, 24 | 15, 30 |
| Trame : pas de la grille de points | 2,1 | 2,6 | 3,0 |
| Disque : 12 marqueurs, côté / rayon des centres | 9,5 / 32,6 | 15,2 / 54,7 | 23,75 / 89,8 |
| Pastilles couleur | 6 | 8 | 12 |

Les zones mécaniques (anneau, disque, bande fixe, trou, hauteur) viennent du fil « Concevoir le scanner à plateau tournant ». Le disque se pose dans un creux de 1 mm, tenu par 3 aimants Ø 6 × 2 à 0,3 × son rayon (à 15°, 135° et 255° du 0 mécanique), avec une languette détrompeur de 4 × 2 mm au 0.

La gamme est en boîtes cubiques (le papier A5/A4/A3 reste réservé au Starter à imprimer, hors de cette spécification). Sur le plateau fixe, le trou du plateau tournant et sa bande occupent l'essentiel de la surface, et les palets d'éclairage prennent trois coins : il n'y reste que des bandes étroites. Un damier y laissait des cases isolées et presque aucun coin ChArUco valide ; le plateau fixe porte donc une **constellation** de marqueurs plus petits. Depuis la v1.1, les murs aussi : voir section 6.

## 3. Repères

**Repère boîte** (celui de `kit_<taille>.json`) : origine au coin intérieur avant-gauche du plateau fixe, X vers la droite le long du mur arrière, Y vers l'arrière, Z vers le haut. Mur arrière en Y = D, mur de côté en X = 0. La caméra est à l'avant (Y < 0). C'est le repère des mires de la PR #1.

**Repère plateau** : centré sur l'axe, (p, q) = (x, −y) de la feuille du disque ou de l'anneau, au-dessus du plateau fixe de `platter_h`. Un point du plateau vaut, dans le repère boîte : `centre + Rz(θ)·(p, q, 0)`, avec `centre = (W/2, D/2, 5)`.

**Angle θ** : rotation du plateau autour de Z, sens trigonométrique vu de dessus. La valeur lue sur le cadran en face de l'index avant vaut θ.

**Lien avec le repère mécanique** (`hardware/turntable/params.py`, PR #2 : origine au centre du plateau tournant, caméra vers +X, mur arrière en −X, mur de côté en −Y) : `X_méca = −(Y_boîte − D/2)`, `Y_méca = X_boîte − W/2` (W = D = H = côté du cube), `Z_méca = Z_boîte + dessus du plateau fixe`. Le 0° mécanique (+X, vers la caméra) est la direction de l'index avant : à θ = 0, le 0 du cadran, la languette du disque et l'index sont alignés.

## 4. Marqueurs et identifiants

**Dictionnaire maison `P2C_5X5_750_v1`** pour tout le kit : 750 marqueurs au format ArUco 5 × 5 (bordure noire, 25 bits, jusqu'à 2 bits corrigés), mais avec des motifs propres, générés par `cv2.aruco.extendDictionary` à partir d'une graine secrète et figés dans `dictionnaire/p2c_5x5_750_v1.npy`. Le détecteur reste celui d'OpenCV, donc la robustesse est celle d'ArUco. Vérifié sur une planche : notre détecteur trouve 27 marqueurs sur 27, les dictionnaires standard (`DICT_4X4`, `5X5`, `6X6`, `ARUCO_ORIGINAL`, `APRILTAG_25h9`, `36h11`) n'en trouvent aucun. Voir la section 5 pour la protection.

Chaque taille a son propre bloc de 250 identifiants : le logiciel reconnaît la taille du kit, la face vue et le disque posé à partir des seuls identifiants détectés.

| Plage dans le bloc | Face | S (250–499) | M (0–249) | L (500–749) |
| --- | --- | --- | --- | --- |
| +0 à +129 | plateau fixe | 250–264 | 0–23 | 500–529 |
| +130 à +169 | mur arrière | 380–403 | 130–153 | 630–661 |
| +170 à +209 | mur de côté | 420–443 | 170–193 | 670–701 |
| +210 à +221 | disque bleu (12 marqueurs) | 460–471 | 210–221 | 710–721 |
| +222 à +233 | disque vert (12 marqueurs) | 472–483 | 222–233 | 722–733 |
| +234 à +249 | réservé (accessoires, disques futurs) | | | |

Pour limiter les fausses détections, la chaîne de mesure ne garde que les identifiants du bloc de la taille identifiée.

Les mires de la PR #1 (dictionnaire standard `DICT_5X5_100`, fond 0–26, arrière 27–53, côté 54–71) sont remplacées par ce système.

## 5. Protection : un visuel inexploitable sans notre moteur

Objectif : quelqu'un qui imprime nos visuels, ou une IA tierce qui les voit sur une photo, ne doit pas pouvoir s'en servir pour mesurer.

1. **Dictionnaire maison** (section 4) : aucun détecteur standard ne reconnaît nos marqueurs. Le fichier du dictionnaire et sa graine restent côté moteur (dépôt privé, serveur), jamais dans l'appli mobile ni dans un document public.
2. **Carte et géométrie non publiées** : rien d'imprimé ne dit quel dictionnaire, quels identifiants ou quelles cotes sont utilisés. Les coordonnées 3D de chaque coin ne vivent que dans `kit_<taille>.json`, chargé par le moteur.
3. **Numéro de série par exemplaire** : une bande de 40 cellules dans la marge arrière du plateau fixe et une autre sur le mur arrière (`1101` + 24 bits de série + 8 bits de contrôle + `1011`), lue automatiquement grâce à la pose de la caméra. Chaque exemplaire a sa calibration mesurée en fin de fabrication (échelle réelle, couleurs du lot, excentricité et voile du plateau), stockée côté serveur et liée au compte du client. `python generate.py --serie 123456` produit les fichiers d'un exemplaire.
4. **Anneau d'angle maison** : séquence de 72 secteurs propre au produit (section 8).

Limite assumée : quelqu'un de déterminé peut relever les motifs sur une photo nette et reconstruire un dictionnaire, ou mesurer un exemplaire. Ces protections rendent l'usage sans notre logiciel long et pénible, pas impossible. La vraie valeur reste le moteur et la calibration par exemplaire.

## 6. Trame : un grand motif de points, avec les marqueurs cachés dedans

Toute la boîte est couverte d'un seul motif de points noirs semi-aléatoire. Il est défini sur la boîte **dépliée** : plateau fixe au centre, mur arrière rabattu vers l'arrière, mur de côté rabattu vers la gauche. Les points tombent sur une grille hexagonale avec une gigue aléatoire (graine fixe), et leur diamètre suit un champ lisse : des « rides » orientées à 30° (longueur d'onde 70 mm en M), ondulées et modulées par deux ondes plus lentes. Là où le champ est faible, les points disparaissent ; là où il est fort, ils atteignent 56 % du pas.

- **Continuité** : aux plis plateau / murs, la trame se prolonge sans raccord. Le disque de pose porte la même trame, ton sur ton (bleu foncé `#00467F` sur le bleu de pose, vert foncé `#007E3E` sur le vert), tirée de la même grille : **à θ = 0, les rides du disque prolongent exactement celles du plateau fixe**, de part et d'autre de l'anneau. C'est un repère du 0 lisible de loin, en plus du triangle et du vernier. Tourné, le disque montre des rides désalignées.
- **Marqueurs cachés** : les marqueurs ne sont plus rangés en damier. Sur les murs, ils gardent les emplacements des cases blanches d'un damier (quinconce) mais chacun est tourné au hasard (± 40°) et légèrement décalé ; sur le plateau fixe, ils sont tirés au hasard dans la place libre, avec une distance mini entre centres qui garantit que deux tuiles ne se touchent sous aucune rotation. Positions et angles sont dans `kit_<taille>.json` comme avant. Les cases noires des damiers ont disparu : la trame remplit l'espace et les marqueurs se fondent dedans.
- **Zones protégées** : chaque point reste à au moins 0,9 mm (M) de toute encre et de toute zone réservée : zone de silence d'un module autour de chaque marqueur (+ 0,4 mm au sol, + 0,6 mm aux murs), trou et bande fixe, palets, pastilles, règle, bande de série, textes, logotype, 10 mm du haut des murs.
- **Impression** : noir N100 seul, aucun gris tramé, donc des points nets. Le plus petit point fait 0,36 mm (M).
- **Photogrammétrie** : la trame donne des milliers de points d'intérêt sur des surfaces qui étaient blanches, utiles pour la reconstruction multi-vues et le suivi entre photos.
- **Prix payé** : les coins ChArUco des murs disparaissent (la pose vient des coins des marqueurs) et le plateau fixe passe de 30 à 24 marqueurs en M. La validation (section 14) reste au même niveau : pire cas 0,14° au lieu de 0,12°, toujours 7 fois sous l'objectif de 1°, série lue et taille reconnue sur 96 vues sur 96.

![Boîte M dépliée](apercu/boite_depliee_M.png)

| θ = 0° : rides alignées | θ = 37° : rides désalignées |
| --- | --- |
| ![θ = 0](apercu/3d/detail0_M.jpg) | ![θ = 37](apercu/3d/detail37_M.jpg) |


## 7. Plateau fixe

- **Constellation de marqueurs** : tirés au hasard (graine fixe) dans la place libre entre la marge arrière et la bande avant, hors bande fixe et palets, tournés au hasard (section 6). Les coins de chaque marqueur sont dans le fichier de configuration.
- **Bande fixe de référence** (R+3 à R+3+l), face à l'anneau tournant :
  - un **vernier** de 11 traits espacés de 0,9° devant l'index avant : la graduation du plateau qui coïncide donne le dixième de degré (lecture humaine au 0,1° en M et L, plutôt 0,2 à 0,5° en S) ;
  - un **index principal** (triangle) au bout du trait 0 du vernier, et trois index secondaires à 90°, 180° et 270° pour lire de n'importe quel côté ;
  - des traits fixes tous les 10° en gris.
- **Bande avant** (côté utilisateur) : 14 pastilles couleur sur deux rangées, le logo discret, une règle de 100 mm (50 mm en S) et la pastille de taille.
- **Marge arrière** : deux croix de contrôle à distance nominale imprimée (entre les palets d'éclairage) et, au centre, la bande codée du numéro de série, visible des vues plongeantes.
- **Palets d'éclairage rasant** (module lumière, PR #3) : trois palets Ø 26 mm posés dans les coins arrière et avant-gauche, centres à 13 mm des deux murs concernés, soit (13, 13), (C−13, C−13) et (13, C−13) pour un cube de côté C (confirmé par le module lumière, `hardware/lumiere/sources/sources_{S,M,L}.json`). Aucune case n'est imprimée sous un palet (garde de 1 mm) et leur emplacement est tracé en pointillé gris.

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

- Fond **bleu de pose** plein, jusqu'au bord du disque. Une variante **verte** se pose à la place pour les objets bleus. Le logiciel sait quel disque est posé grâce aux identifiants.
- **12 marqueurs ArUco** sur tuiles blanches (marge d'un module), tous les 30° à partir de 15°, haut du marqueur vers l'extérieur, aussi près du bord que possible pour rester visibles quand l'objet est gros. Le 0° reste libre pour la languette.
- Repère de centrage : petite croix bleu clair. La trame ton sur ton (section 6) remplace les anciens cercles.
- Triangle clair au 0 pour aligner la languette à l'œil.

## 9. Murs

Constellation de 24 (S, M) ou 32 (L) marqueurs par mur, tournés et décalés dans la trame (section 6). Les 10 mm du haut de chaque mur sont masqués par la lèvre des corniches d'éclairage (module lumière) : rien d'utile n'y est imprimé, rien n'y est imprimé. Pied du mur arrière : bande du numéro de série et logotype. Marge gauche : règle de hauteur Z depuis le pied du mur (traits tous les 5 mm, cotes tous les 50 mm). Bandeau bas : deux croix de contrôle à distance nominale imprimée. Le bord bas de chaque mur repose sur le plateau fixe.

## 10. Couleurs et segmentation

| Teinte | Usage | Impression | Écran (sRGB) |
| --- | --- | --- | --- |
| Noir | marqueurs, trame, graduations, code | N100 seul, jamais de noir quadri | `#000000` |
| Trame du disque | points ton sur ton | bleu : C100 M60 N25 env. ; vert : C100 J100 N25 env. | `#00467F` / `#007E3E` |
| Blanc | fond | blanc du PVC mat, ou blanc de soulignement mat | `#FFFFFF` |
| Bleu de pose | disque standard | C100 M45 J0 N0 (L\*a\*b\* visé ≈ 47 / 2 / −50) | `#0072BC` |
| Vert de pose | disque pour objets bleus | C100 J100 | `#00A651` |
| Gris texte | légendes | N75 | `#5A5A5A` |
| Gris logo | logo, pastille de taille | N45 | `#9A9A9A` |

Pourquoi un bleu moyen et pas un fond blanc ou noir : les pièces mécaniques sont surtout grises, noires ou blanches. Un bleu de luminance moyenne (L\* ≈ 47) se distingue de toutes par la teinte, et des blanches et des noires aussi par la luminance. Le vert sert de repli pour les objets bleus.

La trame du disque reste dans la teinte du fond (écart a\*b\* ≈ 10 en bleu, ≈ 12 en vert, sous le seuil de 22) et ses points sont plus petits que l'ouverture morphologique : elle ne change pas le détourage. La segmentation se fait dans le plan (a\*, b\*) : la couleur de référence est mesurée sur l'image même (médiane des pixels saturés du disque), puis tout pixel du disque à plus de 22 unités de cette référence est l'objet. Les tuiles des marqueurs, dont la position est connue grâce à θ, sont exclues.

Les murs restent en noir et blanc. Pour les vues de côté où l'objet se découpe sur un mur, la chaîne de mesure peut soustraire l'image attendue du mur, puisqu'elle connaît sa pose et son dessin exact.

## 11. Calibration couleur et échelle

- **Pastilles** (bande avant du plateau fixe) : blanc, 4 gris (N8 à N3,5, dont un gris moyen ≈ 18 %), noir, bleu de pose, rouge, vert, bleu, cyan, magenta, jaune, orange. Leur centre est dans le fichier de configuration. Usage : balance des blancs sur les gris, puis matrice 3 × 3 de correction couleur ajustée sur les 14 pastilles.
- **Valeurs de référence** : les sRGB du fichier sont nominaux. Chaque lot d'impression doit être mesuré au spectrophotomètre (L\*a\*b\* D50) et ces valeurs remplacent `colors.patches` dans le `kit_<taille>.json` livré avec le lot.
- **Échelle** : la taille réelle vient des coins des marqueurs, pas de la règle. La règle et les croix servent au contrôle d'impression : mesurer la distance entre croix au pied à coulisse, et si l'écart dépasse la tolérance, inscrire le facteur d'échelle mesuré dans le fichier du lot.

## 12. Impression

- **Support** : PVC expansé blanc mat 3 mm (plateau fixe, murs), étiquette vinyle mat ou impression directe pour l'anneau et le disque (creux de 1 mm), impression UV à plat, 1 200 dpi minimum.
- **Finition** : mate impérative (brillance < 10 GU à 60°). Un vernis brillant crée des reflets qui effacent les marqueurs.
- **Fichiers** : SVG et PDF vectoriels à l'échelle 1:1, textes vectorisés (aucune police à installer). Calques : `fond`, `motif`, `texte`, et `decoupe` en ton direct magenta « CutContour », 0,1 mm, à ne pas imprimer. Repères de coupe à 3 mm hors format.
- **Tolérances** :

| Grandeur | Tolérance |
| --- | --- |
| Échelle globale (croix de contrôle) | ± 0,1 % (± 0,24 mm sur 240) |
| Position de l'impression par rapport à la découpe | ± 0,5 mm (sans effet sur la mesure, qui utilise les coins imprimés) |
| Concentricité anneau / axe, disque / axe | ± 0,2 mm (contrôlée par l'excentricité mesurée) |
| Planéité des panneaux | ≤ 0,5 mm |
| Trait le plus fin | 0,18 mm (graduations S) |
| Texte le plus petit | 1,2 mm de capitale |
| Noir | densité ≥ 1,6, N100 seul |

## 13. Chaîne de mesure (implémentée dans `validate.py`)

1. **Détection** des marqueurs (`ArucoDetector` avec le dictionnaire maison, affinage sous-pixel), identification de la taille et du disque, lecture du numéro de série.
2. **Pose de la caméra** : coins des marqueurs des trois faces fixes → `solvePnPRansac` puis raffinement de Levenberg-Marquardt.
3. **Angle, méthode A** (principale) : pose 6 degrés de liberté du disque par `solvePnP` sur les coins de ses marqueurs, exprimée dans le repère boîte grâce à la pose de la caméra. θ est le lacet de cette pose ; le voile du plateau et son centre réel sortent du même calcul et servent de contrôle mécanique. Une simple rétroprojection sur le plan nominal ne suffit pas : en vue rasante, un voile de 0,2° fausse l'angle de 0,5°.
4. **Angle, méthode B** (secours, sans marqueur) : échantillonnage de l'anneau codé le long du cercle médian, corrélation avec la séquence pour l'angle à 5° près, puis phase de la composante de Fourier à 360 cycles par tour sur les graduations au degré pour la fraction de degré. Le centre et le voile du plateau viennent de sa calibration (méthode A, mesurée une fois et enregistrée) : sans elle, une excentricité de 0,3 mm coûte environ 0,25°.
5. **Segmentation** de l'objet sur le disque par distance chromatique.

## 14. Validation sur rendus

`validate.py` rend la boîte vue par un téléphone virtuel (champ horizontal 66°, 2000 × 1500 px, soit un quart des pixels d'un téléphone récent : cas défavorable), avec un objet cylindrique au centre, à 4 élévations (12°, 30°, 50°, 70°) et des azimuts tirés entre −35° et +35°, θ tiré au hasard. Dégradations appliquées : éclairage non uniforme, flou de mise au point, bruit capteur, compression JPEG. Le mode `--realiste` ajoute une excentricité de 0,3 mm, un voile du plateau de 0,15° et une calibration caméra imparfaite (focale ± 0,5 %, centre optique ± 3 px).

| Taille | Mode | Taille reconnue | N° de série lu | Angle A moy. (°) | Angle A max (°) | Angle B moy. (°) | Angle B max (°) | Reproj. RMS (px) | IoU moy. | IoU min |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S | idéal | 16/16 | 16/16 | 0,02 | 0,10 | 0,01 | 0,03 | 0,41 | 0,989 | 0,975 |
| S | réaliste | 16/16 | 16/16 | 0,04 | 0,11 | 0,03 | 0,09 | 0,58 | 0,989 | 0,975 |
| M | idéal | 16/16 | 16/16 | 0,01 | 0,05 | 0,01 | 0,03 | 0,50 | 0,991 | 0,977 |
| M | réaliste | 16/16 | 16/16 | 0,02 | 0,13 | 0,02 | 0,08 | 0,60 | 0,990 | 0,977 |
| L | idéal | 16/16 | 16/16 | 0,01 | 0,07 | 0,01 | 0,04 | 0,55 | 0,991 | 0,977 |
| L | réaliste | 16/16 | 16/16 | 0,04 | 0,14 | 0,04 | 0,10 | 0,75 | 0,991 | 0,978 |

Objectif du cahier des charges : 1° ou mieux. Pire cas mesuré (v1.1, avec la trame et sans ChArUco) : 0,14° (méthode A) et 0,10° (méthode B, anneau seul), contre 0,12° et 0,10° en v1. Le détourage est mesuré sur le disque, tuiles des marqueurs exclues ; les objets testés sont gris alu, blanc, noir (disque bleu) et bleu (disque vert). Détail par vue : `validation/results_ideal.json` et `validation/results_realiste.json`. Rendus annotés : `validation/rendu_*.jpg`.

![Rendu M, élévation 30°](validation/rendu_M_1_el30.jpg)

Ces chiffres valent pour des rendus : ils montrent que le dessin est lisible et que la géométrie est cohérente, pas la précision finale du produit. Il reste à confirmer sur photos réelles (distorsion de l'objectif, flou de bougé, reflets, planéité réelle).

## 15. Fichiers et utilisation

| Chemin | Contenu |
| --- | --- |
| `vsys.py` | paramètres, mise en page, export SVG, coordonnées 3D |
| `dictionnaire/p2c_5x5_750_v1.npy` | dictionnaire maison (secret, côté moteur uniquement) |
| `generate.py` | génère `out/<taille>/` |
| `validate.py` | rendus synthétiques et mesures OpenCV |
| `out/<taille>/plateau_fixe, arriere, cote, anneau, disque_bleu, disque_vert` `.svg` / `.pdf` | fichiers d'impression |
| `out/<taille>/kit_<taille>.json` | configuration lue par la chaîne de mesure |
| `validation/` | résultats et rendus annotés |
| `apercu/` | aperçus PNG, boîte dépliée, maquettes 3D (`apercu/3d/`) |
| `rendu3d/` | scène three.js des maquettes 3D (présentation, pas validation) |

```bash
pip install opencv-contrib-python numpy matplotlib cairosvg
python visual/generate.py           # S, M, L
python visual/validate.py --n 16    # puis --realiste
```

## 16. Points ouverts

- Charte de la PR #6 intégrée (direction « atelier neutre ») : logotype recoloré en N45 (`logotype.svg`, recadré sur l'encre), textes en IBM Plex Mono, chiffres cardinaux de l'anneau en Schibsted Grotesk SemiBold, index fixes en noir (l'accent chêne `#A67B52` reste hors du champ caméra : molette, socle), corps du plateau tournant en encre `#1D1D1B`. Si le nom « mire » change, reprendre `brand/logo/logotype-noir.svg`, recadrer son viewBox et relancer `generate.py`.
- Trame : faire valider le rendu imprimé (densité du noir des petits points sur PVC mat, impression d'ensemble) sur un premier tirage M.
- Reprendre l'appli de capture et `boards/` (PR #1) pour lire `kit_<taille>.json` à la place de `boards.json`.
- Mesurer les couleurs du premier lot imprimé et le facteur d'échelle réel.
- Valider sur photos réelles d'un prototype M.
- Prévoir, si besoin, un disque neutre gris moyen pour les objets très colorés ou réfléchissants.

# Du téléphone à Claude sans transfert manuel

## Le parcours utilisateur

1. **Une seule fois** : sur le téléphone, ouvrir l'appli et toucher « Activer l'envoi automatique » (le compte
   est créé sans mot de passe). Sur l'ordinateur, ajouter le connecteur photo-to-cad dans Claude
   (Paramètres > Connecteurs > ajouter `https://<serveur>/mcp`). Claude ouvre une page avec un **QR code** :
   l'utilisateur le scanne avec le téléphone, touche « Autoriser », et c'est lié. Ni mot de passe, ni copier-coller.
2. **À chaque objet** : prendre les photos dans la boîte. Chaque photo part vers le cloud dès qu'elle est prise
   (avec reprise automatique si le réseau coupe).
3. Sur l'ordinateur : « Claude, modélise l'objet que je viens de photographier ». Claude retrouve le dernier
   projet, calcule les poses, mesure, propose les cotes, puis écrit le script Fusion 360 paramétrique.

```
 Téléphone (appli web /capture/)            Cloud photo-to-cad                         Ordinateur
 ───────────────────────────────            ──────────────────                         ──────────
 prise de vue ──PUT photo──────────────▶  API REST  ──▶ stockage R2 (UE)
              ──PUT projet.json────────▶      │
                                              │          ◀── Claude Desktop / claude.ai / Claude Code
 scan du QR ──POST /pair/<code>/approve─▶  OAuth 2.1 ◀───────── ajout du connecteur (page avec QR code)
                                              │
                                          MCP distant (/mcp) ◀── list_projects, analyze_project,
                                          moteur OpenCV           measure_points, rectify_plane,
                                                                  fusion_script…
```

## Les trois modes

| Mode | Pour qui | Transfert | Données |
| --- | --- | --- | --- |
| **Cloud** (recommandé, payant) | tout le monde | automatique | stockées chez nous (UE), supprimables à tout moment |
| **Zip + MCP local** (gratuit, confidentialité) | utilisateurs prudents, pros sous NDA | export zip, puis AirDrop, e-mail, câble ou dossier synchronisé | restent sur l'ordinateur |
| **Zip glissé dans Claude** | dépannage | export zip | dans la conversation Claude de l'utilisateur |

Le zip contient tout (photos, `projet.json`, géométrie des mires) : voir [format-projet.md](format-projet.md).
Le serveur MCP local importe tout seul les zips qu'il trouve dans Téléchargements, Bureau ou `~/Photo-to-CAD` ;
avec un dossier iCloud Drive ou Google Drive ajouté à `P2C_INBOX`, le mode local devient lui aussi presque
automatique.

## Composants

| Élément | Fichier | Rôle |
| --- | --- | --- |
| Appli de capture | `capture/app.html` (source), `capture/index.html` (servie sous `/capture/`) | prise de vue guidée, envoi automatique, export zip, appairage par QR |
| Bibliothèque | `p2c/` | format (`project.py`), mires (`boards.py`), vision (`vision.py`), analyse et mesures (`analysis.py`), script Fusion (`fusion.py`), stockage (`storage.py`) |
| Outils MCP | `p2c/mcp_tools.py` | les mêmes outils en local et à distance |
| Serveur cloud | `p2c/server.py` (`p2c-server`) | comptes, API REST, OAuth 2.1, MCP HTTP, espace client web (`web/`) |
| MCP local | `p2c/local.py` (`p2c-mcp`) | stdio, import automatique des zips |
| Skill Claude | `skills/fusion360-from-photos/SKILL.md` | méthode de mesure et de modélisation (aussi servie par l'outil `get_modeling_guide`) |
| Déploiement | `Dockerfile`, `deploy/cloudflare/` | conteneur Python derrière un Worker, stockage R2 |

## Outils MCP

| Outil | Rôle |
| --- | --- |
| `list_projects`, `get_project` | projets de l'utilisateur, photos, angles, éclairage |
| `analyze_project` | détection des mires, calibration de l'objectif, pose de chaque photo (mise en cache) |
| `view_photo`, `zoom_photo` | voir une photo avec graduations en pixels, agrandir pour pointer au pixel près |
| `rectify_plane` | vue orthogonale à l'échelle d'un plan (fond, dessus d'une pièce, parois) |
| `measure_points` | triangulation de points vus sur plusieurs photos, distances entre eux |
| `measure_on_plane` | points d'une seule photo projetés sur un plan connu |
| `check_overlay` | dessine des pavés ou segments 3D sur une photo pour vérifier mesures et modèle |
| `save_measurements`, `fusion_script`, `get_modeling_guide` | cotes retenues, script Fusion 360 paramétrique, méthode |
| `delete_project` | suppression (cloud) ; `import_project_zip`, `export_file` (local) |

## Authentification

- **Appli** : `POST /api/v1/accounts` crée un compte anonyme et un jeton d'appareil (1 an), gardé dans le
  navigateur du téléphone. Un e-mail pourra être rattaché plus tard (récupération, facturation).
- **Connecteur Claude** : OAuth 2.1 standard (métadonnées RFC 9728 et RFC 8414, enregistrement dynamique des
  clients, PKCE S256, jetons d'accès d'une heure, jetons de rafraîchissement à rotation). La page d'autorisation
  affiche un QR code qui ouvre l'appli sur `/capture/#lier=<code>` ; le téléphone, déjà connecté, valide. Chaque
  connecteur lié apparaît dans l'espace client (`GET /api/v1/connections`) et se révoque d'un clic.
- **Espace client web** : même principe, QR code scanné par l'appli (`/api/v1/auth/web/start`), cookie de session.

## Hébergement et coûts

Hypothèses : un projet = 9 photos de 12 Mpx (environ 40 Mo), une analyse = 10 à 30 s de calcul.

| Option | Coût fixe | Coût variable (1 000 projets/mois) | Remarques |
| --- | --- | --- | --- |
| **Cloudflare Workers + Containers + R2 (UE)** | 5 $/mois (offre Workers Paid) | conteneur : 375 vCPU-min et 25 Gio-h inclus, puis 0,000020 $/vCPU-s et 0,0000025 $/Gio-s, soit environ 0 à 10 $ ; R2 : 0,015 $/Go-mois au-delà de 10 Go, sorties gratuites, soit environ 0,5 $ | s'endort quand personne ne s'en sert ; données en juridiction UE ; pas de serveur à maintenir |
| VPS en France (Scaleway, OVH) + stockage S3 | 7 à 15 €/mois | faible | hébergeur français, mais mises à jour et sauvegardes à notre charge |
| Hébergement chez l'utilisateur (MCP local) | 0 € | 0 € | offert dans l'offre gratuite |

**Recommandation : Cloudflare.** Moins de 15 $ par mois jusqu'à environ 1 000 projets mensuels, aucun serveur à
administrer, stockage en Europe et sorties gratuites (les photos sont relues par Claude). Le code reste portable :
le même conteneur tourne sur un VPS si besoin (variables `P2C_S3_*` vers n'importe quel stockage S3).

Prix relevés dans la documentation Cloudflare le 29/11/2026. Le coût de l'API Claude pour la génération dans
l'appli est traité dans [offres-et-paiement.md](offres-et-paiement.md).

## Sécurité et RGPD

- **Données traitées** : photos (peuvent montrer un intérieur, une main, un visage : à traiter comme données
  personnelles), identifiant de compte, e-mail facultatif, journaux techniques. Pas de géolocalisation : l'appli
  n'envoie pas l'EXIF GPS (à retirer côté appli avant l'envoi, voir limites).
- **Localisation** : bucket R2 en juridiction UE ; Cloudflare comme sous-traitant (DPA Cloudflare).
- **Conservation** : essai 30 jours, offre payante 365 jours sans activité (variables `P2C_RETENTION_DAYS_*`,
  règle de cycle de vie R2 en filet de sécurité). Suppression immédiate d'un projet par l'utilisateur
  (appli, espace client, ou outil `delete_project` dans Claude).
- **Chiffrement** : TLS en transit, chiffrement au repos de R2 (AES-256). Jetons stockés sous forme de hachage SHA-256.
- **Accès de Claude** : seulement via le connecteur que l'utilisateur a autorisé, révocable. Quand Claude lit une
  photo, elle passe dans la conversation de l'utilisateur chez Anthropic, sous son propre compte. Pour la
  génération dans l'appli, c'est notre serveur qui appelle l'API Claude : Anthropic devient un sous-traitant à
  déclarer dans la politique de confidentialité.
- **À faire avant l'ouverture** : politique de confidentialité et CGU, registre des traitements, page de
  suppression du compte, limitation de débit sur la création de comptes et l'envoi.

## Limites du prototype

- Comptes, jetons et appairages sont des fichiers JSON dans le stockage objet : passer sur une base (Cloudflare D1
  ou Postgres) avant la mise en production.
- Pas encore de limitation de débit ni de purge automatique côté serveur (seule la règle R2 s'applique).
- L'appli envoie les JPEG tels quels : retirer les métadonnées GPS côté appli (ré-encodage via canvas) est à ajouter.
- Le script Fusion 360 généré est vérifié contre une simulation de l'API, pas encore exécuté dans Fusion.
- Déploiement Cloudflare préparé mais pas effectué (il faut le compte de Romain et l'offre Workers Paid).

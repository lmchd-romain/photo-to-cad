# web/ : site public et espace client

**Mire est un nom provisoire.** Il apparaît dans `index.html` (titre, logo, textes) et dans `js/app.js` (quelques messages) : un rechercher-remplacer suffira quand le nom sera choisi.

Front statique en HTML, CSS et JavaScript, sans dépendance ni étape de build. Une seule page contient :

- **le site public** : proposition de valeur (« le pied à coulisse de l'IA » : des cotes mesurées, pas estimées), démo du parcours capture → mesure → modèle, offres (Gratuit, Pro, crédits), kit S/M/L, liste d'attente, FAQ ;
- **l'espace client** : connexion par QR code scanné avec l'app (lien e-mail prévu), projets avec photos et angles, cotes mesurées, génération STEP/STL et retouches avec crédits, historique des générations, connecteur Claude (liaison, page d'autorisation OAuth, révocation), abonnement, compte et données.

## Lancer en local

```bash
cd web
python3 -m http.server 8000
# puis http://localhost:8000/
```

Servie par le serveur (`python -m p2c.server`, qui sert `web/` sur `/`), la page détecte l'API du même domaine grâce à `GET /healthz` et l'utilise sans configuration. Ailleurs (artefact, hébergement statique, ou `MIRE_CONFIG.mock = true`), elle tourne en **mode maquette** : données de démonstration en mémoire, aucune requête réseau. Une barre en haut de l'espace client permet de basculer l'offre (Gratuit, Essai, Pro).

## Brancher le serveur

Avant `js/api.js`, définir :

```html
<script>window.MIRE_CONFIG = { apiBase: "https://api.exemple.fr/api/v1", mcpUrl: "https://mcp.exemple.fr/mcp" };</script>
```

Les appels partent avec `credentials: "include"` (cookie de session `p2c_session`). Le site et l'API doivent donc partager le domaine, ou l'API doit autoriser ce site en CORS avec cookies.

## Routes de la page

Ancres simples : `#accueil`, `#fonctionnement`, `#offres`, `#kit`, `#liste`, `#faq` pour le site ; `#connexion`, `#projets`, `#projet-<id>`, `#modeles`, `#connecteur`, `#autoriser`, `#abonnement`, `#compte` pour l'espace client.

## Contrat d'API attendu

Aligné sur le serveur du dossier `server/` (fil « Relier téléphone, PC et Claude »). Erreurs au format `{"error", "detail"}`.

| Méthode | Chemin | Usage dans le front |
| --- | --- | --- |
| POST | `/auth/web/start` | `{code, qr_url, expires_at}` : QR de connexion |
| GET | `/auth/web/{code}` | `{status: pending\|approved\|expired}`, pose le cookie |
| POST | `/auth/web/magic-link` | *proposé* : lien de connexion par e-mail |
| POST | `/auth/logout` | déconnexion |
| GET | `/me` | `{account_id, email, plan, trial_ends_at, quota, credits?}` |
| GET | `/projects` | liste (`photos` = nombre, `photos_received`, `status`, `rig`, `thumb_url`) |
| GET | `/projects/{id}` | résumé + `manifest` + `photos[]` (`target`, `measured`, `thumb_url`) + *proposé* `measurements[]` (`name`, `value_mm`, `uncertainty_mm`) |
| GET | `/projects/{id}/zip` | téléchargement |
| DELETE | `/projects/{id}` | suppression |
| GET | `/connections` · DELETE `/connections/{id}` | accès Claude (OAuth) |
| GET | `/credits` | *proposé* : `{balance, included_monthly, renews_at, pack_balance}` |
| GET | `/generations?project_id=` | *proposé* : historique (`kind: full\|edit`, `instruction`, `status: running\|done\|failed`, `credits`, `deviation_mm`, `via: app\|claude`, `files[]`, `error`) |
| POST | `/projects/{id}/generations` | *proposé* : `{kind, instruction}` → génération ; 402 si crédits insuffisants |
| GET | `/generations/{id}/files/{model.step\|model.stl}` | *proposé* : fichiers générés |
| POST | `/billing/checkout` · `/billing/portal` · `/billing/credits` | Stripe (501 tant que non branché) |
| GET | `/billing/invoices` | *proposé* : factures |
| POST | `/waitlist` | *proposé* : `{email, interests[], kickstarter, source}` |

La page `#autoriser` maquette l'écran de consentement OAuth ; en production il est servi par le serveur à l'ajout du connecteur dans Claude.

Les vignettes dessinées (planche à mires et objet) remplacent les photos en mode maquette, ou tant qu'une photo n'a pas de `thumb_url`.

# Offres, crédits et paiement

Choix validés par Romain le 29/11/2026 : vendre d'abord un abonnement logiciel, avant le produit physique ;
un compte unique pour l'appli et le connecteur Claude ; génération du modèle dans l'appli payée en crédits.

## Offres

| | Gratuit | Pro (≈ 10 €/mois, à tester) |
| --- | --- | --- |
| Capture guidée, mires PDF | oui | oui |
| Export zip, MCP local | oui | oui |
| Envoi automatique vers le cloud | non | oui |
| Historique des projets | non | 365 jours |
| Connecteur Claude distant (OAuth) | non | oui |
| Génération STEP + STL dans l'appli | packs de crédits | 20 crédits/mois inclus |

Essai : 14 jours de Pro et 4 crédits à la création du compte (`P2C_TRIAL_DAYS`, `INCLUDED_CREDITS`).

## Crédits

- Un modèle complet coûte **2 crédits**, une retouche (« allonge de 5 mm ») **1 crédit** (`GEN_COST` dans
  `p2c/server.py`). Pro inclut 20 crédits par mois, soit 10 modèles, remis à zéro chaque mois ; les packs achetés
  s'ajoutent et n'expirent pas. Les crédits inclus sont consommés en premier.
- `GET /api/v1/credits` donne le solde ; chaque mouvement est journalisé (`auth/ledger/<compte>/`).
- La génération débitera au lancement et remboursera en cas d'échec. Chaque génération enregistrera le modèle
  utilisé, les jetons d'entrée et de sortie et le coût réel, pour ajuster le prix du crédit.
- Le connecteur MCP ne consomme pas de crédits : c'est l'abonnement Claude de l'utilisateur qui paie le raisonnement.

### Coût API à mesurer

Ordre de grandeur annoncé : de quelques dizaines de centimes à 1 ou 2 € par génération selon la complexité et le
nombre d'itérations de la boucle de validation (génération CadQuery, rendu, superposition sur les photos,
correction). À mesurer sur le prototype du moteur sur une dizaine d'objets types avant de fixer le prix des packs.
Règle de départ : prix du crédit au moins 3 fois le coût API moyen d'une demi-génération.

## Paiement

| Canal | Frais | Quand |
| --- | --- | --- |
| **Stripe sur le site** (Checkout + portail client) | environ 1,5 % + 0,25 € par paiement par carte européenne | tout de suite : l'appli actuelle est une appli web, aucune boutique ne prélève de commission |
| Achats intégrés App Store / Google Play | 15 % (programme petites entreprises, moins de 1 M$/an) à 30 % | seulement si une appli native est publiée dans les boutiques et vend des crédits ou l'abonnement |

Recommandation : Stripe uniquement tant que l'appli reste web. Si une appli native arrive (pour la caméra et les
capteurs), garder l'abonnement payable sur le site et vérifier à ce moment les règles des boutiques sur les liens
de paiement externes, qui évoluent selon les pays.

Endpoints réservés (501 pour l'instant) : `POST /api/v1/billing/checkout`, `POST /api/v1/billing/portal`,
`POST /api/v1/billing/credits`, `GET /api/v1/billing/invoices`. Le champ `plan` du compte (`free`, `trial`, `pro`)
est déjà vérifié par l'envoi automatique, l'appairage du connecteur et la génération ; le webhook Stripe n'aura
qu'à le mettre à jour.

# PURGE BOT PRO — MVP

Application web installable sur iPhone (PWA) + API Python (FastAPI).

## Ce que cette version fait
- Tableau de bord responsive pour Safari sur iPhone.
- Réception de webhooks WhatsApp Business Groups API.
- Journal des événements de groupe et changements de participants.
- Détection basique de spam/liens suspects sur les événements de messages reçus.
- File de modération avec validation humaine.
- Endpoint de retrait d'un participant **désactivé par défaut** et réservé à une intégration officielle autorisée.
- Stockage SQLite local.

## Limite WhatsApp importante
Ce projet ne peut pas se connecter aux groupes ordinaires de l'application WhatsApp installée sur ton iPhone, lire leur historique, ni surveiller leurs membres en arrière-plan.
L'intégration de gestion de groupes est destinée uniquement aux groupes créés et gérés via la WhatsApp Business Platform Groups API, sous réserve de l'éligibilité du compte professionnel et des autorisations Meta. Cette API n'est pas une télécommande pour tes groupes WhatsApp personnels existants. Vérifie les conditions et capacités actuelles auprès de Meta avant tout déploiement.

## Démarrage local
Python 3.10+ recommandé.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

Ouvre `http://localhost:8000` pour le tableau de bord.

## Configuration Meta (à faire seulement si éligible)
Renseigne dans `backend/.env` :
- `META_VERIFY_TOKEN` : chaîne secrète de vérification du webhook.
- `META_ACCESS_TOKEN` : jeton d'accès sécurisé côté serveur.
- `META_PHONE_NUMBER_ID` : identifiant du numéro professionnel.
- `META_API_VERSION` : version Graph API validée dans ton compte.
- `ENABLE_META_REMOVALS=true` uniquement après vérification de l'éligibilité et tests.

Ne mets jamais les jetons Meta dans le code du navigateur, dans un dépôt public ou dans une capture d'écran.

Dans le tableau de bord Meta Developers, configure l'URL HTTPS publique du webhook :
`https://TON-DOMAINE/webhook`
et le même `META_VERIFY_TOKEN`. Abonne l'application aux champs webhook de groupes disponibles dans ton compte.

## iPhone
Héberge le frontend et l'API sur un serveur HTTPS. Ouvre l'URL dans Safari > Partager > Sur l'écran d'accueil.
Le serveur doit rester en ligne pour recevoir les webhooks. L'iPhone est l'interface de contrôle, pas le serveur permanent.

## Sécurité
- Le retrait de participant est désactivé par défaut.
- Toute action de retrait doit être déclenchée manuellement par un administrateur autorisé.
- Ajoute une authentification forte, HTTPS, sauvegardes et contrôle d'accès avant un usage réel.
- Le prototype ne doit pas être exposé publiquement sans authentification et durcissement.

## Endpoints
- `GET /api/health`
- `GET /api/events`
- `GET /api/moderation`
- `POST /api/moderation/{id}/approve`
- `POST /api/moderation/{id}/dismiss`
- `GET /webhook` (vérification Meta)
- `POST /webhook` (réception événements)

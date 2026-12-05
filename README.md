# WEConnect

WEConnect est une plateforme IoT à architecture hybride. Le Sprint 0 fournit l’environnement de développement, une console de disponibilité, un Core modulaire FastAPI avec son Worker, une Gateway indépendante et le contrat d’extension des protocoles.

## Démarrer sous Windows

Ouvrir Docker Desktop en mode conteneurs Linux, puis lancer les commandes suivantes dans PowerShell depuis ce dépôt.

```powershell
Set-Location 'C:\Users\Utilisateur\Desktop\Weconnect'
.\scripts\Start-Dev.ps1
```

Le script crée `.env` au premier lancement, relève les ports des conteneurs actifs et vérifie les trois publications locales. Il construit les images WEConnect, attend la disponibilité des services et lance le test d’intégration. Les conteneurs d’autres projets sont seulement lus lors de l’inventaire.

| Accès local par défaut | Adresse |
|---|---|
| Console WEConnect | http://127.0.0.1:18080/etat |
| OpenAPI du Core | http://127.0.0.1:18080/api/v1/openapi.json |
| Sondes du Core API | http://127.0.0.1:18080/health/live et http://127.0.0.1:18080/health/ready |
| Sondes du Core Worker | http://127.0.0.1:18080/health/worker/live et http://127.0.0.1:18080/health/worker/ready |
| Sondes de la Gateway | http://127.0.0.1:18080/health/gateway/live et http://127.0.0.1:18080/health/gateway/ready |
| Mosquitto (MQTT authentifié, sonde de développement) | mqtt://127.0.0.1:11883 |
| Mailpit (interface dev) | http://127.0.0.1:18025 |
| Mailpit (SMTP sur le réseau Compose) | `mailpit:1025` |

En cas de conflit, modifier `WE_CONNECT_WEB_PORT`, `WE_CONNECT_MQTT_PORT` ou `WE_CONNECT_MAILPIT_PORT` dans `.env`, puis relancer le script. Les ports PostgreSQL, Redis et SMTP sont internes. La commande `docker compose up -d --build --wait` lance le socle hors profil Mailpit. Utiliser le profil `dev` pour la pile complète.

```powershell
docker compose --profile dev config --quiet
docker compose --profile dev ps
.\tests\integration\Test-Dev.ps1
```

Les trois secrets générés sont différents, propres à l’environnement local et conservés dans `.env`, ignoré par Git et exclu du contexte de build. Préserver ce fichier entre deux démarrages. Modifier le mot de passe PostgreSQL dans `.env` après l’initialisation du volume exige de mettre aussi le rôle PostgreSQL à jour. Mosquitto crée son fichier de mots de passe hachés en mémoire au démarrage. Le compte technique est limité à la publication sur le topic de la sonde. Réserver les accès sans TLS à cette configuration locale.

## Vérifier le code

Les commandes Python s’exécutent depuis la racine avec Python 3.12 et [uv](https://docs.astral.sh/uv/). Chaque application est testée dans son propre répertoire pour conserver l’isolation des deux paquets `app`.

```powershell
uv sync --locked
uv run --locked ruff check .
uv run --locked --directory apps/core-api python -m pytest -q
uv run --locked --directory apps/protocol-gateway python -m pytest -q
uv run --locked --directory apps/core-api alembic upgrade head --sql
```

Le Core applique la migration au démarrage Docker. Le SQL généré localement initialise la révision `0001_foundation` dans la table Alembic. Les migrations métier seront ajoutées avec leurs lots.

Pour le frontend, utiliser Node.js 22.16.0 et npm 11.10.0, puis exécuter les commandes suivantes.

```powershell
Push-Location apps/frontend
npm ci
npm run build
Pop-Location
```

Pour éditer l’interface avec rechargement automatique, exécuter `npm start` depuis `apps/frontend` pendant que Compose tourne. Le proxy du serveur Angular cible `127.0.0.1:18080`. Si le port console a changé, reporter la valeur dans `apps/frontend/proxy.conf.json`.

## Frontières du Sprint 0

- **Core API et Core Worker** partagent le même code et la même image. Le Worker a son propre processus et ses sondes. PostgreSQL est accessible uniquement depuis le réseau Core. Les deux processus vérifient SQL et Redis avant de répondre `200` à la sonde de disponibilité.
- **Gateway** possède sa propre image et accède à Redis. Le SDK définit les enveloppes, le cycle de vie d’un adaptateur et la publication vers Redis Streams. Seuls les adaptateurs installés dans son environnement Python peuvent être découverts via `weconnect.protocols`. Le déploiement Sprint 0 démarre avec un registre vide.
- **Console Angular** interroge les trois sondes via Nginx et affiche les dépendances confirmées par chaque service. Elle distingue une réponse `503` d’une sonde injoignable.
- **Mosquitto et Mailpit** sont des services d’infrastructure de développement. Les adaptateurs MQTT et HTTP, l’identité, les profils et les consommateurs métier arrivent dans leurs lots dédiés.

Le référentiel et les diagrammes initiaux sont conservés dans le dépôt. Consulter le [journal du Sprint 0](docs/PROGRESS.md) pour les résultats de la session et les vérifications restantes.

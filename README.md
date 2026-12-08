# WEConnect

WEConnect est une plateforme IoT à architecture hybride. Le socle fournit un Core FastAPI avec son Worker, une Gateway indépendante et une console de disponibilité. Le Sprint 1 ajoute les comptes ADMIN/CLIENT, les sessions révocables et le catalogue de profils versionnés. Le Sprint 2 ajoute la gestion des équipements et le catalogue des protocoles.

## Démarrer sous Windows

Ouvrir Docker Desktop en mode conteneurs Linux, puis lancer les commandes suivantes dans PowerShell depuis ce dépôt.

```powershell
Set-Location 'C:\Users\Utilisateur\Desktop\Weconnect'
.\scripts\Start-Dev.ps1
```

Le script crée `.env` au premier lancement, relève les ports des conteneurs actifs et vérifie les trois publications locales. Il construit les images WEConnect, attend la disponibilité des services et lance le test d’intégration. Les conteneurs d’autres projets sont seulement lus lors de l’inventaire.

| Accès local par défaut | Adresse |
|---|---|
| Connexion WEConnect | http://127.0.0.1:18080/connexion |
| Supervision technique et téléchargement OpenAPI (ADMIN) | http://127.0.0.1:18080/administration/supervision |
| Sondes Docker internes | `/health/live` et `/health/ready` sur le port interne de chaque service |
| Mosquitto (équipements MQTT authentifiés) | mqtt://127.0.0.1:11883 |
| Mailpit (interface dev) | http://127.0.0.1:18025 |
| Mailpit (SMTP sur le réseau Compose) | `mailpit:1025` |

En cas de conflit, modifier `WE_CONNECT_WEB_PORT`, `WE_CONNECT_MQTT_PORT` ou `WE_CONNECT_MAILPIT_PORT` dans `.env`, puis relancer le script. Les ports PostgreSQL, Redis et SMTP sont internes. La commande `docker compose up -d --build --wait` lance le socle hors profil Mailpit. Utiliser le profil `dev` pour la pile complète.

```powershell
docker compose --profile dev config --quiet
docker compose --profile dev ps
.\tests\integration\Test-Dev.ps1
```

Les secrets générés sont différents, propres à l’environnement local et conservés dans `.env`, ignoré par Git et exclu du contexte de build. Préserver ce fichier entre deux démarrages. Modifier le mot de passe PostgreSQL dans `.env` après l’initialisation du volume exige de mettre aussi le rôle PostgreSQL à jour. Le broker vérifie les identifiants des équipements via le Core. Les comptes techniques du broker ont des droits dédiés à la sonde et à la collecte. Réserver les accès sans TLS à cette configuration locale.

## Accéder au Sprint 1

Relancer `Start-Dev.ps1` depuis la branche du Sprint 1. Le script ajoute la clé de signature JWT si un `.env` du Sprint 0 existe déjà et conserve les mots de passe PostgreSQL, Redis et Mosquitto. Le Core applique `0002_identity_profiles` à son démarrage.

Créer le premier administrateur depuis un terminal interactif en remplaçant l’adresse et les noms d’exemple.

```powershell
docker compose exec core-api python -m app.modules.auth.bootstrap --email admin@example.org --first-name Admin --last-name WEConnect
```

La commande demande deux fois un mot de passe masqué et laisse le compte existant en place si elle est relancée. Ouvrir ensuite la [page de connexion](http://127.0.0.1:18080/connexion). L’administrateur crée et recherche les comptes CLIENT, modifie leurs coordonnées ou leur statut et maintient le catalogue public. Un client voit le catalogue public et ses propres profils privés.

Les utilisateurs modifient leurs coordonnées et leur mot de passe dans **Mon compte**. Changer d’adresse e-mail exige le mot de passe actuel. Un changement d’identifiant ou de mot de passe ainsi qu’une suspension révoquent toutes les sessions du compte. Le lien de déconnexion révoque la session utilisée.

Le JWT d’accès est conservé en mémoire dans Angular et expire au bout de 15 minutes. Le cookie HttpOnly et SameSite strict porte un jeton de renouvellement opaque dont seul le condensat est conservé en base. La rotation conserve une échéance absolue de sept jours et un rejeu révoque la famille de sessions. Le serveur vérifie le compte et l’état de la session sur chaque route protégée. Les appels à `/auth/login`, `/auth/refresh` et `/auth/logout` utilisent l’en-tête `Origin` correspondant à l’origine de la console. L’origine de développement Angular par défaut est `http://127.0.0.1:4200`.

La console envoie `X-WEConnect-Session` pour sélectionner le cookie de renouvellement de la connexion ouverte dans l’onglet. `sessionStorage` conserve uniquement l’identifiant de sélection, tandis que le cookie reste HttpOnly. Client et administrateur peuvent ainsi garder leurs connexions dans deux onglets du même navigateur. Les appels API sans cet en-tête utilisent le cookie historique. Après déploiement de ce changement, se reconnecter dans les onglets ouverts avant la mise à jour.

La configuration HTTP locale permet un cookie sans attribut Secure sur `127.0.0.1`. Pour servir l’API via une terminaison TLS, définir `WE_CONNECT_APP_ORIGIN` sur l’origine HTTPS et `WE_CONNECT_SESSION_COOKIE_SECURE=true`. Les clés locales demeurent dans `.env`. Les mots de passe utilisateurs sont stockés sous forme Argon2id.

La page de connexion dispose de sa propre mise en page. Les administrateurs accèdent à **Supervision technique** depuis leur espace. Le Core vérifie le rôle ADMIN et la session pour l’agrégat `GET /api/v1/admin/health` et pour le téléchargement depuis `GET /api/v1/openapi.json`. Le navigateur transmet le JWT dans l’en-tête `Authorization`. Docker continue d’appeler les sondes directement dans les conteneurs.

### Contrats du Sprint 1

| Fonction | Routes sous `/api/v1` |
|---|---|
| Session | `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout` |
| Compte personnel | `GET/PATCH /auth/me`, `POST /auth/change-password` |
| Comptes clients (ADMIN) | `GET/POST /users`, `PATCH /users/{id}` |
| Catalogue | `GET/POST /device-profiles`, `GET/PATCH/DELETE /device-profiles/{id}`, `POST /device-profiles/{id}/versions` |

Le changement du nom ou de la description se fait sur la version consultée. Toute modification des mesures, contraintes ou commandes crée une nouvelle version depuis la révision la plus récente. L’archivage conserve la version et ses définitions. Les données privées d’un autre client répondent `404`.

## Enregistrer un équipement

Sur la branche `feature/sprint-2-device-management`, le Core applique la migration `0003_device_management`. L’initialiseur crée le jeton de service local lorsqu’il manque. Ce jeton protège le catalogue interne du Gateway et les demandes de configuration des équipements au Core.

- **CLIENT** ouvre [Mes équipements](http://127.0.0.1:18080/equipements), choisit une version active d’un profil et un protocole compatible, puis enregistre les paramètres proposés par le formulaire. Le secret est affiché lors de la création et du renouvellement.
- **ADMIN** ouvre [Inventaire des équipements](http://127.0.0.1:18080/administration/equipements) ou [Protocoles](http://127.0.0.1:18080/administration/protocoles). Il consulte l’état des équipements et peut synchroniser et activer les protocoles.
- **En attente** indique qu’aucune mesure valide et authentifiée n’a encore été traitée. Les adaptateurs MQTT et HTTP du Sprint 3 alimentent l’historique et font passer l’équipement **En ligne**.

| Fonction | Routes sous `/api/v1` |
|---|---|
| Gestion CLIENT | `GET/POST /devices`, `GET/PATCH/DELETE /devices/{id}`, `POST /devices/{id}/credentials/rotate` |
| Catalogue | `GET /protocols`, `GET /protocols/{id}` |
| Inventaire ADMIN | `GET /admin/devices` |
| Protocoles ADMIN | `GET /admin/protocols`, `PATCH /admin/protocols/{id}/status`, `POST /admin/protocols/synchronize` |

`DELETE /devices/{id}` archive l’équipement et révoque son identifiant. Les listes utilisent `q`, `status`, `protocol_id`, `include_archived`, `offset` et `limit`. L’inventaire accepte également `owner_id`. Les DTO et réponses sont accessibles depuis le téléchargement OpenAPI dans **Supervision technique**. Les routes de service restent internes.

Les [instructions de recette](docs/recipes/sprint-2.md), le [modèle relationnel](docs/architecture/device-registry.md) et l’[ADR de synchronisation](docs/decisions/0002-registration-and-gateway-sync.md) décrivent les tests et les données.

## Envoyer et consulter des mesures

1. Depuis **Protocoles** en ADMIN, utiliser **Synchroniser le Gateway** si les métadonnées des adaptateurs ont changé. Les deux adaptateurs sont installés dans l’image du Gateway.
2. En CLIENT, créer un équipement avec un profil de télémétrie, puis ouvrir sa fiche. Le formulaire présente les paramètres et les instructions de connexion du protocole.
3. Envoyer une mesure avec le [simulateur MQTT ou HTTP](simulators/README.md). La fiche affiche son état, les dernières valeurs et l’historique filtrable. Les mises à jour passent par WebSocket.

| Fonction | Route |
|---|---|
| Collecte authentifiée HTTP | `POST /iot/v1/telemetry` |
| Collecte authentifiée MQTT | `weconnect/devices/<uuid>/telemetry` |
| Historique et dernières valeurs | `GET /api/v1/devices/{id}/telemetry` et `GET /api/v1/devices/{id}/telemetry/latest` |
| Abonnement du propriétaire | `POST /api/v1/ws-ticket` puis `/ws` |

Le Core applique `0004_telemetry`. Les ports et les données sont conservés par la montée de version. Voir la [recette du Sprint 3](docs/recipes/sprint-3.md) et l’[ADR de collecte](docs/decisions/0003-telemetry-ingress.md).

## Envoyer une commande

Dans le profil d’un équipement, définir une commande et ses paramètres. Depuis la fiche **Commandes de l’équipement**, renseigner les valeurs puis confirmer l’envoi. Les états **Transmise**, **Confirmée**, **Échouée** et **Expirée** sont affichés dans l’historique. Le protocole de transport et l’ACK applicatif déterminent des étapes distinctes.

| Fonction | Route |
|---|---|
| Création et historique du propriétaire | `POST /api/v1/devices/{id}/commands` et `GET /api/v1/devices/{id}/commands` |
| Détail | `GET /api/v1/commands/{id}` |
| Appareil HTTP | `GET /iot/v1/commands` et `POST /iot/v1/commands/{id}/ack` |
| Appareil MQTT | Souscription à `weconnect/devices/<uuid>/commands` et publication sur `weconnect/devices/<uuid>/ack` |

Le Core applique la migration additive `0005_commands`. Le [simulateur de commandes](simulators/README.md) et la [recette du Sprint 4](docs/recipes/sprint-4.md) permettent de vérifier l’aller-retour. Voir aussi l’[ADR de distribution](docs/decisions/0004-command-dispatch-and-ack.md).

## Dashboard Studio

Le menu client **Tableaux de bord** permet de créer des vues privées et de les configurer sur une grille. Chaque widget se connecte à une mesure, à un état ou à une commande définie par le profil d’un équipement du client. Les mises à jour arrivent par notification WebSocket, avec une actualisation périodique en cas de déconnexion.

L’API fournit `/api/v1/dashboards`, `/api/v1/dashboards/sources`, `/api/v1/dashboards/{id}/data` et l’envoi de commande par `/api/v1/dashboards/{id}/widgets/{widget_id}/command`. L’administration consulte les compteurs par `/api/v1/admin/dashboards`. La migration additive `0006_dashboard_studio` ajoute le stockage des tableaux. [Recette](docs/recipes/sprint-5.md) · [ADR](docs/decisions/0005-dashboard-studio.md)

## Automation Studio

Le menu **Automatisations** permet de définir un déclencheur, des conditions ET/OU et des actions de commande, d’alerte interne ou d’e-mail. Une règle est en pause à sa création. Le Dry Run explique la décision et l’historique expose les résultats des exécutions réelles. Les alertes internes restent dans le centre **Notifications** du propriétaire. L’administration consulte uniquement les compteurs de règles.

Les routes client sont `/api/v1/rules`, `/api/v1/rules/{id}/dry-run`, `/api/v1/rules/{id}/executions` et `/api/v1/notifications`. Le contrat OpenAPI Core est en version **0.7.0**. Configurez un SMTP externe avec STARTTLS et une adresse du client attestée par l’administrateur pour tester une livraison hors Mailpit. [Recette](docs/recipes/sprint-6.md) · [ADR](docs/decisions/0006-automation-studio.md)

## Intégration et supervision

Les simulateurs **agriculture**, **maison** et **tracking** produisent des mesures synthétiques par les transports réels. La prise HTTP reçoit aussi les commandes et publie son état mesuré. Le client peut suivre les exécutions dans le Studio. L’administration consulte `/api/v1/admin/audit` et `/api/v1/admin/notifications` pour le journal technique et les compteurs de livraison. Contrat OpenAPI Core **0.8.0**. [Recette du Sprint 7](docs/recipes/sprint-7.md) · [Simulateurs](simulators/README.md)

## Vérifier le code

Les commandes Python s’exécutent depuis la racine avec Python 3.12 et [uv](https://docs.astral.sh/uv/). Chaque application est testée dans son propre répertoire pour conserver l’isolation des deux paquets `app`.

```powershell
uv sync --locked
uv run --locked ruff check .
uv run --locked --directory apps/core-api python -m pytest -q
uv run --locked --directory apps/protocol-gateway python -m pytest -q
uv run --locked --directory apps/core-api alembic upgrade head --sql
```

Le Core applique les migrations au démarrage Docker. La chaîne Alembic relie `0001_foundation`, `0002_identity_profiles`, `0003_device_management`, `0004_telemetry`, `0005_commands`, `0006_dashboard_studio` et `0007_automation`. Les tests d’identité peuvent utiliser PostgreSQL en renseignant `WE_CONNECT_TEST_DATABASE_URL` vers une base de test. Chaque test PostgreSQL crée un schéma isolé. Les scénarios concurrents sont exécutés avec PostgreSQL.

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
- **Supervision** agrège les résultats du Core, du Worker et de la Gateway sur le réseau Docker. L’écran ADMIN distingue un service dégradé d’une sonde injoignable. Nginx ne publie pas les sondes détaillées.
- **Mosquitto et Mailpit** sont des services d’infrastructure de développement. Les adaptateurs MQTT et HTTP et les consommateurs métier arrivent dans leurs lots dédiés.

Le référentiel et les diagrammes initiaux sont conservés dans le dépôt. Consulter le [journal des sprints](docs/PROGRESS.md) pour les étapes et les résultats de vérification.

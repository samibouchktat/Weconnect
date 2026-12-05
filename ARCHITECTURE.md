# WEConnect — Architecture technique

## Frontières et déploiement
```mermaid
flowchart TD
  UI[Angular / Nginx] -->|REST / WSS| Core[Core API FastAPI]
  Core --> DB[(PostgreSQL)]
  Worker[Core Worker - même image] --> DB
  Core <--> Redis[(Redis Streams)]
  Worker <--> Redis
  Redis <--> GW[Protocol Gateway indépendant]
  GW -->|API interne authentifiée| Core
  GW --> MQTT[Plugin MQTT / Paho]
  GW --> HTTP[Plugin HTTP]
  MQTT <--> Broker[Mosquitto]
  Broker <--> A[Objets MQTT]
  HTTP <--> B[Objets HTTP]
  Worker --> SMTP[SMTP / Mailpit dev]
```
Core seul propriétaire PostgreSQL ; Gateway ne lit pas les tables métier. API interne à jeton dédié, non exposée publiquement. Gateway cache config et invalide lors de changements ; refus si identité/configuration non vérifiable. Core Worker lance consommateurs et relay outbox ; API gère REST et WS. Nginx expose frontend, API, WS et routes IoT HTTP ; PostgreSQL/Redis réseau privé. Mailpit profil dev, interface locale. Mosquitto authentifié, ACL par appareil ; exposer localement uniquement par défaut. Volume persistant PostgreSQL, Redis AOF, Mosquitto si nécessaire. Pas de prétention haute disponibilité.

## Arborescence cible
```
apps/core-api/app/{core,modules,realtime,workers}/
apps/protocol-gateway/app/
apps/frontend/src/app/{core,shared,layouts,features}/
packages/{contracts,protocol-sdk}/
plugins/{mqtt,http}/
simulators/{smart-agriculture,smart-home,smart-tracking}/
infrastructure/{nginx,mosquitto}/
tests/{integration,e2e,performance}/
docs/{architecture,uml,adr,decisions}/
documentation/   # existant, conserver
compose.yaml
.env.example
AGENTS.md
README.md
```
Core modules auth/users/devices/device_profiles/telemetry/commands/dashboards/rules/notifications/audit. Pour modules complexes : domain, application (ports/use cases), infrastructure (ORM/adapters), presentation (routes/schemas). Composition au bootstrap ; dépendances vers métier, jamais Domain -> FastAPI/SQLAlchemy/Redis. CRUD simples légers. Angular feature-based, standalone, lazy routes, shared UI, auth/interceptors, Signals pour état et RxJS pour flux. Contrats HTTP/WS typés.

## Stack
Python 3.12, FastAPI, Pydantic, Uvicorn, SQLAlchemy 2 async + asyncpg, Alembic, HTTPX, Paho MQTT, redis-py, aiosmtplib, Argon2id, JWT, Pytest. Angular/TypeScript/PrimeNG/Tailwind, Gridster2/CDK/ECharts/Leaflet, RxJS/Signals. PostgreSQL, Redis Streams, Mosquitto, Docker Compose, Nginx, Mailpit, GitHub Actions, Playwright, Locust. Vérifier et verrouiller versions compatibles au Sprint 0 ; ne pas choisir aveuglément les dernières versions.

## Plugin SDK
Python packages installables, entry points groupe `weconnect.protocols`. `ProtocolAdapter` expose `protocol_id: str`, `configuration_schema()`, `async start(context)`, `async stop()`, `async dispatch_command(command)`, `async health_check()`. Context typé : publish telemetry/ACK/status, DeviceConfigProvider, normalizer, enregistrement routes HTTP via abstraction. Registry rejette IDs dupliqués et versions SDK incompatibles ; démarrage/arrêt explicites. Plugins enregistrent schémas JSON, Core expose catalogue dynamique ; aucun enum MQTT/HTTP dans Core. Ajouter plugin approuvé = installer/rebuild Gateway + redémarrer + découvrir, sans changement Core. Pas de chargement à chaud ni sandbox forte. Le plugin HTTP possède les routes IoT ; le plugin MQTT possède subscriptions et publication. Tester plugin factice installé séparément, pas simple branche if.

## Contrats et événements
Envelope version 1 : event_id UUID, event_type, schema_version, timestamp UTC, correlation_id UUID, device_id UUID, payload typé. CommandEnvelope : command_id, device_id, protocol_id, command_key, parameters, expires_at. Les IDs de propriétaire sont dérivés des ressources vérifiées par Core.
| Stream | Événements | Consommateurs |
|---|---|---|
| iot.ingress | telemetry.received, device.status.changed | Core Worker |
| core.events | telemetry.validated, device.config.updated, command.updated, notification.created, notification.sent/failed | groupes distincts règles, WS, Gateway config, audit selon type |
| iot.commands | command.requested | Gateway |
| iot.acks | command.dispatched, command.acknowledged | Core Worker |
| core.notifications | notification.requested | worker notifications |
Les consommateurs filtrent les types et acquittent les non concernés. XACK après traitement durable ; reprise pending (XAUTOCLAIM ou équivalent), retries bornés, dead-letter stream. Éviter de tronquer des messages non traités ; politique de rétention documentée. Outbox atomique avec mutations métier ; relay publie puis marque envoyé ; déduplication en base. Une publication peut être dupliquée après crash. HTTP polling : file Redis persistante, retrait seulement ACK ou expiration. Pour MQTT QoS1, commandes sans retain ; pont callbacks Paho vers boucle asyncio thread-safe. ACK applicatif authentifié. Ne pas réexécuter un command_id déjà traité ; simulateur conserve résultat et renvoie ACK.

## Modèle de persistance de référence
Tables : users, refresh_sessions, device_profiles (créateur, visibilité, version, family_id), telemetry_definitions, command_definitions, protocol_settings (id texte), devices, device_credentials, telemetry_records, commands, dashboards, widgets, widget_bindings, rules, rule_triggers, condition_groups, conditions, rule_actions (discriminant + JSONB), rule_executions, action_executions, notifications, notification_deliveries, audit_logs, outbox_events, processed_events. Templates intégrés au code pour MVP, table dédiée facultative. WidgetLayout dans widget (JSONB ou colonnes). UUID sauf identifiants protocole ; timestamps UTC timezone-aware, FK et contraintes explicites. Index owner_id, (device_id, telemetry_definition_id, measured_at DESC), (device_id,status), rule source+enabled, notifications recipient+read_at, outbox non publié. Unique email normalisé, (family_id,version), (profile_id,key) par définition, (event_id,telemetry_definition_id), (rule_id,event_id), (execution_id,action_id), livraison logique par action/canal, un credential actif par appareil. Archivage pour historique ; cascade limitée aux compositions sans historique. ActionExecution garde snapshot même si définition supprimée. Valider cohérence profil/appareil et propriétaire en transaction ; ne pas compter uniquement sur FK. Chaque migration correspond au lot courant, pas de création aveugle de toutes tables dès Sprint 0.

## API cible (préfixe /api/v1)
- POST /auth/login, /auth/refresh, /auth/logout ; GET/PATCH /auth/me ; POST /auth/change-password.
- GET/POST /users ; PATCH /users/{id} ; ADMIN.
- GET/POST /device-profiles ; GET/PATCH/DELETE /device-profiles/{id} ; POST /device-profiles/{id}/versions si incompatible.
- GET/POST /devices ; GET/PATCH/DELETE /devices/{id} ; POST /devices/{id}/credentials/rotate.
- GET /protocols ; PATCH /protocols/{id} (ADMIN).
- GET /devices/{id}/telemetry?key=&from=&to=&limit=&cursor= ; GET /devices/{id}/telemetry/latest.
- POST /devices/{id}/commands (202 + ID) ; GET /commands/{id} ; GET /devices/{id}/commands.
- GET/POST /dashboards ; GET/PUT/DELETE /dashboards/{id} (configuration complète validée).
- GET/POST /rules ; GET/PATCH/DELETE /rules/{id} ; POST /rules/{id}/dry-run ; GET /rules/{id}/executions.
- GET /notifications ; PATCH /notifications/{id} ; GET /audit ; GET /health/live et /health/ready (également Gateway health).
- POST /ws-ticket authentifié, ticket court à usage unique ; WS /ws ; abonnements autorisés par propriétaire ; telemetry.updated, command.updated, notification.created. Reconnexion resynchronise via REST ; contrôler expiration et suspension. Une instance WS au MVP.
- Gateway : POST /iot/v1/telemetry, GET /iot/v1/commands, POST /iot/v1/commands/{id}/ack ; clé appareil authentifiée, jamais owner_id libre. MQTT topics `weconnect/devices/{id}/{telemetry,commands,ack,status}` ; ACL publie telemetry/ack/status et lit commands uniquement pour son ID ; Gateway droits techniques dédiés. Provisionnement MQTT par mécanisme Mosquitto validé (gestion sûre fichier de mots de passe/ACL ou Dynamic Security), pas de fake credentials. Tester révocation.

## Sécurité opérationnelle
Access JWT 15 min proposé, refresh 7 jours rotatif stocké haché, révocation ; cookie HttpOnly/Secure en TLS avec CSRF approprié, access en mémoire. Dev local exception Secure documentée. Ne pas exposer token en URL sauf ticket WS court et non journalisé. Auth interservice distincte ; limiter taille, fréquence et pagination ; rejeter endpoints externes arbitraires (SSRF). SMTP config via environnement, HTML échappé, pas de secret dans logs. Variables .env jamais commit ; `.env.example` uniquement valeurs non sensibles. Mode dev explicite, TLS obligatoire avant exposition.

## ADR à consigner
001 hybride ; 002 stack ; 003 PostgreSQL ; 004 plugins ; 005 Redis Streams ; 006 profils metadata-driven ; 007 ECA ; 008 widgets ; 009 isolation ; 010 notifications ; 011 Compose ; 012 monorepo. Chaque ADR : contexte, choix, alternatives, conséquences. Les conventions ci-dessus résolvent certaines divergences du PDF historique ; consigner les écarts et adapter UML lors de consolidation finale.

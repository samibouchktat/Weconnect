# Registre des équipements

Le Core possède les données métier dans PostgreSQL. La Gateway indépendante découvre les distributions déclarées sous `weconnect.protocols` et fournit leurs métadonnées au Core par HTTP interne authentifié. Les diagrammes complètent le modèle [de classes](../uml/device-registry.puml) et [de séquence](../uml/device-registration.puml).

## Modèle relationnel

```mermaid
erDiagram
    users ||--o{ devices : possede
    device_profiles ||--o{ devices : version
    protocol_settings ||--o{ devices : configure
    devices ||--o{ device_credentials : historique
    users o|--o{ audit_logs : acteur
    outbox_events }o..o{ audit_logs : correlation
```

La dernière liaison est logique et sert au rapprochement par `correlation_id`. L’audit et l’outbox conservent leurs références même après archivage. La migration PostgreSQL `0003_device_management` ajoute ces cinq tables sur `0002_identity_profiles`.

## Dictionnaire de données

### `devices`

| Colonnes | Type | Rôle |
|---|---|---|
| `id`, `owner_id`, `profile_id` | UUID requis | Clé primaire, FK client vers `users` et FK vers la version précise de `device_profiles`. |
| `protocol_id` | VARCHAR(64) requis | FK vers `protocol_settings`. |
| `name`, `description` | VARCHAR(120), VARCHAR(2000) requis | Libellé et texte libre de l’équipement. |
| `protocol_config` | JSONB requis | Paramètres de communication non confidentiels validés par schéma. |
| `status` | VARCHAR(10) requis | Valeur métier soumise à une contrainte CHECK. Le statut lu intègre l’inactivité. |
| `last_seen_at`, `offline_at` | TIMESTAMPTZ facultatifs | Dernière activité authentifiée et échéance d’inactivité correspondante. |
| `connection_timeout` | INTEGER requis | Délai de 10 à 86 400 secondes, 60 par défaut à l’inscription. |
| `location` | JSONB facultatif | Coordonnées `lat` et `lon` validées. |
| `created_at`, `updated_at`, `archived_at` | TIMESTAMPTZ | Dates de cycle de vie. `archived_at` est facultatif. |

Les FK propriétaire, version et protocole sont indexées. Un équipement en attente n’a aucune activité. Après observation authentifiée, il apparaît en ligne jusqu’à `offline_at`, puis hors ligne. La désactivation prend priorité. Réactiver un équipement repart d’un état en attente.

### `protocol_settings`

| Colonnes | Type | Rôle |
|---|---|---|
| `id`, `name`, `version` | VARCHAR(64), VARCHAR(120), VARCHAR(64) | Clé d’extension, nom et version de distribution lorsqu’elle est connue. |
| `configuration_schema`, `capabilities` | JSONB requis | Schéma de configuration et capacités telles que `telemetry` et `commands`. |
| `enabled`, `updated_at` | BOOLEAN, TIMESTAMPTZ requis | Autorisation et date de mise à jour du catalogue Core. |

L’installation et la disponibilité sont observées dans le Gateway. Une requête sans réponse fiable indique un état d’installation inconnu. Les configurations nouvelles exigent un protocole activé et un profil dont toutes les capacités sont couvertes.

### `device_credentials`

| Colonnes | Type | Rôle |
|---|---|---|
| `id`, `device_id` | UUID requis | Clé primaire et FK indexée vers l’équipement. |
| `identifier`, `secret_hash`, `kind` | VARCHAR(80), VARCHAR(64), VARCHAR(24) requis | Identifiant unique, empreinte SHA-256 hexadécimale et type `DEVICE_TOKEN`. |
| `created_at`, `expires_at`, `revoked_at` | TIMESTAMPTZ | Date d’émission et dates facultatives d’expiration et de révocation. |

Un index unique partiel garantit au plus un enregistrement sans date de révocation par équipement. Rotation et archivage verrouillent l’équipement pendant la transaction.

### `outbox_events`

| Colonnes | Type | Rôle |
|---|---|---|
| `id`, `correlation_id` | UUID requis | Clé stable de l’événement et rapprochement avec l’audit. |
| `event_type`, `schema_version` | VARCHAR(64), INTEGER requis | Type et version du contrat. |
| `payload` | JSONB requis | Références d’équipement et de protocole ou état d’activation du protocole. |
| `created_at`, `next_attempt_at`, `published_at` | TIMESTAMPTZ | Création, reprise programmée et confirmation facultative de publication. |
| `attempts` | INTEGER requis | Tentatives enregistrées. Zéro signifie en attente, une valeur positive sans confirmation signifie à reprendre. |

Le Worker lit les lignes éligibles par l’index `published_at`, `next_attempt_at` et les verrouille avec `SKIP LOCKED`. Il réessaie avec un délai exponentiel plafonné à 300 secondes. Redis utilise un identifiant de production stable pour dédupliquer les relectures dans sa fenêtre de rétention. Un futur consommateur conserve `event_id` pour gérer aussi les reprises au-delà de cette fenêtre. [Redis XADD](https://redis.io/docs/latest/commands/xadd/)

### `audit_logs`

| Colonnes | Type | Rôle |
|---|---|---|
| `id`, `actor_id`, `correlation_id` | UUID | Clé de l’audit, FK facultative de l’acteur et identifiant de rapprochement indexé. |
| `action`, `resource_type`, `resource_id`, `result` | VARCHAR(80), VARCHAR(32), VARCHAR(80), VARCHAR(12) | Action, catégorie, référence facultative et résultat. |
| `created_at` | TIMESTAMPTZ requis | Horodatage de la décision. |

Les données d’authentification et les corps de requête restent hors de l’audit.

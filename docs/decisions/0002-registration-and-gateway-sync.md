# ADR 0002 — Enregistrement des équipements et synchronisation avec le Gateway

**Statut** Accepté pour le Sprint 2.

## Enregistrement et connexion

Les entrées MQTT et HTTP sont proposées avec un schéma de communication et leur état d’installation réel. Elles permettent l’enregistrement d’un équipement en attente. La connexion exige l’adaptateur correspondant et le provisioning de ses identifiants. La sonde de Mosquitto valide l’infrastructure avec un compte technique de développement. Le Core attend une activité authentifiée pour faire passer un équipement en ligne.

Le propriétaire provient de la session CLIENT et les accès par UUID sont filtrés par propriétaire. L’inventaire ADMIN contient les références et l’état. Le propriétaire peut changer de profil pour une version accessible et compatible. L’archivage d’une version conserve les liaisons existantes. Changer de protocole révoque l’identifiant et efface l’activité observée. Le propriétaire génère ensuite un nouveau secret par rotation. Archiver un équipement révoque immédiatement son identifiant et conserve ses références.

## Identités et événements

Les utilisateurs s’authentifient avec la session du Sprint 1. Les équipements disposent d’un secret aléatoire de 256 bits dont le Core conserve l’empreinte SHA-256. La réponse d’émission utilise `Cache-Control: no-store`. Les appels Core et Gateway utilisent un jeton de service distinct, injecté séparément des identifiants humains et équipements. Nginx refuse les routes `/internal/`. La suspension du propriétaire, l’archivage, la désactivation et la révocation ferment l’accès interne de l’équipement.

Le catalogue est lu dans le registre de plugins du Gateway. L’administration recopie les métadonnées observées dans le Core et active explicitement les nouveaux protocoles. PostgreSQL reste accessible au seul Core. L’outbox enregistre les références métier dans la transaction de modification. Le Worker les publie dans `core.events` au format v1. Le Gateway dispose d’une API de configuration et de vérification pour le futur consommateur.

## Schémas de communication

Le formulaire et la validation serveur prennent en charge un objet plat avec champs `string`, `integer`, `number` et `boolean`, ainsi que `required`, `default`, `enum`, `minLength`, `maxLength`, `minimum` et `maximum`. Les clés inconnues sont refusées. Les objets imbriqués, tableaux, compositions JSON Schema et paramètres d’authentification sortent de ce sous-ensemble. Le catalogue indique les schémas non pris en charge.

Le Sprint 3 prend en charge les adaptateurs MQTT/HTTP, le provisioning et l’observation des communications réelles.

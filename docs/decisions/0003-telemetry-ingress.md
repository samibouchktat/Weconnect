# ADR 0003 — Authentification IoT et collecte des mesures

## Registre des identités

Les plugins HTTP et MQTT sont des distributions Python installées dans le Gateway et découvertes par les entry points `weconnect.protocols`. Leur configuration réutilise les schémas du Sprint 2. Le Core valide la configuration et reste le seul propriétaire de PostgreSQL.

HTTP authentifie chaque requête avec `X-Device-Id` et un secret Bearer. Mosquitto valide `CONNECT` via un plugin natif v5. L’identifiant d’équipement sert de nom d’utilisateur et d’ID client. Le broker vérifie chaque publication auprès du Core et autorise uniquement le sujet de télémétrie de cet équipement, sans publication retenue. La rotation révoque l’ancienne clé, y compris pour les connexions MQTT déjà ouvertes. Les deux comptes techniques du broker ont des ACL distinctes pour la sonde et l’abonnement du Gateway. [API des plugins Mosquitto](https://mosquitto.org/api/files/mosquitto_broker-h.html)

Le broker et le Gateway consultent le registre à chaque décision d’accès. Ce choix supprime le délai d’invalidation d’un cache dans ce sprint. Le callback Mosquitto a un délai de connexion de 250 ms et un délai total de 1 s. Cette solution cible la pile locale à instance unique. Une mesure de charge et une terminaison TLS restent requises avant un déploiement externe.

## Événement et transaction

```mermaid
sequenceDiagram
    participant D as Équipement
    participant G as Gateway / adaptateur
    participant R as Redis Streams
    participant W as Core Worker
    participant P as PostgreSQL
    participant A as Core API / WebSocket
    participant U as Console du propriétaire
    D->>G: Lot authentifié (MQTT via Mosquitto ou HTTP)
    G->>R: telemetry.received
    W->>R: Lecture de iot.ingress
    W->>P: Valider, conserver les mesures et la décision, écrire l’outbox
    W->>R: XACK après transaction
    W->>R: telemetry.validated sur core.events
    A->>R: Lire les changements
    A-->>A: Vérifier session et propriété
    A-->>U: Mesures validées pour l’équipement autorisé
```

Le producteur donne un UUID `message_id`, à réutiliser pour une nouvelle tentative du même lot. Le Gateway en dérive un identifiant stable propre à l’équipement. Le Worker valide atomiquement les clés et valeurs pour la version courante du profil. Les champs numériques, booléens, textes et positions suivent les types et contraintes du profil. Un lot refusé est audité sans conserver les valeurs refusées dans PostgreSQL.

La migration `0004_telemetry` ajoute `telemetry_records` et `processed_events`. La première stocke une valeur JSONB par événement et définition, avec clé, profil via la définition, identifiants, date de mesure et date de réception. La seconde conserve le résultat d’un événement unique, validé ou rejeté. La même transaction sauvegarde l’activité et l’événement de sortie. L’API conserve la lecture historique pour le propriétaire même après archivage.

La file Redis d’ingestion utilise un groupe durable. Une entrée en attente peut être réclamée après 15 secondes. Après cinq livraisons infructueuses, le flux de rejet reçoit la référence de la source et la raison technique. Les charges brutes et validées sont conservées dans les streams par la pile de développement. La rétention et la capacité à long terme devront être définies avec les futurs consommateurs. La confirmation HTTP 202 ou le PUBACK MQTT indique l’acceptation par le transport. La validation métier se constate dans l’historique ou via WebSocket.

## Temps réel

Un JWT CLIENT permet de demander un ticket lié à un seul équipement. Le ticket expire après 30 secondes, se consomme une seule fois et passe dans la première trame WebSocket. Le Core vérifie l’origine puis contrôle la session, l’expiration du JWT et la propriété pendant la connexion. L’interface recharge les dernières valeurs par REST après connexion ou notification.

Les commandes et les accusés de réception applicatifs feront l’objet du sprint suivant.

# ADR 0004 — Distribution et confirmation des commandes

Le Core valide la commande par rapport à la version de profil de l’équipement et à la session CLIENT propriétaire. Les contraintes des paramètres réutilisent la validation typée du profil. Une référence UUID d’envoi permet de rejouer une demande identique sans créer une seconde commande. La même référence avec un autre contenu est refusée.

## Persistance et livraison

La migration `0005_commands` ajoute la table `commands` avec les références de l’équipement, du profil, du protocole et de l’acteur, ainsi que la clé, le libellé, les paramètres JSONB, la source et les dates de cycle de vie. La création et l’événement `command.requested` sont atomiques via l’outbox PostgreSQL. Le Gateway consomme `iot.commands` et relit auprès du Core les commandes éligibles avant de les distribuer.

- **HTTP** garde un index Redis trié par échéance. L’équipement lit ses commandes via `GET /iot/v1/commands`. Un même UUID peut être renvoyé jusqu’à réception de l’accusé ou expiration. L’éligibilité est revérifiée à la lecture.
- **MQTT** publie avec QoS 1 sans rétention sur `weconnect/devices/<id>/commands`, avec une échéance MQTT et une échéance absolue dans le contenu. L’ACL autorise uniquement l’appareil concerné à lire ce sujet et à publier sur son sujet `ack`.

L’état **Transmise** reflète une lecture HTTP ou un PUBACK du broker MQTT. La confirmation finale exige un accusé applicatif authentifié portant le bon UUID de commande et le résultat d’exécution. Une suspension, un archivage ou un changement de configuration empêche les nouvelles livraisons non éligibles. Un équipement qui a déjà reçu une commande doit respecter son échéance absolue.

## États et reprises

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> DISPATCHED : remise au transport
    PENDING --> SUCCEEDED : ACK reçu avant la trace de transmission
    PENDING --> FAILED : ACK négatif reçu avant la trace de transmission
    DISPATCHED --> SUCCEEDED : ACK positif
    DISPATCHED --> FAILED : ACK négatif
    PENDING --> EXPIRED : délai écoulé
    DISPATCHED --> EXPIRED : délai écoulé
```

Le Worker traite les résultats de `iot.acks` en transaction puis acquitte l’entrée Redis. Les identifiants stables et les enregistrements déjà traités dédupliquent les relectures. L’état terminal est conservé et un accusé tardif est audité. Les changements d’état sont publiés par l’outbox sur `core.events` et reçus sur le WebSocket du propriétaire.

Le transport accepte les relectures. L’appareil applique lui-même la déduplication par UUID de commande avant de déclencher un effet. Le simulateur de recette conserve ses décisions et son état dans SQLite. La source `AUTOMATION` appartient au contrat métier prévu pour le futur moteur de règles. L’écran du Sprint 4 envoie des commandes manuelles.

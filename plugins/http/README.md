# Adaptateur HTTP

Le Gateway découvre `weconnect-http` par l’entry point `http`. Le plugin expose `POST /iot/v1/telemetry` derrière Nginx. Il attend `Content-Type: application/json`, l’identifiant de connexion dans `X-Device-Id` et le secret dans `Authorization: Bearer`.

Le corps contient `message_id` (UUID de l’envoi), `measured_at` (date ISO 8601 avec fuseau) et `values` (objet des valeurs par clé de mesure). HTTP 202 signifie que le Gateway a déposé le lot dans Redis. Le Worker applique les contraintes du profil et conserve uniquement les lots valides. [Guide de recette télémétrie](../../docs/recipes/sprint-3.md)

L’appareil authentifié lit les commandes par `GET /iot/v1/commands` et répond par `POST /iot/v1/commands/<uuid>/ack` avec `{"success":true}` ou `{"success":false}`. Les commandes peuvent être présentées plusieurs fois jusqu’à l’accusé ou à leur échéance. L’appareil déduplique les exécutions par UUID. [Recette commandes](../../docs/recipes/sprint-4.md)

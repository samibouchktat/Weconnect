# Adaptateur HTTP

Le Gateway découvre `weconnect-http` par l’entry point `http`. Le plugin expose `POST /iot/v1/telemetry` derrière Nginx. Il attend `Content-Type: application/json`, l’identifiant de connexion dans `X-Device-Id` et le secret dans `Authorization: Bearer`.

Le corps contient `message_id` (UUID de l’envoi), `measured_at` (date ISO 8601 avec fuseau) et `values` (objet des valeurs par clé de mesure). HTTP 202 signifie que le Gateway a déposé le lot dans Redis. Le Worker applique les contraintes du profil et conserve uniquement les lots valides. [Guide de recette](../../docs/recipes/sprint-3.md)

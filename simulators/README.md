# Simulateur de télémétrie

Enregistrer un équipement depuis un compte CLIENT et conserver le secret affiché à l’émission. Le simulateur envoie une mesure de test vers cet équipement réel.

```powershell
uv run --locked python .\simulators\send_telemetry.py http --identifier IDENTIFIANT --values '{"temp":23.5}'
uv run --locked python .\simulators\send_telemetry.py mqtt --identifier IDENTIFIANT --device-id UUID --values '{"temp":23.5}'
```

Remplacer les valeurs d’exemple par l’identifiant d’émission, l’UUID de l’équipement et les clés définies dans son profil. Le programme demande le secret masqué. Les ports habituels sont `18080` pour HTTP et `11883` pour MQTT. Utiliser `--http-url` ou `--mqtt-port` si le port a changé. [Recette du Sprint 3](../docs/recipes/sprint-3.md)

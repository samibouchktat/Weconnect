# Simulateur de télémétrie

Enregistrer un équipement depuis un compte CLIENT et conserver le secret affiché à l’émission. Le simulateur envoie une mesure de test vers cet équipement réel.

```powershell
uv run --locked python .\simulators\send_telemetry.py http --identifier IDENTIFIANT --values '{"temp":23.5}'
uv run --locked python .\simulators\send_telemetry.py mqtt --identifier IDENTIFIANT --device-id UUID --values '{"temp":23.5}'
```

Remplacer les valeurs d’exemple par l’identifiant d’émission, l’UUID de l’équipement et les clés définies dans son profil. Le programme demande le secret masqué. Les ports habituels sont `18080` pour HTTP et `11883` pour MQTT. Utiliser `--http-url` ou `--mqtt-port` si le port a changé. [Recette du Sprint 3](../docs/recipes/sprint-3.md)

## Scénarios de démonstration

`run_scenario.py` utilise les profils de la [recette d’intégration](../docs/recipes/sprint-7.md). Remplacer **IDENTIFIANT** et **UUID** par les valeurs du même équipement. Le terminal demande le secret. Les données sont synthétiques.

```powershell
uv run --locked python .\simulators\run_scenario.py agriculture --identifier IDENTIFIANT --device-id UUID
uv run --locked python .\simulators\run_scenario.py maison --identifier IDENTIFIANT --device-id UUID
uv run --locked python .\simulators\run_scenario.py tracking --identifier IDENTIFIANT --device-id UUID
```

Le réglage initial envoie 90 mesures à 10 secondes d’intervalle. `--samples` et `--interval` règlent la durée. Démarrer **maison** avant **agriculture** pour voir la prise acquitter la commande et émettre sa mesure de retour. **Tracking** transmet les points GPS par MQTT.

## Réception de commandes

Créer un profil avec une commande `set_power` et un paramètre obligatoire `enabled` de type **BOOLEAN**. Associer un équipement à ce profil et choisir la commande qui correspond à son protocole.

```powershell
uv run --locked python .\simulators\receive_commands.py http --identifier IDENTIFIANT --device-id UUID
uv run --locked python .\simulators\receive_commands.py mqtt --identifier IDENTIFIANT --device-id UUID
```

Le simulateur demande le secret masqué et attend les commandes. Il conserve localement la décision par UUID et l’état booléen simulé. [Recette du Sprint 4](../docs/recipes/sprint-4.md)

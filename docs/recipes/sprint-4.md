# Recette du Sprint 4

Lancer la pile locale avec `Start-Dev.ps1`. En CLIENT, créer un profil contenant la commande `set_power`, libellée **Mettre en marche**, avec un paramètre booléen obligatoire `enabled`, libellé **Marche**. Enregistrer un équipement HTTP et un équipement MQTT associés à ce profil.

## Test manuel

1. Lancer [l’actionneur simulé](../../simulators/README.md) avec les identifiants de l’équipement. Si le secret de création a déjà disparu, renouveler ses identifiants depuis sa fiche.
2. Dans **Commandes de l’équipement**, sélectionner la commande et la valeur **Oui** ou **Non**. Cliquer sur **Préparer la commande** puis **Confirmer l’envoi**.
3. Vérifier dans l’historique l’état **Confirmée** après l’ACK applicatif. Le simulateur indique le résultat et conserve son état.
4. Arrêter le simulateur, envoyer une nouvelle commande avec une échéance de dix secondes, puis vérifier **Expirée**. Tester les deux transports.

## Recette automatisée

Le script `tests/integration/Test-Commands.py` utilise les variables `WE_CONNECT_RECIPE_URL`, `WE_CONNECT_RECIPE_MQTT_PORT`, `WE_CONNECT_RECIPE_ADMIN` et `WE_CONNECT_RECIPE_PASSWORD` sur une pile Compose jetable avec un administrateur de recette. Il crée ses comptes, ses profils et ses équipements.

```powershell
uv run --locked python .\tests\integration\Test-Commands.py
```

Les vérifications couvrent l’envoi idempotent, les ACL, le refus d’un accusé étranger, la confirmation HTTP/MQTT, l’échec applicatif MQTT, l’expiration, l’accusé tardif et le WebSocket. La suite de télémétrie du Sprint 3 peut être rejouée sur la même pile de test.

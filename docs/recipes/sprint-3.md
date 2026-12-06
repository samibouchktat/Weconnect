# Recette du Sprint 3

Depuis la racine du dépôt, démarrer la pile dans Windows PowerShell.

```powershell
.\scripts\Start-Dev.ps1
```

1. Ouvrir la console en ADMIN. Dans **Protocoles**, synchroniser le Gateway et vérifier que **MQTT** et **HTTP** sont activés, installés et disponibles.
2. Dans un compte CLIENT, créer un profil de test avec la mesure `temp`, de type **NUMBER**, puis enregistrer un équipement HTTP et un équipement MQTT. Copier les identifiants de chacun lors de l’émission. Relever l’UUID de l’équipement MQTT dans sa fiche ou dans le sujet affiché.
3. Ouvrir la fiche de l’équipement HTTP. Elle indique **En attente**. Dans un terminal, envoyer une mesure avec le [simulateur](../../simulators/README.md). La fiche doit afficher la valeur en temps réel et passer **En ligne**. Refaire la vérification pour MQTT. Après le délai d’inactivité, l’état passe **Hors ligne**.
4. Tester une mesure hors bornes ou une clé inconnue. L’historique ne doit recevoir aucune valeur de ce lot. Tester avec un mauvais secret, puis changer le secret d’un équipement et vérifier le refus de l’ancien.
5. Depuis un deuxième compte CLIENT, ouvrir l’adresse directe de la fiche du premier. L’accès doit être refusé. L’inventaire ADMIN reste réservé à l’état technique.

## Recette automatisée

`Test-Dev.ps1` vérifie les routes publiques et privées, les sondes, la révision Alembic, les deux plugins, Redis Streams, Mosquitto et Mailpit. La recette verticale `Test-Telemetry.py` utilise une pile Compose **jetable** et un ADMIN de recette. Elle crée des comptes et des équipements de test.

```powershell
$env:WE_CONNECT_RECIPE_URL = 'http://127.0.0.1:28080'
$env:WE_CONNECT_RECIPE_MQTT_PORT = '21883'
$env:WE_CONNECT_RECIPE_ADMIN = 'admin-recette@example.org'
$env:WE_CONNECT_RECIPE_PASSWORD = Read-Host 'Mot de passe du compte de recette' -MaskInput
uv run --locked python .\tests\integration\Test-Telemetry.py
Remove-Item Env:WE_CONNECT_RECIPE_PASSWORD
```

La commande `Read-Host -MaskInput` requiert PowerShell 7. Adapter les ports aux publications de la pile jetable.

| Vérification | Preuve |
|---|---|
| HTTP et MQTT réels | Recette verticale et test du plugin HTTP. |
| Limites et validation atomique, historique, déduplication | Pytest Core et recette verticale. |
| Isolation, refus MQTT par sujet, rotation, suspension, ticket à usage unique | Recette verticale sur Docker avec deux comptes CLIENT. |
| États et affichage | Recette verticale et Chromium avec fiche Angular. |
| Migration et non-régression | Alembic sur PostgreSQL jetable, suites Core et Gateway, Ruff, build Angular, recette Docker. |

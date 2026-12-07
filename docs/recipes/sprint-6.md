# Recette du Sprint 6 — Automation Studio

## Simuler une règle

1. Se connecter comme client et ouvrir **Automatisations**, puis **Nouvelle règle**. [Console locale](http://127.0.0.1:18080/regles)
2. Nommer la règle **Serre trop chaude** et sélectionner **Serre Atlas → Température de l’air** comme déclencheur.
3. Dans **SI**, sélectionner la même mesure, **Supérieur à**, puis `25`. Dans **ALORS**, choisir **Alerte interne**, donner un titre et rédiger un court message. Enregistrer la règle.
4. Dans **Simuler la règle**, saisir `27` et lancer le **Dry Run**. La condition apparaît vraie et l’alerte figure dans les actions prévues. Vérifier que l’historique des exécutions réelles et le centre de notifications restent identiques.

## Déclencher une alerte réelle

1. Activer la règle et confirmer. Une nouvelle mesure de `27` déclenche l’alerte. Utiliser le simulateur de télémétrie avec l’identifiant et le secret de l’équipement, puis publier la clé de mesure du profil. [Simulateurs](../../simulators/README.md)
2. Ouvrir **Notifications** et vérifier le titre, la gravité et le compteur. Marquer l’alerte comme lue.
3. Publier à nouveau `27`. Vérifier que la même alerte n’est pas créée une seconde fois. Publier `22` pour réarmer, puis `27` après la temporisation pour vérifier le nouveau déclenchement.
4. Ouvrir l’historique de la règle et consulter les résultats individuels. Mettre en pause la règle après le test.

Pour tester une action **Commande IoT**, choisir comme cible un équipement du client dont le profil contient une commande et démarrer son simulateur de commandes. L’ACK doit apparaître dans l’historique de la règle. [Recette des commandes](sprint-4.md)

Pour tester **E-mail**, l’administrateur atteste l’adresse du propriétaire dans **Comptes clients** après vérification. Ajouter une action **E-mail** à la règle et attendre un nouveau franchissement. Vérifier le message dans Mailpit et le résultat **Acceptée** dans l’historique. Les adresses des comptes déjà présents doivent être attestées avant le premier envoi. [Mailpit local](http://127.0.0.1:18025/)

## Vérifications automatisées

```powershell
uv run --locked --directory apps/core-api python -m pytest -q
uv run --locked --directory apps/protocol-gateway python -m pytest -q
npm --prefix apps/frontend run build
uv run --locked python tests/integration/Test-Automation.py
```

La dernière commande exige une pile de recette jetable. Configurer `WE_CONNECT_RECIPE_URL`, `WE_CONNECT_RECIPE_MQTT_PORT`, `WE_CONNECT_RECIPE_MAILPIT_URL`, `WE_CONNECT_RECIPE_ADMIN` et `WE_CONNECT_RECIPE_PASSWORD`. Le script crée ses propres comptes et équipements, attend une commande HTTP issue d’un capteur MQTT et vérifie l’ACK, l’alerte privée, le WebSocket et Mailpit.

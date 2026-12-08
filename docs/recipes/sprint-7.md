# Recette du Sprint 7 — Intégration

## Parcours des trois scénarios

Créer les profils ci-dessous avec un compte client, puis enregistrer un équipement par profil. Les profils de la recette automatisée reprennent les mêmes clés. [Simulateurs](../../simulators/README.md)

| Scénario | Protocole | Mesures | Commande |
| --- | --- | --- | --- |
| Agriculture | MQTT | `humidite_sol` NUMBER en %, `temperature_air` NUMBER en °C | |
| Maison | HTTP | `etat_prise` BOOLEAN, `puissance` NUMBER en W | `set_power`, paramètre booléen requis `enabled` |
| Tracking | MQTT | `position` LOCATION, `vitesse` NUMBER en km/h, `contact` BOOLEAN | |

1. Lancer le simulateur **maison**. La prise écoute les commandes pendant la collecte. Créer une règle sur le capteur d’**agriculture** avec `humidite_sol < 30`, puis associer les actions **commande** vers la prise, **alerte interne** et **e-mail**. Le compte client doit avoir une adresse attestée. Tester le Dry Run à `18`, puis activer.
2. Lancer le simulateur **agriculture**. À la première mesure sous 30 %, vérifier dans l’historique que `set_power(true)` est acquittée. La prochaine mesure HTTP de la prise doit indiquer que la prise est allumée. Voir l’alerte côté client et l’e-mail dans Mailpit. Des mesures consécutives sous le seuil produisent une seule exécution logique.
3. Lancer le simulateur **tracking**. Ajouter une **Carte GPS** liée à `position` et un indicateur **Vitesse** dans un tableau. Recharger la page et vérifier les dernières valeurs et leurs points historiques.
4. Ouvrir **Audit et livraisons** en administrateur. Filtrer le journal sur `rule.triggered` ou `command.requested`. Les compteurs de livraison indiquent les retours SMTP et les alertes internes. L’identifiant de corrélation permet de suivre les événements d’une même opération.

[Tableaux de bord](http://127.0.0.1:18080/tableaux) · [Automatisations](http://127.0.0.1:18080/regles) · [Audit](http://127.0.0.1:18080/administration/audit) · [Mailpit](http://127.0.0.1:18025/)

## Recette automatisée

Utiliser une pile de recette avec un administrateur dédié, des ports libres et une base jetable. Pour ajouter le plugin de test, inclure `tests/integration/compose.protocol-probe.yaml` après `compose.yaml` et définir `WE_CONNECT_RECIPE_EXPECT_PROBE=1`. Il présente un schéma de configuration au catalogue. La pile habituelle utilise le Gateway standard.

Configurer `WE_CONNECT_RECIPE_URL`, `WE_CONNECT_RECIPE_MQTT_PORT`, `WE_CONNECT_RECIPE_MAILPIT_URL`, `WE_CONNECT_RECIPE_ADMIN` et `WE_CONNECT_RECIPE_PASSWORD` pour la pile de recette. Utiliser Mailpit comme cible SMTP locale pendant le test. Les scripts enregistrent des comptes et appareils jetables.

```powershell
uv run --locked python tests/integration/Test-Demonstrations.py
npm --prefix apps/frontend ci
Push-Location apps/frontend
npx playwright install chromium
Pop-Location
node tests/e2e/Test-Operations.cjs
```

`WE_CONNECT_RECIPE_CHROMIUM` peut pointer vers un exécutable Chromium compatible déjà présent. Les tests vérifient les flux IoT, les permissions, les retours de commande, l’alerte WebSocket, l’e-mail Mailpit et l’écran administrateur. Les mesures de la recette sont synthétiques.

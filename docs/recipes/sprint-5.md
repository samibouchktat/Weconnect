# Recette du Sprint 5 — Dashboard Studio

Ouvrir la console WEConnect et se connecter avec un compte client. Utiliser un équipement qui a déjà transmis des mesures. Avec les données de démonstration, utiliser **Serre Atlas → Température de l’air** ou **Véhicule 12 → Position GPS**. [Connexion WEConnect](http://127.0.0.1:18080/connexion)

## Créer un tableau

1. Ouvrir **Tableaux de bord**, cliquer sur **Nouveau tableau**, saisir un nom et cliquer sur **Créer le tableau**.
2. Glisser **Indicateur** dans la grille, choisir un équipement et une mesure, puis faire de même pour **Courbe** ou **Carte GPS**. Le bouton de la palette permet aussi d’ajouter un widget au clavier.
3. Déplacer l’indicateur par son en-tête et le redimensionner par un bord. Les champs **Colonne**, **Ligne**, **Largeur** et **Hauteur** permettent de régler la position et les dimensions depuis le panneau **Propriétés**.
4. Cliquer sur **Enregistrer**, puis recharger la page. Vérifier les titres, les liaisons et la disposition. Publier une nouvelle mesure pour vérifier l’actualisation en mode lecture.
5. Ajouter le widget **État** pour voir le statut calculé à partir de la dernière activité. Un équipement archivé doit afficher **Source indisponible** sur le tableau déjà enregistré.

## Envoyer une commande

1. Choisir un équipement dont le profil définit une commande. Pour un **Interrupteur**, choisir un paramètre booléen. Pour un **Curseur**, saisir des bornes compatibles avec le paramètre numérique.
2. Enregistrer le tableau. En mode lecture, déclencher l’action et valider la confirmation.
3. Faire acquitter la commande par l’équipement ou le simulateur. Vérifier **Dernière commande · Confirmée** sur le widget et la même commande dans l’historique de l’équipement. [Recette des commandes](sprint-4.md) · [Simulateur](../../simulators/README.md)

## Vérifier les permissions

- Avec un autre compte client, un lien direct vers le tableau renvoie un refus de lecture. Le compte propriétaire peut renommer ou supprimer le tableau.
- Avec un compte administrateur, ouvrir **Tableaux de bord** depuis l’espace d’administration pour voir les compteurs. La lecture et l’exécution des commandes d’un tableau client sont réservées à son propriétaire.

## Exécuter les tests automatisés

Depuis la racine avec Python 3.12 et uv.

```powershell
uv run --locked --directory apps/core-api python -m pytest -q
uv run --locked --directory apps/protocol-gateway python -m pytest -q
npm --prefix apps/frontend run build
```

Configurer `WE_CONNECT_TEST_DATABASE_URL` sur une base PostgreSQL de test pour inclure les cas de concurrence. Les recettes d’intégration utilisent une pile jetable et les variables `WE_CONNECT_RECIPE_URL`, `WE_CONNECT_RECIPE_MQTT_PORT`, `WE_CONNECT_RECIPE_ADMIN` et `WE_CONNECT_RECIPE_PASSWORD` propres à cette pile.

```powershell
uv run --locked python tests/integration/Test-Telemetry.py
uv run --locked python tests/integration/Test-Commands.py
```

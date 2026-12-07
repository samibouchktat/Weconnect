# ADR 0005 — Dashboard Studio

Les tableaux de bord appartiennent à un compte client. Le Core conserve la configuration dans `dashboards`, `widgets` et `widget_bindings`. Chaque équipement reste rattaché à sa version de profil et chaque liaison référence l’identifiant de la définition utilisée. Une source archivée reste visible comme indisponible jusqu’à son remplacement.

Le studio travaille sur une grille de 12 colonnes et 72 lignes. Le Core valide la taille et la position des widgets, interdit le chevauchement et limite un tableau à 20 widgets. L’enregistrement remplace la configuration dans une transaction et vérifie la révision. Une édition concurrente reçoit une réponse `409`.

| Widget | Liaison |
| --- | --- |
| Indicateur | Dernière mesure |
| Jauge | Mesure numérique et bornes d’affichage |
| Courbe | Jusqu’à quatre séries numériques |
| Carte GPS | Dernière position et historique récent d’une mesure `LOCATION` |
| État | État de l’équipement calculé à partir de son activité |
| Interrupteur | Commande à paramètre booléen et mesure de retour facultative du même équipement |
| Bouton | Commande avec paramètres enregistrés |
| Curseur | Commande à paramètre numérique et bornes compatibles avec le profil |

La lecture récupère les mesures, les positions et les états depuis le Core. Un ticket WebSocket à usage unique borne l’abonnement au tableau du client. Les événements de ses équipements déclenchent une notification brève, suivie d’une lecture HTTP autorisée. L’administration dispose de compteurs globaux. Un envoi depuis un widget exige une confirmation dans l’interface et une révision encore valide. Il emprunte le circuit de validation, de distribution, d’audit et d’acquittement du Sprint 4.

Angular Gridster conserve la disposition sur écran large. Sur mobile, les widgets s’empilent dans l’ordre de lecture. ECharts et Leaflet sont chargés à la demande. La carte utilise un fond mondial de terres émergées à l’échelle 1:110 millions et charge cet actif depuis WEConnect. Les coordonnées affichées proviennent de la télémétrie. [Données Natural Earth](https://github.com/nvkelso/natural-earth-vector/blob/v5.1.2/geojson/ne_110m_land.geojson) · [Conditions d’utilisation](https://www.naturalearthdata.com/about/terms-of-use/).

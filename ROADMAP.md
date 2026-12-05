# WEConnect — Roadmap 21 jours

Chaque jalon : code réel, tests exécutés ou limitation déclarée, README et docs/PROGRESS.md actualisés. Aucun push automatique. Les jours sont relatifs au démarrage et non des dates promises. Préserver 2 jours de buffer.

| Jours | Lot | Critère de sortie |
|---|---|---|
| J1 | Sprint 0 fondations | Compose, healthchecks, Angular shell, Core/Gateway/Worker, CI, migrations initiales, contrat SDK minimal, test smoke |
| J2–3 | Identité et profils | ADMIN/CLIENT, isolation, comptes, profils versionnés, migrations et tests négatifs |
| J4–6 | Objets et flux vertical | credentials MQTT/HTTP réels, deux plugins, simulation, stockage, WS, première mesure affichée |
| J7–8 | Commandes | ACK applicatif MQTT/HTTP, expiration, sécurité et tests de doublons |
| J9–13 | Dashboard Studio | UI client/admin essentielle, grille, sauvegarde, widgets et carte GPS |
| J14–15 | Automation Studio | ECA, dry run, cooldown, historique, interprotocole |
| J16 | Notifications | Mailpit, SMTP, alertes internes, retry, centre notifications |
| J17–18 | Intégration | trois simulateurs, audit, sécurité, E2E, extensibilité plugin factice |
| J19 | Qualité | Locust, résultats réels, corrections et documentation |
| J20–21 | Livraison | buffer, cahier des charges final, UML à jour, rapport, répétition démo |

## Sprint 0 — scope strict
- Inventorier repo et outils ; préserver documentation ; créer structure monorepo, README, .gitignore, .env.example, compose.yaml, Dockerfiles, scripts de démarrage, lockfiles et CI minimale.
- Core FastAPI : /health/live et /health/ready vérifiant DB/Redis ; SQLAlchemy async et Alembic initialisé. Gateway : endpoints santé et SDK/registry minimal typé, sans simuler un protocole fonctionnel. Worker : processus avec démarrage/arrêt propre et contrôle dépendances, pas de faux traitement métier.
- Compose : frontend, core-api, core-worker, protocol-gateway, postgres, redis, mosquitto, mailpit (dev). Volumes, healthchecks, ports locaux, réseau interne. Mosquitto sans anonymat avec credential technique de dev généré hors Git. Mailpit SMTP en interne, interface locale.
- Angular : vérifier compatibilités Node/Angular/CDK/PrimeNG/Gridster2/Tailwind/ECharts/Leaflet ; shell professionnel WEConnect, écran état services avec vraies réponses API, sans faux login ou données métier.
- Test smoke API/registry, build Angular, validate compose, démarrage services et vérification HTTP si outils présents. Documenter exactement commandes, versions, résultats et blocages. Ne pas mettre en œuvre auth, gestion objets, dashboards ni règles dans Sprint 0.

## Réduction de scope si retard
Reporter widgets P1, export/import, duplication, thèmes avancés, filtres et polish. Protéger isolation, deux protocoles, ACK, profils configurables, dashboard No-Code, ECA et notifications. Si les P0 sont menacés, signaler immédiatement et proposer un arbitrage explicite. Ne jamais supprimer la sécurité pour une démo.

## Démo jury
1. Admin crée deux clients, profil public et vérifie protocoles. Client A ajoute capteur MQTT, pompe HTTP et traceur MQTT à partir de profils. Client B ne voit rien de A.
2. Client A crée dashboard visuel, place jauge, courbe, contrôle et carte ; sauvegarde, recharge, observe télémétrie réelle des simulateurs.
3. Configure règle humidité <30%, commande set_power(true), e-mail et alerte. Dry Run explique sans effet ; active, simule 18%, observe ACK et Mailpit. Répétition n'envoie pas une nouvelle action logique ; retour à faux réarme.
4. Montre maison HTTP et tracking MQTT, puis plugin de test installé sans modification du Core ; présente résultats des tests, limitations et diagrammes.

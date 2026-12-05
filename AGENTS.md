# WEConnect — instructions permanentes pour Codex

## Mission et sources
Construire une plateforme IoT générique, multiprotocole, configurable, sécurisée et démontrable en 21 jours. Lire avant toute modification `CAHIER_DES_CHARGES.md`, `ARCHITECTURE.md`, `ROADMAP.md` et les documents présents dans `documentation/`. Préserver les diagrammes et documents académiques existants. Le nom produit est WEConnect ; utiliser `weconnect` pour les identifiants techniques. Les anciennes mentions NEXORA dans les documents historiques ne désignent pas un autre produit.

Les fichiers Markdown de référence consolident les décisions récentes. Si une contradiction subsiste, la signaler dans `docs/decisions/` et choisir l'option la plus sûre et la moins complexe, sans changer un objectif validé. Ne pas considérer un diagramme comme une preuve d'implémentation.

## Règles non négociables
- Python 3.12 / FastAPI, SQLAlchemy 2, Alembic, PostgreSQL JSONB ; Angular / TypeScript strict, PrimeNG, Tailwind, Signals, RxJS ; aucun remplacement par React ou Node backend.
- Monolithe métier modulaire + Gateway indépendant ; worker même code/image que Core. Redis Streams pour événements ; Mosquitto/Paho pour MQTT. Pas de microservices métier supplémentaires, Kafka ou Kubernetes.
- Les plugins MQTT/HTTP implémentent un SDK commun, découverts par entry points `weconnect.protocols`. Aucun branchement par protocole dans le métier. Ne jamais exécuter de plugin téléversé par un utilisateur.
- Deux rôles ADMIN et CLIENT. Authentifier et vérifier la propriété côté serveur pour toute ressource, référence, commande, abonnement WS et action automatique. Admin sans pilotage ni accès brut aux mesures privées. Ne jamais faire confiance aux identifiants de propriétaire fournis par les appareils.
- Pas de secrets versionnés, pas de mots de passe en clair, pas d'authentification MQTT anonyme, pas de contournement des tests de sécurité. Argon2id pour comptes ; secrets d'appareils adaptés à leur mode d'authentification. Ne pas journaliser les secrets.
- Métadonnées pour profils, formulaires de protocole, widgets et règles. Pas de logique codée en dur pour serre, maison ou GPS hors simulateurs/fixtures.
- Pas de `eval`, `exec` ni de code utilisateur exécutable. ECA déterministe, Dry Run sans effets, commandes confirmées par ACK applicatif, expiration et idempotence. Ne pas promettre exactement-once.
- Ne pas déclarer une fonctionnalité terminée si elle est fictive, partiellement implémentée ou non testée. Les données simulées doivent être identifiées comme telles.

## Méthode de travail
1. Inspecter Git, fichiers, dépendances et contraintes locales. Ne pas écraser les modifications existantes. Ne jamais supprimer les documents, réinitialiser Git, lancer de commande destructive ni publier de commit/push sans demande explicite.
2. Lire le lot courant dans ROADMAP.md ; proposer un plan court et l'exécuter. Ne pas implémenter tous les lots en une fois. Faire des changements petits et testables, avec migrations réversibles quand possible.
3. Vérifier les versions réellement compatibles (Angular/CDK/PrimeNG/Gridster2, Node et TypeScript), utiliser versions verrouillées et lockfiles ; pas de `--force` ou `--legacy-peer-deps` pour masquer un conflit.
4. Ajouter les tests positifs et négatifs, exécuter les commandes disponibles, corriger les erreurs ; si Docker ou autre outil manque, le signaler avec la commande exacte à exécuter. Ne jamais inventer une sortie de test.
5. Mettre à jour README, OpenAPI et `docs/PROGRESS.md` : changements, preuves, tests, risques, décisions, prochaine tâche. Arrêter au jalon demandé et fournir un résumé des fichiers et commandes.

## Qualité
Backend : annotations de types, Pydantic aux frontières, transactions explicites, gestion des erreurs, logs structurés, UTC, UUID. Domain/Application indépendants des frameworks pour les modules complexes ; CRUD simples sans abstraction inutile. Frontend : composants standalone, lazy routes, formulaires réactifs, erreurs et états vides/chargement, navigation clavier, UI professionnelle responsive. Les guards ne sont pas une sécurité serveur. Tests : Pytest, Playwright, Locust ; CI GitHub Actions. Toute modification doit conserver le démarrage Docker Compose et les tests déjà verts.

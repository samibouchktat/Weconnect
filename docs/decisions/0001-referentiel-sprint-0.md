# Référentiel appliqué au Sprint 0

Le dossier `documentation/` contient le sujet académique, le cahier des charges v1.0 et les UML historiques. Le cahier des charges Markdown v2.0, l’architecture, la roadmap et `PROMPT_CODEX.md` fixent le périmètre d’implémentation et priment pour les décisions consolidées.

| Écart observé dans les sources | Décision d’implémentation |
|---|---|
| Les UML emploient NEXORA et le groupe `nexora.protocols`. | Marque WEConnect, identifiants `weconnect` et découverte `weconnect.protocols`. |
| Le planning PDF regroupe les fondations et l’authentification sur J1–J2. | La roadmap sépare le Sprint 0 de l’identité et des profils. La migration de référence initialise Alembic. |
| Le PDF v1 et certains UML décrivent un binding simple, des statuts et des streams antérieurs aux décisions finales. | Les bindings multiples, `PENDING`, les états de livraison et les streams définis par le cahier v2 et `ARCHITECTURE.md` font référence pour les lots métier. |

Le Gateway expose le cycle de vie des adaptateurs et l’éditeur Redis Streams dans le contexte du SDK. Le fournisseur de configuration des appareils, la normalisation métier et le montage des routes rejoindront ce contexte avec le premier flux IoT authentifié. La Gateway n’a aucun accès au réseau PostgreSQL. Le Core Worker est un processus séparé de la même image que le Core API, avec des sondes réelles et une libération ordonnée des ressources à l’arrêt.

Les trois publications Compose sont limitées à l’interface de bouclage. Le choix des ports `18080`, `11883` et `18025` permet de cohabiter avec les configurations locales courantes. Ils sont réglables dans `.env` et contrôlés avant le démarrage. Le SMTP de Mailpit reste sur le réseau dédié du Worker. Les interfaces de santé sont routées explicitement par Nginx.

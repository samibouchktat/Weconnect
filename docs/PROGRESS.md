# Journal WEConnect

## 5 décembre 2026 · Sprint 0 — Project Foundation

**État de la revue** — Sprint 0 opérationnel et prêt pour la revue architecturale. Les trois images WEConnect ont été construites et les huit conteneurs sont passés à l’état `healthy`. La recette d’intégration et le contrôle indépendant des URL locales ont réussi.

### Réalisations

- Lecture d’`AGENTS.md`, `CAHIER_DES_CHARGES.md`, `ARCHITECTURE.md`, `ROADMAP.md` et `PROMPT_CODEX.md`, du document Word, du texte de conception, des deux PDF (2 et 22 pages) et des 11 diagrammes UML. Écarts de version consignés dans `docs/decisions/`.
- Core API FastAPI et Core Worker issus de la même image. Les deux processus gèrent leurs connexions SQLAlchemy async et Redis pendant leur cycle de vie. Sondes de vivacité et de disponibilité, et contrat OpenAPI accessible via Nginx.
- Protocol Gateway dans une image indépendante. SDK typé, découverte des entry points, validation des identifiants et de la version du SDK, gestion du démarrage et de l’arrêt, publication d’enveloppes vers les streams de la Gateway. Les adaptateurs métier MQTT et HTTP seront installés avec le lot objets et protocoles.
- Application Angular standalone en TypeScript strict, PrimeNG et Tailwind. L’écran de supervision interroge les trois processus et distingue une dépendance indisponible d’une sonde injoignable.
- Compose à huit services en profil `dev`, volumes persistants, réseaux de données isolés et publications sur `127.0.0.1`. Mosquitto exige un identifiant et limite le compte technique au topic de santé. Mailpit expose son interface en local et son SMTP sur le réseau du Worker.
- Migration Alembic `0001_foundation`, scripts PowerShell de lancement et de recette, tests Pytest et workflow GitHub Actions. Git est resté sur `main`, sans commit ni push.

### Versions verrouillées

| Couche | Versions |
|---|---|
| Python | CPython **3.12.16** dans l’image et pour les tests de la session, uv **0.13.13**. Python **3.11.9** est l’installation initiale de Windows. |
| Backend | FastAPI **0.165.2**, Pydantic **2.14.4**, SQLAlchemy **2.0.59**, asyncpg **0.32.0**, Alembic **1.20.1**, redis-py **8.2.0**, Uvicorn **0.55.0**. Voir `uv.lock`. |
| Frontend | Node **22.16.0**, npm **11.10.0**, Angular Framework **21.2.27**, CLI et builder **21.2.32**, CDK **21.2.14**, TypeScript **5.9.3**, RxJS **7.8.2**, PrimeNG **21.1.10**, Tailwind/PostCSS Tailwind **4.3.5**. Voir `apps/frontend/package-lock.json`. |
| Futurs widgets | Gridster2 **21.0.1**, ECharts **6.1.0** et Leaflet **1.9.4** résolus et installés dans les dépendances de développement. Leur intégration fonctionnelle relève du Dashboard Studio. |
| Déploiement | Docker Compose **v2.40.3-desktop.1**. Images verrouillées par digest pour PostgreSQL **17.10**, Redis **8.8.0**, Mosquitto **2.0.22**, Mailpit **1.29.6**, Nginx **1.30.2** et les images de build Python/Node. |

Les contraintes Node et TypeScript ont été recoupées avec la documentation Angular et les champs `engines` et `peerDependencies` du registre npm. Installation avec vérification stricte des dépendances pairs. [Compatibilité Angular](https://angular.dev/reference/versions)

### Commandes et résultats observés

| Vérification | Commande ou méthode | Résultat |
|---|---|---|
| Dépôt et environnement | `git status --short --branch`, `git remote`, `node --version`, `npm --version`, `python --version`, `docker compose version` | `main` sans commit, remote `origin`, versions locales vérifiées. |
| Inventaire et ports | `docker ps`, vue **Only show running containers** de Docker Desktop, essais de liaison TCP sur `127.0.0.1` | Le CLI a été refusé. Docker Desktop affichait zéro conteneur en cours d’exécution au moment de l’observation. Les ports **18080**, **11883** et **18025** ont pu être ouverts et libérés par l’essai. Aucun conteneur existant n’a été modifié. |
| Secrets et Compose | `scripts/Initialize-Dev.ps1`, `docker compose --profile dev config --quiet`, inspection de la configuration résolue | Création de `.env` local, réutilisé au second passage. Huit services, image unique pour les deux processus Core, trois ports de bouclage, réseau PostgreSQL absent de la Gateway. Syntaxe des scripts PowerShell valide. |
| Installation et lint backend | `uv sync --locked`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .` | Installation avec Python 3.12.16, lint et format valides. |
| Tests Core | `uv run --locked --directory apps/core-api python -m pytest -q` | **7 réussis**. Sondes API et Worker, cas dégradé et schéma OpenAPI. |
| Tests Gateway | `uv run --locked --directory apps/protocol-gateway python -m pytest -q` | **9 réussis**. Registre via métadonnées d’entry point, doublon, compatibilité, cycle de vie, dégradation et routage d’enveloppes. |
| Migration | `alembic upgrade head --sql`, `alembic downgrade 0001_foundation:base --sql` depuis le Core via uv | SQL de montée et de retour arrière généré. Après démarrage Docker, `alembic current --check-heads` a confirmé `0001_foundation (head)` sur PostgreSQL. |
| Installation et build frontend | `npm ci --no-audit --no-fund`, `npm run build` depuis `apps/frontend` | Build Angular de production vérifié avec le lockfile et reproduit dans l’image Linux. Bundle initial local de **449,28 kB**. |
| Audit npm | `npm audit --json`, `npm audit --omit=dev --audit-level=moderate` | **0** alerte dans les dépendances de production. **11** dans l’arbre complet, dont **1 élevée** sur `tar` et **10 modérées** dans l’outillage npm/CLI. Le builder et la CLI ont été mis à jour dans la branche Angular 21. Le correctif global proposé par npm implique une rétrogradation majeure de la CLI. |
| Build Docker | `docker compose --profile dev build` | Refus sur le fichier `buildx\.lock`. Nouvel essai avec une configuration CLI temporaire, puis refus au ping de `dockerDesktopLinuxEngine`. |
| Démarrage depuis le terminal Codex | `docker compose --profile dev up -d --no-build --wait --wait-timeout 30` | Refus d’accès à `dockerDesktopLinuxEngine` avant démarrage. L’exécution hors sandbox est désactivée pour ce terminal. |
| Build et démarrage Docker de la pile | `.\scripts\Start-Dev.ps1` depuis Windows PowerShell 5.1 de l’utilisateur | Le journal fourni confirme le build des trois images en **140,1 s**. Les **8** conteneurs ont atteint l’état `healthy`. Le Core API et le Worker utilisent tous deux `weconnect-core:dev`. |
| Recette depuis PowerShell | `.\tests\integration\Test-Dev.ps1`, appelé par le script de démarrage | Trois sondes de disponibilité **HTTP 200**, requête Angular et contrat OpenAPI valides, Alembic à la révision **0001_foundation**, publication MQTT authentifiée acceptée et tentative anonyme refusée. Mailpit joignable en HTTP et réponse SMTP positive depuis le Worker. |
| Sondes et routes de la pile démarrée | `Invoke-WebRequest`, `Invoke-RestMethod` | **200** pour les trois sondes de vivacité, les trois sondes de disponibilité et l’alias versionné du Core. **200** pour `/etat`, le schéma OpenAPI et Mailpit `/readyz`. **404** sur les chemins contrôlés `/api/v1/internal/device-config` et `/iot/v1/telemetry`. |
| Nginx et dégradation hors Compose | `nginx -t` (Nginx Windows 1.30.2), sondes HTTP via un proxy local de vérification | Configuration du dépôt valide. Les processus Uvicorn natifs ont répondu **200** en vivacité et **503** en disponibilité lorsque PostgreSQL et/ou Redis étaient injoignables. |
| Console dans le navigateur | Visite de `/etat` sur la pile Docker et action **Actualiser** | **3/3** services disponibles et horodatage mis à jour. Mise en page contrôlée sur ordinateur et à **375 px** sans débordement horizontal. |

### Recette et URL locales

| Service | Accès vérifié | Résultat |
|---|---|---|
| Frontend Nginx | http://127.0.0.1:18080/etat | Image construite, HTTP 200 et console vérifiée dans le navigateur |
| Core API | http://127.0.0.1:18080/health/ready | HTTP 200, PostgreSQL et Redis disponibles, migration confirmée |
| Core Worker | http://127.0.0.1:18080/health/worker/ready | HTTP 200 et processus distinct en état `healthy` |
| Protocol Gateway | http://127.0.0.1:18080/health/gateway/ready | HTTP 200 avec Redis disponible |
| PostgreSQL et Redis | `postgres:5432`, `redis:6379` | Conteneurs `healthy`, dépendances confirmées par les sondes, ports non publiés |
| Mosquitto | mqtt://127.0.0.1:11883 | Publication technique acceptée et connexion anonyme refusée |
| Mailpit | http://127.0.0.1:18025 et `mailpit:1025` | HTTP 200 et réponse SMTP 250 depuis le Worker |

```powershell
Set-Location 'C:\Users\Utilisateur\Desktop\Weconnect'
.\scripts\Start-Dev.ps1
.\tests\integration\Test-Dev.ps1
```

`Start-Dev.ps1` inclut le test d’intégration. La seconde commande de script permet de rejouer la recette sur des services déjà démarrés. Le workflow CI est configuré pour les mêmes vérifications. Il n’a pas été exécuté sur GitHub dans cette session. Les huit conteneurs WEConnect ont été laissés en cours d’exécution pour la revue.

### Prochain jalon

Revue architecturale du Sprint 0. Le point de vigilance restant concerne les alertes npm de l’outillage de build. Après validation, le lot identité/RBAC introduira les comptes ADMIN et CLIENT, Argon2id, les sessions révocables, l’isolation des ressources et les profils versionnés.

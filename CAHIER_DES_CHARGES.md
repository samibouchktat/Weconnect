# WEConnect — Cahier des charges fonctionnel et technique
Version 2.0 — référence d'implémentation, 5 décembre 2026. Horizon : 21 jours de travail. Statut : cadrage validé ; détails techniques ci-dessous à implémenter et vérifier. Sources : sujet académique (2 pages), cahier des charges PDF v1.0 (22 pages), documents et diagrammes du ZIP, décisions des étapes 01–06. Les identifiants RF-001 à RF-115 de l'analyse fonctionnelle restent historiques ; les lots ci-dessous regroupent les exigences pour le développement. Aucun résultat n'est encore acquis.

## 1. Objectif et périmètre
Une plateforme unique permet d'intégrer, superviser et piloter des objets hétérogènes sans changer le noyau. Deux protocoles opérationnels MQTT et HTTP, profils configurables, historique, temps réel, commandes, Dashboard Builder No-Code, moteur ECA avec simulation et notifications e-mail/In-App. Trois démos : agriculture, maison, tracking. Les extensions CoAP, SMS, WhatsApp, IA/ML, marketplace, installation à chaud, application mobile native et Kubernetes sont hors MVP. P0 obligatoire ; P1 reportable.

## 2. Acteurs et permissions
| Domaine | ADMIN | CLIENT |
|---|---|---|
| Comptes | créer, modifier, suspendre, rechercher | profil personnel, mot de passe |
| Profils | CRUD/archivage modèles publics | consulter publics, CRUD modèles privés |
| Protocoles | lister, activer/désactiver, état | sélectionner actifs |
| Équipements | inventaire et état technique global | CRUD/archivage propres objets |
| Mesures/commandes | statistiques techniques, pas de mesures privées ni pilotage | propres mesures et commandes |
| Dashboards/règles | supervision technique sans contenu privé | CRUD propres ressources, simulation |
| Notifications/audit | suivi technique et audit global expurgé | propres alertes et historiques |
Deux rôles seulement. Les objets et SMTP sont des acteurs techniques. Création des comptes par ADMIN. Suspension : invalider sessions, bloquer nouvelles commandes et règles, empêcher accès WS ; documenter le traitement des commandes déjà parties. Pas de destinataires e-mail arbitraires : adresse vérifiée du propriétaire.

## 3. Exigences par domaine
| Lot | P0 | P1 |
|---|---|---|
| L01 Identité | login, logout, refresh rotatif, profil, mot de passe, RBAC, isolation, gestion comptes | reset par e-mail |
| L02 Profils | modèles publics/privés, types, unités, contraintes, commandes paramétrées, versions, archivage | duplication |
| L03 Objets/protocoles | CRUD objets, profil/protocole, formulaire généré par schéma, credentials uniques, état/last_seen, plugins découverts, activation admin | test connexion UI, rotation UI avancée |
| L04 Télémétrie | MQTT/HTTP, normalisation, validation, historique filtré/paginé, dernières valeurs, WS | CSV, agrégations avancées |
| L05 Commandes | paramètres validés, manuel/automatique, MQTT/HTTP, ACK, statut, expiration, historique | fonctions avancées |
| L06 Dashboard | CRUD, palette, drag/drop, déplacement, resize, bindings, configuration, sauvegarde, modes lecture/édition, widgets jauge/courbe/KPI/interrupteur/bouton/curseur/carte/état | barres, tableau, import/export, duplication, génération initiale |
| L07 Règles | CRUD, activation, source unique, conditions typées AND/OR, actions multiples, cooldown, Dry Run explicable, historique/résultats | duplication, réarmement personnalisable |
| L08 Notifications | e-mail SMTP et In-App, gravité, contenu, compteur non lu, lecture, WS, statut et retries | préférences, filtres avancés |
| L09 Administration/qualité | statistiques, inventaire, état protocoles, audit opérations sensibles, sécurité, tests | tableaux audit avancés, supervision fine |

## 4. Règles métier et modèle
- User : e-mail unique normalisé, rôle ADMIN ou CLIENT, statut ACTIVE/SUSPENDED. Chaque ressource privée a un propriétaire CLIENT. Vérifier les références à chaque mutation et exécution ; les modèles publics sont créés par ADMIN.
- DeviceProfile : version immuable dès usage pour changements incompatibles ; définitions TelemetryDefinition et CommandDefinition uniques par clé et version. Types NUMBER, INTEGER, BOOLEAN, STRING, LOCATION (lat/lon validés). Un modèle peut être capteur seul ou actionneur seul. Device référence exactement un profil et un protocole installé ; paramètres transport séparés des capacités. Un credential actif par objet ; révoquer anciens secrets. États PENDING, ONLINE, OFFLINE, DISABLED ; PENDING signifie jamais vu (ancien UNKNOWN du PDF). Timeout configurable, 60 s proposé.
- TelemetryRecord : une valeur par définition, event_id + telemetry_definition_id unique ; received_at et measured_at UTC. Validation atomique du lot reçu ; message invalide rejeté et tracé, aucune règle. Identité issue du canal authentifié. Les valeurs historiques restent liées à leur version de profil.
- Command : UUID, paramètres, source MANUAL/AUTOMATION, échéance (60 s proposée), PENDING → DISPATCHED → SUCCEEDED/FAILED/EXPIRED ; échec/expiration possible depuis PENDING. ACK applicatif du bon appareil et command_id requis ; PUBACK ne suffit pas. ACK tardif journalisé sans écraser état terminal. Pas de redistribution après expiration. Appareil déduplique command_id ; privilégier set_power plutôt que toggle non idempotent.
- Dashboard possède widgets ; WidgetLayout (x,y,width,height) et WidgetBinding (device, type TELEMETRY/COMMAND/DEVICE_STATUS, définition éventuelle, paramètres). Plusieurs bindings permis, même propriétaire. Valider la compatibilité et dimensions côté serveur. Une jauge/courbe utilise des numériques ; carte LOCATION ; interrupteur commande binaire et état confirmé si disponible. Un widget ne stocke aucun secret ; source archivée devient indisponible.
- Rule possède un RuleTrigger (device + définition), un ConditionGroup AND/OR plat de 1..n conditions et 1..n RuleAction. Opérateurs EQ NE GT GTE LT LTE selon types. Conditions du MVP évaluées sur les champs du message source courant ; champ nécessaire absent/invalide → pas d'action. Actions COMMAND (cible du même client), EMAIL, IN_APP. Cooldown atomique et unicité rule_id+event_id. Déclenchement faux→vrai par défaut (premier vrai éligible), retour à faux réarme ; un franchissement bloqué par cooldown n'est pas rejoué automatiquement, prochain franchissement requis. Aucun arrêt implicite de pompe : règle distincte explicite. Dry Run réutilise évaluateur, retourne chaque condition et résultat, n'écrit ni état ni historique métier et ne produit aucun effet. Historique RuleExecution + ActionExecution, snapshot des configurations, résultats partiels possibles.
- Notification : contenu, destinataire, gravité INFO/WARNING/CRITICAL, read_at. NotificationDelivery par canal, statut PENDING/ACCEPTED/RETRY_PENDING/FAILED, tentatives (3 max proposées), timestamps et erreur. ACCEPTED = accepté par SMTP, pas reçu en boîte. Déduplication logique par action ; résultat SMTP ambigu signalé, pas de promesse exactement-once. Échec SMTP indépendant de télémétrie/commandes. Templates HTML échappés, variables autorisées. Notification visible In-App seulement si canal demandé. Mailpit local ; SMTP réel nécessaire en production.
- Archivage équipement désactive règles qui le référencent et bloque nouvelles commandes ; profil utilisé non supprimable. Désactivation protocole bloque les nouvelles communications et commandes (politique explicite, ne pas perdre historique). Audit : auteur/service, ressource, action, résultat, correlation_id, UTC ; aucun secret.

## 5. Expérience utilisateur
Identité visuelle SaaS WEConnect : bleu nuit, turquoise, surfaces claires/sombres cohérentes, sidebar, typographie et états accessibles. Login, accueil Admin/Client distincts. Admin : comptes, profils publics, protocoles, inventaire, audit. Client : accueil, appareils, profils, historique, Dashboard Studio, Automation Studio, notifications, profil. Dashboard Studio : palette à gauche, grille centrale, panneau de propriétés à droite, sauvegarde et aperçu. Automation Studio : WHEN/IF/THEN, groupes, actions, cooldown, Dry Run et historique. Aucun écran factice présenté comme opérationnel.

## 6. Recette obligatoire
| Test | Résultat attendu |
|---|---|
| T01 | Connexion ADMIN/CLIENT, compte suspendu et refresh révoqué refusés |
| T02 | Client B ne peut lire, modifier, commander ou s'abonner aux ressources A, y compris via références imbriquées |
| T03 | Création profil inédit + objet MQTT/HTTP sans modifier le Core ; mauvais credential refusé |
| T04 | Mesures MQTT et HTTP valides stockées et visibles WS ; invalides rejetées |
| T05 | Commandes MQTT et HTTP confirmées ; sans ACK expiration ; ACK étranger refusé |
| T06 | Dashboard drag/drop et resize sauvegardés ; rechargement restaure positions/bindings ; incompatibilité refusée |
| T07 | Humidité 18 < 30 déclenche commande interprotocole, e-mail et alerte ; répétition bloquée ; retour à faux réarme |
| T08 | Dry Run fournit explication sans commande, notification, écriture métier ni modification cooldown |
| T09 | Mailpit capture e-mail ; indisponibilité SMTP n'arrête pas collecte ; échec et retry tracés |
| T10 | Plugin de test découvert via entry point, schéma exposé sans changement du Core |
| T11 | Rejeu événement et reprise worker : pas de nouvelle action logique ; redémarrage conserve données |
| T12 | GPS carte et historique, maison contrôle confirmé, agriculture automatisation complète |

## 7. Exigences qualité
Objectifs à mesurer sur environnement documenté : 100 objets simulés, jusqu'à 100 messages/s, p95 affichage <1 s, CRUD <300 ms, évaluation règle <200 ms, soumission SMTP <10 s en conditions normales ; couverture 80 % des modules critiques. Ce ne sont pas des résultats garantis. Sécurité : Argon2id, JWT courts, sessions refresh rotatives, TLS HTTPS/WSS/MQTT si exposé, ACL topics, clés HTTP, secrets hors Git, pas d'accès anonyme, limites taille/débit. Portabilité : Docker Compose, volumes, healthchecks, migrations, README, sauvegarde/restauration. Tests Pytest, intégration, Playwright, Locust. API OpenAPI.

## 8. Livrables et arbitrage
Dépôt avec code, tests, CI, migrations, deux plugins fonctionnels, trois simulateurs, interface admin/client, documentation, rapport et démo. Le PDF historique et les UML existants sont préservés. Les décisions récentes de classes (bindings multiples, définitions versionnées, états) prévalent sur les exemples anciens. Les objectifs P0 et sécurité ne sont pas supprimés pour gagner du temps ; remonter tout retard et réduire P1 en premier. Voir ARCHITECTURE.md et ROADMAP.md.

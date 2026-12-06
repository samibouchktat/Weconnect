# Recette du Sprint 2

## Démarrage

```powershell
Set-Location 'C:\Users\Utilisateur\Desktop\Weconnect'
.\scripts\Start-Dev.ps1
docker compose --profile dev ps
.\tests\integration\Test-Dev.ps1
```

Le script de démarrage inclut déjà la recette d’intégration. La dernière commande la rejoue seule. L’amorçage d’un ADMIN sur une installation vide reste interactif et est documenté dans le [README](../../README.md).

## Parcours manuel

1. Se connecter en ADMIN. Dans **Comptes clients**, créer deux comptes CLIENT de recette. Créer un profil public avec une mesure de type **NUMBER**, une clé `temp` et un libellé **Température**. Créer une deuxième version.
2. Se connecter avec le premier CLIENT. Dans **Mes équipements**, choisir **Ajouter un équipement**. Renseigner le nom, sélectionner la version 2, choisir MQTT, puis saisir un maintien de connexion entre 15 et 120 secondes. Enregistrer et copier le secret dans le cadre du test.
3. Ouvrir le détail et vérifier **En attente** et **Jamais connecté**. Recharger pour vérifier que le secret d’émission n’est plus affiché. Renouveler les identifiants pour recevoir un nouveau secret.
4. Rechercher l’équipement par nom, protocole et statut. Modifier le nom et le délai. Depuis le deuxième compte CLIENT, vérifier que l’équipement est absent de la liste et que l’accès direct à son UUID échoue.
5. Archiver l’équipement depuis son compte propriétaire. Cocher **Inclure les archives** pour le retrouver. Depuis l’ADMIN, vérifier l’inventaire avec la même option. Modifier temporairement l’activation d’un protocole dans le catalogue de test, vérifier le refus côté CLIENT, puis restaurer l’état initial.
6. Consulter **Supervision technique** en ADMIN et télécharger le contrat OpenAPI. Il décrit les routes publiques authentifiées du Sprint 2. Les routes de service se vérifient sur le réseau Docker selon la matrice ci-dessous.

## Matrice des exigences

| Exigence | Vérification |
|---|---|
| Enregistrement et statut initial, propriétaire depuis la session, catalogue privé/public | `test_registration_scope_filters_and_initializer` et parcours 1 à 3. |
| Profil archivé, protocole désactivé, validation des options | `test_archived_and_disabled_choices_and_schema_validation`, parcours 2 et 5. |
| Isolation, UUID tiers, rôles et inventaire expurgé | `test_registration_scope_filters_and_initializer`, parcours 4 et 5. |
| Secret à affichage unique, rotation, archivage et révocation | `test_service_boundary_rotation_and_archive`, `test_simultaneous_device_rotations_leave_only_one_valid_secret` sur PostgreSQL et parcours 3 à 5. |
| États et activité authentifiée | `test_status_uses_authenticated_observation_and_timeout`. |
| Suspension du propriétaire | `test_suspension_blocks_device_credential_and_client_session`. |
| Catalogue installé et état dégradé | `test_gateway_catalog_installed_and_public_availability`, `test_private_catalog_reports_only_registered_adapter_health`, recette Compose. |
| Outbox, corrélation et reprise idempotente | `test_outbox_retry_reuses_deduplication_key`, `test_service_boundary_rotation_and_archive`, recette Redis Streams sur Docker. |
| Migration et persistance PostgreSQL | `alembic upgrade head`, `alembic check`, retour à `0002_identity_profiles` et nouvelle montée sur une base jetable. Tests Core avec `WE_CONNECT_TEST_DATABASE_URL`. |
| Routes internes privées, supervision et compatibilité des sprints précédents | Suites Pytest Core et Gateway, build Angular, tests Chromium et recette Nginx/Mosquitto/Mailpit. |

Pour une base vide, `alembic upgrade head` applique toute la chaîne. Le retour arrière du Sprint 2 supprime ses cinq tables et se teste sur une base jetable.

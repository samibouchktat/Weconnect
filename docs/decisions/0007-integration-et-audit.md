# ADR 0007 — Intégration des démonstrations et audit

Les trois scénarios utilisent les mêmes clients HTTP et MQTT que les simulateurs unitaires. Les valeurs et profils synthétiques résident dans `simulators/scenarios.py`. La maison relit l’état local de la prise après application et acquittement de la commande. Les secrets des équipements sont saisis dans l’invite masquée du simulateur. Le simulateur réutilise le fichier SQLite de l’actionneur et son registre des commandes traitées par UUID.

Le journal global et les compteurs de livraison reposent sur les tables déjà alimentées par le Core. L’API ADMIN projette des métadonnées d’audit et agrège les livraisons par canal et par statut. La période de livraison est calculée sur la date de dernière mise à jour. La réponse du serveur SMTP positive apparaît comme « Acceptée ». Les flux client et les messages d’origine conservent leurs permissions.

La sonde d’intégration est une distribution Python de recette. Son point d’entrée `weconnect.protocols` est découvert par le Gateway existant. Elle expose son schéma et son état de démarrage. L’image de recette l’installe via un fichier Compose additionnel. Les images WEConnect habituelles construisent le Gateway standard avec les plugins MQTT et HTTP.

Le consommateur de règles acquitte les événements après le traitement selon la politique existante. Après cinq livraisons infructueuses, une entrée en reprise va dans `core.rules.dead` avec sa référence Redis et le motif. La vérification du rejeu utilise l’identifiant d’événement déjà enregistré et la pile de recette.

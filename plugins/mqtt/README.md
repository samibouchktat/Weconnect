# Adaptateur MQTT

Le Gateway découvre `weconnect-mqtt` par l’entry point `mqtt`. Paho souscrit à `weconnect/devices/+/telemetry` avec QoS 1 et une session persistante. L’adaptateur normalise les mesures, vérifie l’équipement dans le Core et place le lot dans Redis Streams avant d’acquitter un message reçu en QoS 1.

Sur le port local `11883`, l’équipement utilise son identifiant d’émission comme nom d’utilisateur et ID client et son secret comme mot de passe. Le sujet est `weconnect/devices/<uuid>/telemetry`. Mosquitto refuse les sujets étrangers et les messages retenus. Les commandes sont prévues dans le sprint suivant. [Guide de recette](../../docs/recipes/sprint-3.md)

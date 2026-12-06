"""Registration schemas for transports not yet shipped as adapters."""

PLANNED_PROTOCOLS = (
    {
        "id": "mqtt",
        "name": "MQTT",
        "version": None,
        "configuration_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "qos": {
                    "title": "Qualité de service",
                    "type": "integer",
                    "enum": [0, 1],
                    "default": 1,
                },
                "keep_alive_seconds": {
                    "title": "Maintien de connexion (s)",
                    "type": "integer",
                    "minimum": 15,
                    "maximum": 120,
                    "default": 60,
                },
            },
        },
        "capabilities": ["telemetry", "commands"],
        "enabled": True,
    },
    {
        "id": "http",
        "name": "HTTP",
        "version": None,
        "configuration_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "poll_interval_seconds": {
                    "title": "Intervalle de lecture (s)",
                    "type": "integer",
                    "minimum": 2,
                    "maximum": 60,
                    "default": 10,
                },
            },
        },
        "capabilities": ["telemetry", "commands"],
        "enabled": True,
    },
)

"""Profils et mesures synthétiques des trois scénarios WEConnect."""

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import JsonValue

Values = dict[str, JsonValue]
POWER = {
    "key": "set_power",
    "label": "Régler la marche",
    "parameters": [{"key": "enabled", "label": "Marche", "data_type": "BOOLEAN"}],
}


def agriculture(index: int, _state: bool = False) -> Values:
    humidity = (55, 42, 31, 18, 18, 20, 42, 55)
    return {
        "humidite_sol": humidity[index % len(humidity)],
        "temperature_air": round(24 + (index % len(humidity)) * 0.3, 1),
    }


def home(index: int, state: bool = False) -> Values:
    return {
        "etat_prise": state,
        "puissance": round(34.5 + index % 5 * 0.7, 1) if state else 0,
    }


def tracking(index: int, _state: bool = False) -> Values:
    speed = (0, 38, 65, 91, 119, 120, 120, 92)
    route = index % 60
    return {
        "contact": speed[index % len(speed)] > 0,
        "vitesse": speed[index % len(speed)],
        "position": {
            "lat": round(33.5731 + route * 0.0006, 6),
            "lon": round(-7.5898 - route * 0.0005, 6),
        },
    }


@dataclass(frozen=True)
class Scenario:
    protocol: str
    profile: Values
    sample: Callable[[int, bool], Values]


SCENARIOS = {
    "agriculture": Scenario(
        protocol="mqtt",
        profile={
            "name": "Démo agriculture · serre",
            "visibility": "PRIVATE",
            "telemetry": [
                {
                    "key": "humidite_sol",
                    "label": "Humidité du sol",
                    "unit": "%",
                    "data_type": "NUMBER",
                    "constraints": {"minimum": 0, "maximum": 100},
                },
                {
                    "key": "temperature_air",
                    "label": "Température de l’air",
                    "unit": "°C",
                    "data_type": "NUMBER",
                    "constraints": {"minimum": -10, "maximum": 55},
                },
            ],
        },
        sample=agriculture,
    ),
    "maison": Scenario(
        protocol="http",
        profile={
            "name": "Démo maison · prise connectée",
            "visibility": "PRIVATE",
            "telemetry": [
                {"key": "etat_prise", "label": "État de la prise", "data_type": "BOOLEAN"},
                {
                    "key": "puissance",
                    "label": "Puissance",
                    "unit": "W",
                    "data_type": "NUMBER",
                    "constraints": {"minimum": 0, "maximum": 2500},
                },
            ],
            "commands": [POWER],
        },
        sample=home,
    ),
    "tracking": Scenario(
        protocol="mqtt",
        profile={
            "name": "Démo tracking · véhicule",
            "visibility": "PRIVATE",
            "telemetry": [
                {
                    "key": "vitesse",
                    "label": "Vitesse",
                    "unit": "km/h",
                    "data_type": "NUMBER",
                    "constraints": {"minimum": 0, "maximum": 180},
                },
                {"key": "contact", "label": "Contact moteur", "data_type": "BOOLEAN"},
                {"key": "position", "label": "Position GPS", "data_type": "LOCATION"},
            ],
        },
        sample=tracking,
    ),
}

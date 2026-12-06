from math import isfinite
from re import sub

from pydantic import JsonValue

SECRET_FIELDS = {"secret", "password", "token", "apikey", "credential", "privatekey"}
SCALARS = {"string", "integer", "number", "boolean"}
COMMON = {"type", "title", "description", "enum", "default"}
RULES = {
    "string": {"minLength", "maxLength"},
    "integer": {"minimum", "maximum"},
    "number": {"minimum", "maximum"},
    "boolean": set(),
}


def has_type(value: JsonValue, kind: str) -> bool:
    if kind == "number":
        return type(value) in (int, float) and (not isinstance(value, float) or isfinite(value))
    return type(value) is {"integer": int, "string": str, "boolean": bool}[kind]


def property_rules(schema: dict) -> tuple[dict, list[str]]:
    properties = schema.get("properties", {})
    required = schema.get("required", [])
    if (
        schema.get("type") != "object"
        or schema.get("additionalProperties", False) is not False
        or schema.keys()
        - {"type", "properties", "required", "additionalProperties", "title", "description"}
        or not isinstance(properties, dict)
        or len(properties) > 40
        or not isinstance(required, list)
        or any(not isinstance(key, str) or key not in properties for key in required)
        or len(set(required)) != len(required)
    ):
        raise ValueError("Schéma objet de protocole non pris en charge.")

    for key, rule in properties.items():
        if not key or len(key) > 64 or not isinstance(rule, dict):
            raise ValueError("Champ de protocole non pris en charge.")
        normalized_key = sub(r"[^a-z0-9]", "", key.lower())
        if any(marker in normalized_key for marker in SECRET_FIELDS):
            raise ValueError("Le schéma doit séparer la configuration des secrets.")
        kind = rule.get("type")
        if not isinstance(kind, str) or kind not in SCALARS or rule.keys() - COMMON - RULES[kind]:
            raise ValueError(f"Type ou contrainte non pris en charge pour {key}.")
        if any(
            name in rule and not isinstance(rule[name], str) for name in ("title", "description")
        ):
            raise ValueError(f"Libellé non valide pour {key}.")
        for low, high, bound_type in (
            ("minLength", "maxLength", "integer"),
            ("minimum", "maximum", "number"),
        ):
            if any(name in rule and not has_type(rule[name], bound_type) for name in (low, high)):
                raise ValueError(f"Borne non valide pour {key}.")
            if low in rule and high in rule and rule[low] > rule[high]:
                raise ValueError(f"Bornes inversées pour {key}.")
        if any(not 0 <= rule.get(name, 0) <= 4096 for name in ("minLength", "maxLength")):
            raise ValueError(f"Longueur non valide pour {key}.")
        if "enum" in rule and (
            not isinstance(rule["enum"], list)
            or not 1 <= len(rule["enum"]) <= 40
            or any(not has_type(value, kind) for value in rule["enum"])
        ):
            raise ValueError(f"Liste de valeurs non valide pour {key}.")
        if "default" in rule:
            validate_field(key, rule["default"], rule)
    return properties, required


def validate_field(key: str, value: JsonValue, rule: dict) -> None:
    if not has_type(value, rule["type"]):
        raise ValueError(f"Type invalide pour {key}.")
    if "enum" in rule and value not in rule["enum"]:
        raise ValueError(f"Valeur non autorisée pour {key}.")
    if isinstance(value, str):
        if not rule.get("minLength", 0) <= len(value) <= min(4096, rule.get("maxLength", 4096)):
            raise ValueError(f"Longueur invalide pour {key}.")
    elif not isinstance(value, bool):
        if "minimum" in rule and value < rule["minimum"]:
            raise ValueError(f"Valeur sous le minimum pour {key}.")
        if "maximum" in rule and value > rule["maximum"]:
            raise ValueError(f"Valeur au-dessus du maximum pour {key}.")


def validate_configuration(config: dict[str, JsonValue], schema: dict) -> dict[str, JsonValue]:
    properties, required = property_rules(schema)
    if set(config) - properties.keys():
        raise ValueError("La configuration contient des champs inconnus.")
    result = {}
    for key, rule in properties.items():
        if key in config:
            validate_field(key, config[key], rule)
            result[key] = config[key]
        elif "default" in rule:
            result[key] = rule["default"]
        elif key in required:
            raise ValueError(f"Le champ {key} est obligatoire.")
    return result

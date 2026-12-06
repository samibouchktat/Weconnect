from math import isfinite

from pydantic import JsonValue, ValidationError

from app.modules.device_profiles.models import TelemetryDefinition
from app.modules.devices.schemas import Location


def valid_value(value: JsonValue, definition: TelemetryDefinition) -> bool:
    constraints = definition.constraints
    if definition.data_type in {"INTEGER", "NUMBER"}:
        if type(value) not in (int, float):
            return False
        if isinstance(value, float) and (not isfinite(value) or definition.data_type == "INTEGER"):
            return False
        if isinstance(value, int) and abs(value) > 2**53 - 1:
            return False
        minimum, maximum = constraints.get("minimum"), constraints.get("maximum")
        return (minimum is None or value >= minimum) and (maximum is None or value <= maximum)
    if definition.data_type == "BOOLEAN":
        return isinstance(value, bool)
    if definition.data_type == "STRING":
        if not isinstance(value, str) or "\x00" in value or len(value) > 1024:
            return False
        minimum, maximum = constraints.get("min_length"), constraints.get("max_length")
        choices = constraints.get("choices")
        return (
            (minimum is None or len(value) >= minimum)
            and (maximum is None or len(value) <= maximum)
            and (not choices or value in choices)
        )
    if definition.data_type == "LOCATION":
        try:
            Location.model_validate(value)
        except ValidationError:
            return False
        return True
    return False

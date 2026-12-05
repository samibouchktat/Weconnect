from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
    model_validator,
)

from app.modules.device_profiles.models import DataType, Visibility
from app.modules.users.schemas import InputModel

Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]

TYPES = {
    DataType.NUMBER: "number",
    DataType.INTEGER: "integer",
    DataType.BOOLEAN: "boolean",
    DataType.STRING: "string",
    DataType.LOCATION: "object",
}


class ValueConstraints(InputModel):
    minimum: Number | None = None
    maximum: Number | None = None
    min_length: int | None = Field(default=None, ge=0, le=1024, strict=True)
    max_length: int | None = Field(default=None, ge=0, le=1024, strict=True)
    choices: list[Annotated[str, Field(max_length=128)]] = Field(
        default_factory=list, max_length=30
    )

    @model_validator(mode="after")
    def validate_bounds(self) -> "ValueConstraints":
        for low, high in ((self.minimum, self.maximum), (self.min_length, self.max_length)):
            if low is not None and high is not None and low > high:
                raise ValueError("La borne minimale dépasse la borne maximale.")
        if len(set(self.choices)) != len(self.choices):
            raise ValueError("Les choix doivent être uniques.")
        if any(
            (self.min_length is not None and len(value) < self.min_length)
            or (self.max_length is not None and len(value) > self.max_length)
            for value in self.choices
        ):
            raise ValueError("Chaque choix doit respecter les longueurs configurées.")
        return self


class TypedValue(InputModel):
    data_type: DataType
    constraints: ValueConstraints = Field(default_factory=ValueConstraints)

    @model_validator(mode="after")
    def validate_type_constraints(self) -> "TypedValue":
        rules = self.constraints
        numeric_bounds = (rules.minimum, rules.maximum)
        if any(bound is not None for bound in numeric_bounds):
            if self.data_type not in {DataType.NUMBER, DataType.INTEGER}:
                raise ValueError("Les bornes numériques exigent un type NUMBER ou INTEGER.")
            if self.data_type == DataType.INTEGER and any(
                bound is not None and not bound.is_integer() for bound in numeric_bounds
            ):
                raise ValueError("Les bornes INTEGER doivent être entières.")
        if self.data_type != DataType.STRING and (
            rules.min_length is not None or rules.max_length is not None or rules.choices
        ):
            raise ValueError("Les longueurs et les choix exigent un type STRING.")
        return self

    def value_schema(self) -> dict[str, Any]:
        schema: dict[str, Any] = {"type": TYPES[self.data_type]}
        if self.data_type == DataType.LOCATION:
            schema.update(
                properties={
                    "lat": {"type": "number", "minimum": -90, "maximum": 90},
                    "lon": {"type": "number", "minimum": -180, "maximum": 180},
                },
                required=["lat", "lon"],
                additionalProperties=False,
            )
        rules = self.constraints
        for key, value in (
            ("minimum", rules.minimum),
            ("maximum", rules.maximum),
            ("minLength", rules.min_length),
            ("maxLength", rules.max_length),
        ):
            if value is not None:
                schema[key] = value
        if rules.choices:
            schema["enum"] = rules.choices
        return schema


class TelemetryInput(TypedValue):
    key: Key
    label: Label
    unit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)] | None = None


class ParameterInput(TypedValue):
    key: Key
    label: Label
    required: bool = True


def ensure_unique_keys(values: list) -> None:
    if len({item.key for item in values}) != len(values):
        raise ValueError("Les clés de définition doivent être uniques.")


class CommandInput(InputModel):
    key: Key
    label: Label
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    parameters: list[ParameterInput] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def unique_parameters(self) -> "CommandInput":
        ensure_unique_keys(self.parameters)
        return self


class ProfileRevision(InputModel):
    name: Label
    description: Description = ""
    telemetry: list[TelemetryInput] = Field(default_factory=list, max_length=40)
    commands: list[CommandInput] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def validate_capabilities(self) -> "ProfileRevision":
        if not (self.telemetry or self.commands):
            raise ValueError("Ajoutez au moins une mesure ou une commande.")
        ensure_unique_keys(self.telemetry)
        ensure_unique_keys(self.commands)
        return self


class ProfileCreate(ProfileRevision):
    visibility: Visibility


class ProfilePatch(InputModel):
    name: Label | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def reject_null_fields(self) -> "ProfilePatch":
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Les champs modifiés ne peuvent pas être nuls.")
        return self


class TelemetryView(TelemetryInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID

    @computed_field
    @property
    def value_json_schema(self) -> dict[str, Any]:
        return self.value_schema()


class CommandView(CommandInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID

    @computed_field
    @property
    def parameter_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                parameter.key: {"title": parameter.label, **parameter.value_schema()}
                for parameter in self.parameters
            },
            "required": [parameter.key for parameter in self.parameters if parameter.required],
            "additionalProperties": False,
        }


class ProfileView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    family_id: UUID
    owner_id: UUID | None
    created_by: UUID
    version: int
    visibility: Visibility
    name: str
    description: str
    archived_at: datetime | None
    created_at: datetime
    telemetry: list[TelemetryView]
    commands: list[CommandView]

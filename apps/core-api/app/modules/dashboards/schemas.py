from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue, StringConstraints, model_validator

from app.modules.device_profiles.schemas import CommandView, Key, TelemetryView
from app.modules.users.schemas import InputModel, Name

WidgetKind = Literal["KPI", "GAUGE", "LINE", "MAP", "STATUS", "SWITCH", "BUTTON", "SLIDER"]
BindingKind = Literal["TELEMETRY", "COMMAND", "DEVICE_STATUS"]
FiniteNumber = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-1e9, le=1e9)]


class Layout(InputModel):
    x: int = Field(strict=True, ge=0, le=10)
    y: int = Field(strict=True, ge=0, le=70)
    width: int = Field(strict=True, ge=2, le=12)
    height: int = Field(strict=True, ge=2, le=12)

    @model_validator(mode="after")
    def within_grid(self) -> "Layout":
        if self.x + self.width > 12 or self.y + self.height > 72:
            raise ValueError("Un widget dépasse les limites de la grille.")
        return self


class WidgetOptions(InputModel):
    minimum: FiniteNumber | None = None
    maximum: FiniteNumber | None = None

    @model_validator(mode="after")
    def bounds(self) -> "WidgetOptions":
        if (self.minimum is None) != (self.maximum is None):
            raise ValueError("Renseignez les deux bornes.")
        if self.minimum is not None and self.maximum is not None and self.minimum >= self.maximum:
            raise ValueError("Le maximum doit dépasser le minimum.")
        return self


class Binding(InputModel):
    kind: BindingKind
    device_id: UUID
    definition_id: UUID | None = None
    parameter_key: Key | None = None
    parameters: dict[Key, JsonValue] = Field(default_factory=dict, max_length=20)

    @model_validator(mode="after")
    def source(self) -> "Binding":
        if (self.kind == "DEVICE_STATUS") != (self.definition_id is None):
            raise ValueError("La référence de définition ne correspond pas à la liaison.")
        if self.kind != "COMMAND" and (self.parameter_key is not None or self.parameters):
            raise ValueError("Les paramètres sont réservés aux commandes.")
        return self


class WidgetDraft(InputModel):
    id: UUID
    kind: WidgetKind
    title: Name
    layout: Layout
    options: WidgetOptions = Field(default_factory=WidgetOptions)
    bindings: list[Binding] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def compatible_shape(self) -> "WidgetDraft":
        kinds = [binding.kind for binding in self.bindings]
        match self.kind:
            case "KPI" | "GAUGE" | "MAP":
                valid = kinds == ["TELEMETRY"]
            case "LINE":
                valid = all(kind == "TELEMETRY" for kind in kinds)
            case "STATUS":
                valid = kinds == ["DEVICE_STATUS"]
            case "SWITCH":
                valid = kinds in (["COMMAND"], ["COMMAND", "TELEMETRY"])
            case _:
                valid = kinds == ["COMMAND"]
        if not valid:
            raise ValueError("Liaison incompatible avec ce type de widget.")
        identities = {(item.device_id, item.kind, item.definition_id) for item in self.bindings}
        if len(identities) != len(self.bindings):
            raise ValueError("Les liaisons d’un widget doivent être distinctes.")
        if self.kind in {"GAUGE", "SLIDER"} and self.options.minimum is None:
            raise ValueError("Renseignez les bornes du widget.")
        if self.kind not in {"GAUGE", "SLIDER"} and self.options.minimum is not None:
            raise ValueError("Ce widget n’utilise pas de bornes.")
        return self


class DashboardDraft(InputModel):
    name: Name
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    widgets: list[WidgetDraft] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def grid(self) -> "DashboardDraft":
        ids = set()
        occupied = set()
        for widget in self.widgets:
            if widget.id in ids:
                raise ValueError("Deux widgets ont le même identifiant.")
            ids.add(widget.id)
            layout = widget.layout
            cells = {
                (x, y)
                for x in range(layout.x, layout.x + layout.width)
                for y in range(layout.y, layout.y + layout.height)
            }
            if occupied.intersection(cells):
                raise ValueError("Deux widgets se chevauchent.")
            occupied.update(cells)
        return self


class DashboardReplace(DashboardDraft):
    revision: int = Field(strict=True, ge=1)


class DashboardSummary(BaseModel):
    id: UUID
    name: str
    description: str
    revision: int
    updated_at: datetime
    widget_count: int


class DashboardView(DashboardSummary):
    widgets: list[WidgetDraft]


class Source(BaseModel):
    id: UUID
    name: str
    archived: bool
    telemetry: list[TelemetryView]
    commands: list[CommandView]


class Point(BaseModel):
    measured_at: datetime
    value: JsonValue


class BindingData(BaseModel):
    available: bool
    device_name: str | None = None
    label: str | None = None
    unit: str | None = None
    status: str | None = None
    points: list[Point] = Field(default_factory=list)
    command_status: str | None = None
    increment: int | None = None


class WidgetData(BaseModel):
    id: UUID
    bindings: list[BindingData]


class WidgetAction(InputModel):
    revision: int = Field(strict=True, ge=1)
    request_id: UUID
    value: JsonValue = None

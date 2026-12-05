from enum import StrEnum

from pydantic import BaseModel, Field


class Check(StrEnum):
    UP = "up"
    DOWN = "down"


class HealthReport(BaseModel):
    service: str
    status: Check
    checks: dict[str, Check] = Field(default_factory=dict)

    @classmethod
    def from_checks(cls, service: str, checks: dict[str, Check]) -> "HealthReport":
        return cls(
            service=service,
            status=Check.DOWN if Check.DOWN in checks.values() else Check.UP,
            checks=checks,
        )

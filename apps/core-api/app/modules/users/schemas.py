from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)

from app.modules.users.models import AccountStatus, Role

Email = Annotated[EmailStr, AfterValidator(lambda email: email.casefold())]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
NewPassword = Annotated[SecretStr, Field(min_length=12, max_length=128)]
CurrentPassword = Annotated[SecretStr, Field(min_length=1, max_length=128)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: Email
    email_verified: bool
    first_name: str
    last_name: str
    role: Role
    status: AccountStatus
    created_at: datetime


class ClientCreate(InputModel):
    email: Email
    first_name: Name
    last_name: Name
    password: NewPassword
    email_verified: bool = Field(default=False, strict=True)


class UserPatch(InputModel):
    email: Email | None = None
    first_name: Name | None = None
    last_name: Name | None = None

    @model_validator(mode="after")
    def reject_null_fields(self) -> "UserPatch":
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Les champs modifiés ne peuvent pas être nuls.")
        return self


class ClientPatch(UserPatch):
    status: AccountStatus | None = None
    email_verified: bool | None = Field(default=None, strict=True)


class OwnProfilePatch(UserPatch):
    current_password: CurrentPassword | None = None

    @model_validator(mode="after")
    def require_confirmation_for_email(self) -> "OwnProfilePatch":
        if self.email is not None and self.current_password is None:
            raise ValueError("Le mot de passe actuel est requis pour modifier l’adresse e-mail.")
        return self

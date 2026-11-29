from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints

from domain.roles import Role
from schemas.common import Name, PartialUpdate

Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]


class UserCreate(BaseModel):
    name: Name
    email: EmailStr
    password: Password


class UserUpdate(PartialUpdate):
    name: Name | None = None
    email: EmailStr | None = None
    password: Password | None = None


class RoleUpdate(BaseModel):
    # usa o enum do domínio, qualquer outro valor dá 422
    role: Role


class UserOut(BaseModel):
    # monta a partir do User que os services devolvem
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    created_at: datetime

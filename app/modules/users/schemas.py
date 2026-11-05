import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.companies.schemas import CompanyResponse


class UserBase(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr = Field(max_length=200)


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)
    company_id: uuid.UUID | None = None


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = Field(default=None, max_length=200)
    company_id: uuid.UUID | None = None


class UserPasswordUpdate(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserResponse(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID | None = None


class UserWithCompanyResponse(UserResponse):
    company: CompanyResponse | None = None

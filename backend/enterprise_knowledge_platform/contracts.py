from pydantic import BaseModel, Field


class DomainCapability(BaseModel):
    domain: str
    stage: str = Field(default="foundation")
    status: str = Field(default="planned")
    summary: str

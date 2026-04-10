from pydantic import BaseModel


class SessionStateResponse(BaseModel):
    cwd: str


class SessionResetResponse(BaseModel):
    cwd: str
    reset: bool

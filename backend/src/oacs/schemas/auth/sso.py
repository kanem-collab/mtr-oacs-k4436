from pydantic import BaseModel


class SsoOut(BaseModel):
    enabled: bool
    # What to call it on the sign-in button.
    name: str

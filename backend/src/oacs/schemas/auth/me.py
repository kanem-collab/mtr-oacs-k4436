import uuid
from datetime import datetime

from pydantic import BaseModel

from oacs.services.auth.sessions import AuthContext, ends_at
from oacs.settings import Settings


class RoleOut(BaseModel):
    code: str
    name: str


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    email: str | None
    must_change_password: bool


class SessionOut(BaseModel):
    # When the session ends if the user does nothing more (idle or maximum, whichever first).
    # The MMI counts down to this and warns before it.
    ends_at: datetime
    # When it ends regardless of activity.
    expires_at: datetime
    idle_timeout_seconds: int


class MeResponse(BaseModel):
    user: UserOut
    session: SessionOut
    roles: list[RoleOut]
    # What the MMI may show. The server checks each request itself, whatever is shown.
    permissions: list[str]
    # Codes of the lines the user covers: what the MMI's line filters start with. Empty means all.
    lines: list[str]

    @classmethod
    def build(cls, context: AuthContext, settings: Settings, lines: list[str]) -> "MeResponse":
        user, session = context.user, context.session
        return cls(
            user=UserOut(
                id=user.id,
                username=user.username,
                display_name=user.display_name,
                email=user.email,
                must_change_password=context.must_change_password,
            ),
            session=SessionOut(
                ends_at=ends_at(session, settings),
                expires_at=session.expires_at,
                idle_timeout_seconds=int(settings.session_idle_timeout.total_seconds()),
            ),
            roles=[RoleOut(code=code, name=name) for code, name in context.roles.items()],
            permissions=sorted(context.permissions),
            lines=lines,
        )

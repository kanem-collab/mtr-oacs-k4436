"""Who is on the other end of a request, as recorded on sessions and in the sign-in log."""

from dataclasses import dataclass
from ipaddress import ip_address

from oacs.models.auth._common import USER_AGENT_MAX, IPAddress


@dataclass(frozen=True, slots=True)
class ClientInfo:
    ip: IPAddress | None = None
    user_agent: str | None = None

    @classmethod
    def from_values(cls, ip: str | None, user_agent: str | None) -> "ClientInfo":
        """Build from raw request values: drop an unparsable address, cut a long user agent."""
        parsed: IPAddress | None
        try:
            parsed = ip_address(ip) if ip else None
        except ValueError:
            parsed = None
        return cls(ip=parsed, user_agent=user_agent[:USER_AGENT_MAX] if user_agent else None)

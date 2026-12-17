"""Column types and limits shared by more than one auth model."""

from ipaddress import IPv4Address, IPv6Address

IPAddress = IPv4Address | IPv6Address

USER_AGENT_MAX = 512


def sql_in(column: str, values: tuple[str, ...]) -> str:
    """SQL for a CHECK that ``column`` holds one of ``values`` (trusted constants only)."""
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"

"""Column types and limits shared by more than one auth model."""

from ipaddress import IPv4Address, IPv6Address

IPAddress = IPv4Address | IPv6Address

USER_AGENT_MAX = 512

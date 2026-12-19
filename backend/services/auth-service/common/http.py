import ipaddress


def client_ip(request) -> str | None:
    # Gateway-forwarded client IPs are adopted once trusted-proxy handling lands (slice 7).
    return request.META.get("REMOTE_ADDR") or None


def user_agent(request) -> str:
    return request.META.get("HTTP_USER_AGENT", "")[:300]


def ip_prefix(ip: str | None) -> str | None:
    """Coarse network for display: IPv4 /24, IPv6 /48."""
    if not ip:
        return None
    addr = ipaddress.ip_address(ip)
    prefix = 24 if addr.version == 4 else 48
    return str(ipaddress.ip_network(f"{ip}/{prefix}", strict=False))

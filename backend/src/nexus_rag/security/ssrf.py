"""Guards outbound requests to user-supplied provider URLs against SSRF."""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

from nexus_rag.errors import ValidationFailedError


async def assert_safe_url(url: str, private_allowlist: list[str]) -> None:
    """Reject URLs that reach internal addresses unless host:port is allow-listed.

    Runs when a configuration is saved and again before each call, because DNS answers
    change. A small window remains between this lookup and the client's own; operators who
    need a hard guarantee should also restrict egress at the network layer.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValidationFailedError("Base URL must be an absolute http(s) URL")
    if parts.username or parts.password:
        raise ValidationFailedError("Base URL must not contain credentials")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as exc:
        raise ValidationFailedError("Base URL has an invalid port") from exc

    if f"{parts.hostname}:{port}" in private_allowlist:
        return
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(
            parts.hostname, port, type=socket.SOCK_STREAM
        )
    except (OSError, UnicodeError) as exc:
        raise ValidationFailedError("Base URL host could not be resolved") from exc
    for info in infos:
        address = ipaddress.ip_address(str(info[4][0]).split("%")[0])
        mapped = getattr(address, "ipv4_mapped", None)
        target = mapped or address
        if not target.is_global or target.is_multicast:
            raise ValidationFailedError(
                "Base URL points to a private address. An administrator can allow it with "
                "NEXUS_LLM_PRIVATE_HOSTS"
            )

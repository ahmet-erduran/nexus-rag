"""Creates .env from .env.example with fresh random secrets. Needs only Python 3."""

import base64
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    target = ROOT / ".env"
    if target.exists():
        # Replacing the encryption key would make stored provider keys unreadable.
        sys.exit(".env already exists and was not changed.")
    values = {
        "POSTGRES_PASSWORD": secrets.token_hex(24),
        "REDIS_PASSWORD": secrets.token_hex(24),
        "QDRANT_API_KEY": secrets.token_hex(24),
        "NEXUS_SECRET_KEY": secrets.token_hex(32),
        # Fernet keys are 32 random bytes in URL-safe base64.
        "NEXUS_ENCRYPTION_KEYS": base64.urlsafe_b64encode(os.urandom(32)).decode(),
    }
    lines = []
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        name = line.partition("=")[0]
        lines.append(f"{name}={values[name]}" if name in values else line)
    # Readable only by the owner from the moment it exists (on POSIX systems).
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")
    print("Created .env with new secrets. Keep a backup of NEXUS_ENCRYPTION_KEYS.")


if __name__ == "__main__":
    main()

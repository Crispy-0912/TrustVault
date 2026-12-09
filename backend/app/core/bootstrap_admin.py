"""One-time CLI command to bootstrap an initial TrustVault administrator from environment variables."""

import sys
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.services.auth_service import ensure_bootstrap_admin


def main() -> int:
    settings = get_settings()
    if not settings.BOOTSTRAP_ADMIN_EMAIL or not settings.BOOTSTRAP_ADMIN_PASSWORD:
        print("Error: BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD must be set.", file=sys.stderr)
        return 1

    db = SessionLocal()
    try:
        admin = ensure_bootstrap_admin(db, settings)
        if admin is None:
            print("Admin bootstrap skipped.", file=sys.stderr)
            return 1
        print(f"Administrator account ready: {admin.email} (id={admin.id})")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())

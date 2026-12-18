import getpass
import os
from typing import Optional

from app.core.security import hash_password
from app.database.database import SessionLocal, init_db
from app.models.db_models import User


def bootstrap_first_admin(
    email: Optional[str] = None,
    password: Optional[str] = None,
    name: Optional[str] = None,
) -> bool:
    """Create the first PLATFORM_ADMIN only if no administrator exists."""
    init_db()
    db = SessionLocal()
    try:
        existing_admin = (
            db.query(User)
            .filter(User.role.in_(["PLATFORM_ADMIN", "ORG_ADMIN"]))
            .first()
        )
        if existing_admin:
            print("Administrator already exists. Bootstrap skipped.")
            return False

        admin_email = (email or os.getenv("EVALUI_ADMIN_EMAIL") or input("Admin email: ")).strip().lower()
        admin_password = password or os.getenv("EVALUI_ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
        admin_name = (name or os.getenv("EVALUI_ADMIN_NAME") or "Platform Administrator").strip()

        if not admin_email or "@" not in admin_email:
            raise ValueError("Valid admin email is required.")
        if not admin_password or len(admin_password) < 8:
            raise ValueError("Admin password must be at least 8 characters.")

        admin = User(
            name=admin_name,
            email=admin_email,
            role="PLATFORM_ADMIN",
            hashed_password=hash_password(admin_password),
        )
        db.add(admin)
        db.commit()
        print(f"Created initial PLATFORM_ADMIN: {admin_email}")
        return True
    finally:
        db.close()


if __name__ == "__main__":
    bootstrap_first_admin()

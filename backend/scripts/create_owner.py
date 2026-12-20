"""Run once in an operator shell, after migrations."""
from getpass import getpass
from sqlalchemy import select
from app.api.v1.auth import provision_owner
from app.core.config import settings
from app.core.database import SessionLocal
from app.models import Organization
from app.schemas import RegisterRequest


def main():
    settings.validate_production()
    with SessionLocal() as db:
        if db.scalar(select(Organization.id).limit(1)):
            raise SystemExit("Use an empty database for initial owner provisioning.")
        email, name, org = input("Email: "), input("Name: "), input("Workspace: ")
        password = getpass("Password (16+ characters): ")
        if len(password) < 16 or password != getpass("Confirm password: "):
            raise SystemExit("Short or mismatched password")
        provision_owner(db, RegisterRequest(email=email, full_name=name, organization_name=org, password=password))
        print("Owner created. Sign in through the web app.")


if __name__ == "__main__":
    main()

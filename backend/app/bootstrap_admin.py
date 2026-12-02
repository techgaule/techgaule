import argparse
from getpass import getpass
import sys

from sqlalchemy.exc import SQLAlchemyError

from app.db import SessionLocal
from app.services.admin_bootstrap import AdminBootstrapError, bootstrap_first_admin


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Grant the initial platform administrator role to a verified account."
    )
    parser.add_argument("--email", required=True, help="Email of an active, verified account.")
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        parser.error("Administrator bootstrap requires an interactive terminal.")
    supplied_token = getpass("One-time administrator bootstrap token: ")

    try:
        with SessionLocal() as db:
            email = bootstrap_first_admin(
                db,
                email=args.email,
                supplied_token=supplied_token,
            )
    except AdminBootstrapError as exc:
        print(f"Administrator bootstrap failed: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print(
            "Administrator bootstrap failed due to a database error; inspect server logs.",
            file=sys.stderr,
        )
        return 1

    print(f"Initial platform administrator granted to {email}.")
    print("Remove ADMIN_BOOTSTRAP_TOKEN from the deployment environment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

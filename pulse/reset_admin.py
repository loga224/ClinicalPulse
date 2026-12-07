from getpass import getpass

from .security import reset_admin
from .store import initialize


def main():
    password = getpass("New ClinicalPulse admin password: ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords differ")
    initialize()
    try:
        reset_admin(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print("Administrator password updated. Existing admin sessions were revoked.")


if __name__ == "__main__":
    main()

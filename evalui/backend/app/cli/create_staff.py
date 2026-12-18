"""Create a staff account using a running local EvalUI API."""
from getpass import getpass

import httpx


def main():
    with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/", timeout=30) as client:
        response = client.post("auth/login", json={
            "email": input("Admin email: ").strip(),
            "password": getpass("Admin password: "),
        })
        response.raise_for_status()
        headers = {"X-CSRF-Token": client.cookies["evalui_csrf_token"]}
        response = client.post("auth/admin/create-user", headers=headers, json={
            "name": input("Staff name: ").strip(),
            "email": input("Staff email: ").strip(),
            "password": getpass("New staff password: "),
            "role": "STAFF",
        })
        response.raise_for_status()
        print("Staff account created.")


if __name__ == "__main__":
    main()

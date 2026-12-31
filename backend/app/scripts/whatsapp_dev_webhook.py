# ruff: noqa: T201  (a command-line script: print is its output)
"""Point the TEST WhatsApp Business Account's webhook locally
Usage (from the backend folder, with the backend and ngrok running):

    uv run python -m app.scripts.whatsapp_dev_webhook status
    uv run python -m app.scripts.whatsapp_dev_webhook point
    uv run python -m app.scripts.whatsapp_dev_webhook point --url https://your-domain.ngrok-free.app
    uv run python -m app.scripts.whatsapp_dev_webhook off

    status  shows which webhook URL the test account currently uses ()
    point   sends the test account's messages to your ngrok URL
            (read from ngrok's local API when --url is not given)
    off     takes this app off the test account, so test messages go nowhere.
            Not to production either: without an override they would go to
            the app's own webhook URL, which is production. 'point' turns it on again.

Values come from your local .env:
WHATSAPP_BUSINESS_ACCOUNT_ID (the TEST account), WHATSAPP_ACCESS_TOKEN, VERIFY_TOKEN.
"""

import argparse
import sys

import requests

from app.core.config import settings

GRAPH_API_URL = "https://graph.facebook.com/v25.0"
WEBHOOK_PATH = "/api/v1/whatsapp/webhook"
NGROK_LOCAL_API_URL = "http://127.0.0.1:4040/api/tunnels"

PRODUCTION_WABA_ID = "3066259643562956"


def check_settings_are_safe() -> None:
    if settings.ENVIRONMENT != "local":
        sys.exit(
            f"Refusing to run: ENVIRONMENT is '{settings.ENVIRONMENT}', not 'local'."
        )

    if not settings.WHATSAPP_BUSINESS_ACCOUNT_ID:
        sys.exit("WHATSAPP_BUSINESS_ACCOUNT_ID is not set in .env.")

    if settings.WHATSAPP_BUSINESS_ACCOUNT_ID == PRODUCTION_WABA_ID:
        sys.exit(
            "Refusing to run: WHATSAPP_BUSINESS_ACCOUNT_ID in .env is the PRODUCTION "
            "account. Put the Test WhatsApp Business Account ID in your local .env."
        )

    if not settings.WHATSAPP_ACCESS_TOKEN:
        sys.exit("WHATSAPP_ACCESS_TOKEN is not set in .env.")


def subscribed_apps_url() -> str:
    return f"{GRAPH_API_URL}/{settings.WHATSAPP_BUSINESS_ACCOUNT_ID}/subscribed_apps"


def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"}


def find_ngrok_url() -> str:
    """Ask the ngrok program running on this machine for its public https URL."""
    try:
        response = requests.get(NGROK_LOCAL_API_URL, timeout=5)
    except requests.ConnectionError:
        sys.exit("ngrok is not running. Start it, or pass --url.")

    for tunnel in response.json().get("tunnels", []):
        public_url = tunnel.get("public_url", "")
        if public_url.startswith("https://"):
            return public_url

    sys.exit("ngrok is running but has no https tunnel. Pass --url.")


def show_status() -> None:
    response = requests.get(subscribed_apps_url(), headers=auth_headers(), timeout=15)
    if response.status_code != 200:
        sys.exit(f"Meta returned {response.status_code}: {response.text}")

    subscribed_apps = response.json().get("data", [])
    if not subscribed_apps:
        print("No app is subscribed to the test account, so no messages are delivered.")
        print("Run 'point' to subscribe this app with your ngrok URL.")
        return

    for app in subscribed_apps:
        app_details = app.get("whatsapp_business_api_data", {})
        app_name = app_details.get("name", "unknown app")
        app_id = app_details.get("id", "unknown id")
        override_url = app.get("override_callback_uri")

        print(f"App: {app_name} ({app_id})")
        if override_url:
            print(f"  Messages go to the override URL: {override_url}")
        else:
            print(
                "  No override: messages go to the app's own webhook URL (production)."
            )


def point_to_local(url_from_argument: str | None) -> None:
    if not settings.VERIFY_TOKEN:
        sys.exit("VERIFY_TOKEN is not set in .env.")

    if url_from_argument:
        base_url = url_from_argument
    else:
        base_url = find_ngrok_url()

    callback_url = base_url.rstrip("/") + WEBHOOK_PATH
    print(f"Pointing the test account at {callback_url}")
    print("Meta checks the URL now, so the backend and ngrok must be running.")

    body = {
        "override_callback_uri": callback_url,
        "verify_token": settings.VERIFY_TOKEN,
    }
    response = requests.post(
        subscribed_apps_url(), headers=auth_headers(), json=body, timeout=30
    )
    if response.status_code != 200:
        sys.exit(f"Meta returned {response.status_code}: {response.text}")

    print("Done. Messages to the test number now come to your local backend.")


def turn_off() -> None:
    """Unsubscribe this app (the one the access token belongs to) from the test account."""
    response = requests.delete(
        subscribed_apps_url(), headers=auth_headers(), timeout=15
    )
    if response.status_code != 200:
        sys.exit(f"Meta returned {response.status_code}: {response.text}")

    print("Off. This app no longer receives the test number's messages.")
    print("Run 'point' to turn it on again.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["status", "point", "off"])
    parser.add_argument(
        "--url",
        help="Public base URL, e.g. https://your-domain.ngrok-free.app "
        "(default: read from ngrok)",
    )
    arguments = parser.parse_args()

    check_settings_are_safe()

    if arguments.command == "status":
        show_status()
    elif arguments.command == "point":
        point_to_local(arguments.url)
    elif arguments.command == "off":
        turn_off()


if __name__ == "__main__":
    main()

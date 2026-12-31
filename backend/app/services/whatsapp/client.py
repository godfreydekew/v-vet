import logging

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_whatsapp_message(phone: str, text: str) -> requests.Response:
    """Send a WhatsApp text message via the Meta Cloud API."""
    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WhatsApp configuration is missing in settings.")

    url = (
        f"https://graph.facebook.com/v25.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "text",
        "text": {"body": text},
    }
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    return requests.post(url, json=payload, headers=headers, timeout=15)


def send_whatsapp_image(
    phone: str, image_url: str, caption: str | None = None
) -> requests.Response:
    """Send an image via the Meta Cloud API"""
    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WhatsApp configuration is missing in settings.")

    url = (
        f"https://graph.facebook.com/v25.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    image_payload: dict = {"link": image_url}
    if caption:
        image_payload["caption"] = caption
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "image",
        "image": image_payload,
    }
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    return requests.post(url, json=payload, headers=headers, timeout=15)


def mark_whatsapp_message_as_read(message_id: str) -> requests.Response:
    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WhatsApp configuration is missing in settings.")

    url = (
        f"https://graph.facebook.com/v25.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
        "typing_indicator": {"type": "text"},
    }
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    return requests.post(url, json=payload, headers=headers, timeout=15)


def send_list_message(
    phone: str,
    body: str,
    button_label: str,
    sections: list[dict],
) -> requests.Response:
    """Send an interactive list (scrollable menu) via the Meta Cloud API."""
    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WhatsApp configuration is missing in settings.")

    url = (
        f"https://graph.facebook.com/v25.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": body},
            "action": {
                "button": button_label,
                "sections": sections,
            },
        },
    }
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    return requests.post(url, json=payload, headers=headers, timeout=15)


def send_reply_buttons(
    phone: str,
    body: str,
    buttons: list[dict],
) -> requests.Response:
    """Send up to 3 quick-reply buttons via the Meta Cloud API.

    Each button: {"id": "unique_id", "title": "Label"}
    """
    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WhatsApp configuration is missing in settings.")

    url = (
        f"https://graph.facebook.com/v25.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": b["id"], "title": b["title"]}}
                    for b in buttons
                ]
            },
        },
    }
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    return requests.post(url, json=payload, headers=headers, timeout=15)


def send_flow_message(
    phone: str,
    flow_id: str,
    flow_token: str,
    body: str,
    cta: str,
    screen: str = "MAIN",
) -> requests.Response:
    """Launch a WhatsApp Flow form for the user.

    flow_token is echoed back in the nfm_reply so the pipeline knows
    which form was submitted without needing server-side session state.
    """
    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WhatsApp configuration is missing in settings.")
    logger.info(f"[send_flow_message] Sending flow message to {body}")

    url_endpoint = (
        f"https://graph.facebook.com/v25.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "interactive",
        "interactive": {
            "type": "flow",
            "body": {"text": body},
            "action": {
                "name": "flow",
                "parameters": {
                    "flow_message_version": "3",
                    "mode": settings.WHATSAPP_FLOW_MODE,
                    "flow_token": flow_token,
                    "flow_id": flow_id,
                    "flow_cta": cta,
                    "flow_action": "navigate",
                    "flow_action_payload": {"screen": screen},
                },
            },
        },
    }
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    response = requests.post(url_endpoint, json=payload, headers=headers, timeout=15)
    if response.status_code != 200:
        logger.warning(
            "[WhatsApp] Flow message %s failed %s: %s",
            flow_id,
            response.status_code,
            response.text,
        )
    return response


def set_whatsapp_commands(commands: list[dict]) -> requests.Response:

    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WhatsApp configuration is missing in settings.")

    url = f"https://graph.facebook.com/v25.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/conversational_automation"
    payload = {"commands": commands}
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    return requests.post(url, json=payload, headers=headers, timeout=15)


def download_media(url: str) -> bytes | None:
    """Download raw media bytes from a Meta-signed URL."""
    if not settings.WHATSAPP_ACCESS_TOKEN:
        return None

    headers = {"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"}
    resp = requests.get(url, headers=headers, timeout=30)
    if resp.status_code != 200:
        logger.warning("[WhatsApp] Media download failed %s: %s", resp.status_code, url)
        return None
    return resp.content

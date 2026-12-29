"""Tests must not reach Meta, even if a WhatsApp mock is missing."""

import pytest
import requests


def test_whatsapp_post_is_blocked() -> None:
    with pytest.raises(RuntimeError, match="must not call WhatsApp"):
        requests.post("https://graph.facebook.com/v25.0/123/messages")


def test_whatsapp_media_download_is_blocked() -> None:
    with pytest.raises(RuntimeError, match="must not call WhatsApp"):
        requests.get("https://lookaside.fbsbx.com/whatsapp_business/attachments/")

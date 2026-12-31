#!/usr/bin/env bash

# Short way to run app/scripts/whatsapp_dev_webhook.py, which points the
# TEST WhatsApp number's webhook locally
#
#   ./scripts/whatsapp_dev.sh status                      where test messages go now
#   ./scripts/whatsapp_dev.sh point                       send them to your ngrok URL
#   ./scripts/whatsapp_dev.sh point https://x.ngrok-free.app   same, with a URL you give
#   ./scripts/whatsapp_dev.sh off                         stop all test deliveries (point turns it on again)

set -e

# Run from the backend folder, wherever this script is called from.
cd "$(dirname "$0")/.."

command="${1:-status}"
url="$2"

if [ -n "$url" ]; then
    uv run python -W ignore -m app.scripts.whatsapp_dev_webhook "$command" --url "$url"
else
    uv run python -W ignore -m app.scripts.whatsapp_dev_webhook "$command"
fi

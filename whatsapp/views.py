import json
import logging

import requests
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from flows.engine import FlowEngine


logger = logging.getLogger(__name__)


def _verify_token(request):
    """Handle the GET challenge used by the WhatsApp webhook setup."""
    mode = request.GET.get("hub.mode")
    challenge = request.GET.get("hub.challenge")
    token = request.GET.get("hub.verify_token")
    expected = getattr(settings, "WHATSAPP_WEBHOOK_VERIFY_TOKEN", None)

    if mode == "subscribe" and token and token == expected:
        return HttpResponse(challenge or "", status=200)
    logger.warning("Rejected webhook verification attempt")
    return HttpResponse(status=403)


def dispatch_step(session, step_out):
    """Send flow actions downstream. Currently handles simple text sends."""
    if not step_out:
        return

    action = step_out.get("action")
    config = step_out.get("config") or {}

    if action not in {"send", "ask"}:
        return

    text = config.get("text") or config.get("prompt")
    if not text:
        return

    payload = {"to": session.chat_id, "text": text}
    headers = {"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"}
    try:
        requests.post(settings.WHATSAPP_SENDER_URL, json=payload, headers=headers, timeout=5)
    except requests.RequestException:
        logger.exception("Failed to deliver WhatsApp message", extra={"payload": payload})


def _handle_messages(payload):
    default_flow = getattr(settings, "WHATSAPP_DEFAULT_FLOW_SLUG", None)
    if not default_flow:
        logger.debug("No default flow configured; skipping message handling")
        return

    engine = FlowEngine()

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            messages = change.get("value", {}).get("messages", [])
            for message in messages:
                sender = message.get("from")
                if not sender:
                    continue

                user_input = {
                    "type": message.get("type"),
                    "raw": message,
                }
                if message.get("type") == "text":
                    user_input["text"] = message.get("text", {}).get("body", "")

                session = engine.get_or_start(sender, default_flow)
                engine.on_user_input(session, user_input)
                step_out = engine.execute_step(session)
                dispatch_step(session, step_out)


@csrf_exempt
def whatsapp_webhook(request):
    if request.method == "GET":
        return _verify_token(request)

    if request.method != "POST":
        return HttpResponse(status=405)

    if not request.body:
        return JsonResponse({"error": "empty payload"}, status=400)

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid json"}, status=400)

    _handle_messages(payload)
    return JsonResponse({"status": "received"})

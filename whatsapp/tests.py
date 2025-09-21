import json
from unittest.mock import Mock, patch

from django.test import TestCase, override_settings
from django.urls import reverse


class WhatsAppWebhookTests(TestCase):
    def setUp(self):
        self.url = reverse("whatsapp-webhook")

    @override_settings(WHATSAPP_WEBHOOK_VERIFY_TOKEN="secret")
    def test_verification_success(self):
        response = self.client.get(
            self.url,
            {"hub.mode": "subscribe", "hub.verify_token": "secret", "hub.challenge": "CHALLENGE"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"CHALLENGE")

    @override_settings(WHATSAPP_WEBHOOK_VERIFY_TOKEN="secret")
    def test_verification_rejects_wrong_token(self):
        response = self.client.get(
            self.url,
            {"hub.mode": "subscribe", "hub.verify_token": "bad", "hub.challenge": "CHALLENGE"},
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(WHATSAPP_DEFAULT_FLOW_SLUG="demo-flow")
    @patch("whatsapp.views.dispatch_step")
    @patch("whatsapp.views.FlowEngine")
    def test_message_event_triggers_flow(self, flow_engine_cls, dispatch_step):
        engine = flow_engine_cls.return_value
        session = Mock(chat_id="441234")
        engine.get_or_start.return_value = session
        engine.execute_step.return_value = {"action": "send", "config": {"text": "ok"}}

        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "441234",
                                        "id": "wamid.123",
                                        "timestamp": "1690000000",
                                        "type": "text",
                                        "text": {"body": "hello"},
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }

        response = self.client.post(self.url, data=json.dumps(payload), content_type="application/json")

        self.assertEqual(response.status_code, 200)
        flow_engine_cls.assert_called_once()
        engine.get_or_start.assert_called_with("441234", "demo-flow")
        engine.on_user_input.assert_called()
        dispatch_step.assert_called_with(session, engine.execute_step.return_value)

    def test_rejects_invalid_json(self):
        response = self.client.post(self.url, data="not-json", content_type="application/json")
        self.assertEqual(response.status_code, 400)

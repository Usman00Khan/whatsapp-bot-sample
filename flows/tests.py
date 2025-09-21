from unittest.mock import patch

from django.test import TestCase

from .engine import FlowEngine
from .models import Flow, FlowSession, Step, Transition


class FlowEngineTests(TestCase):
    def setUp(self):
        self.flow = Flow.objects.create(name="Test Flow", slug="test-flow")
        self.ask_step = Step.objects.create(flow=self.flow, key="ask", kind="ask", config={"prompt": "?"})
        self.send_step = Step.objects.create(flow=self.flow, key="send", kind="send", config={"text": "ok"})
        Transition.objects.create(
            source_step=self.ask_step,
            target_step=self.send_step,
            condition="'answer' in input and input['answer'] == 'yes'",
            priority=1,
        )
        self.flow.entry_step = self.ask_step
        self.flow.save(update_fields=["entry_step"])
        self.engine = FlowEngine()

    def test_get_or_start_creates_session(self):
        session = self.engine.get_or_start("chat-1", "test-flow")
        self.assertEqual(session.current_step, self.ask_step)
        self.assertEqual(session.flow_version, self.flow.version)

        # subsequent calls should reuse the existing active session
        session_again = self.engine.get_or_start("chat-1", "test-flow")
        self.assertEqual(session_again.pk, session.pk)

    def test_on_user_input_stores_last_input_and_transitions(self):
        session = self.engine.get_or_start("chat-2", "test-flow")
        self.engine.on_user_input(session, {"answer": "yes"})
        session.refresh_from_db()

        self.assertEqual(session.current_step, self.send_step)
        self.assertEqual(session.context.get("last_input"), {"answer": "yes"})

    def test_handle_api_persists_result_and_advances(self):
        api_step = Step.objects.create(
            flow=self.flow,
            key="api",
            kind="api",
            config={"url": "https://example.org", "save_as": "lookup"},
        )
        end_step = Step.objects.create(flow=self.flow, key="end", kind="end", config={})
        Transition.objects.create(
            source_step=api_step,
            target_step=end_step,
            condition="'status' in result and result['status'] == 'ok'",
            priority=1,
        )
        session = FlowSession.objects.create(
            chat_id="chat-3",
            flow=self.flow,
            current_step=api_step,
            flow_version=self.flow.version,
        )

        with patch("flows.engine.ApiCaller.call", return_value={"status": "ok"}) as mock_call:
            result = self.engine.handle_api(session)

        session.refresh_from_db()
        self.assertTrue(mock_call.called)
        self.assertEqual(session.current_step, end_step)
        self.assertEqual(session.context.get("lookup"), {"status": "ok"})
        self.assertTrue(result["transitioned"])
        self.assertEqual(result["saved_as"], "lookup")
        self.assertTrue(result["ok"])

    def test_handle_api_failure_paths_payload(self):
        api_step = Step.objects.create(
            flow=self.flow,
            key="api-error",
            kind="api",
            config={"url": "https://example.org", "save_as": "lookup"},
        )
        session = FlowSession.objects.create(
            chat_id="chat-4",
            flow=self.flow,
            current_step=api_step,
            flow_version=self.flow.version,
        )

        with patch("flows.engine.ApiCaller.call", side_effect=Exception("boom")) as mock_call:
            result = self.engine.handle_api(session)

        session.refresh_from_db()
        self.assertTrue(mock_call.called)
        self.assertFalse(result["ok"])
        self.assertEqual(session.context.get("lookup"), {"error": "boom"})

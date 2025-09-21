from django.utils import timezone
from .models import Flow, FlowSession, Step
from .conditions import eval_condition
from .service import ApiCaller

class FlowEngine:
    def __init__(self, api_base: str = ""):
        self.api = ApiCaller(api_base)

    def get_or_start(self, chat_id: str, flow_slug: str) -> FlowSession:
        try:
            return FlowSession.objects.get(chat_id=chat_id, status="active")
        except FlowSession.DoesNotExist:
            flow = Flow.objects.get(slug=flow_slug, is_active=True)
            initial_context = flow.default_context.copy() if isinstance(flow.default_context, dict) else {}
            session = FlowSession.objects.create(
                chat_id=chat_id,
                flow=flow,
                current_step=flow.entry_step,
                flow_version=flow.version,
                context=initial_context,
            )
            return session

    def execute_step(self, session: FlowSession) -> dict:
        step = session.current_step
        cfg = step.config or {}
        out = {"action": step.kind, "config": cfg}
        return out  # caller decides how to render/send

    def on_user_input(self, session: FlowSession, user_input: dict) -> None:
        # store last input
        ctx = session.context
        ctx["last_input"] = user_input
        session.context = ctx
        cur = session.current_step
        # pick transition
        for t in cur.outgoing.all().order_by("priority", "id"):
            data = {"input": user_input, "ctx": session.context}
            if eval_condition(t.condition, data):
                session.current_step = t.target_step
                break
        session.last_activity_at = timezone.now()
        session.save(update_fields=["context", "current_step", "last_activity_at"])

    def handle_api(self, session: FlowSession) -> dict:
        step = session.current_step
        cfg = step.config or {}
        target_key = cfg.get("save_as", "api_result")

        ok = True
        try:
            data = self.api.call(cfg, session.context)
        except Exception as exc:  # broad to capture transport + rendering errors
            ok = False
            data = {"error": str(exc)}

        ctx = session.context
        ctx[target_key] = data
        ctx[f"{target_key}_ok"] = ok
        session.context = ctx

        transitioned = False
        for t in step.outgoing.all().order_by("priority", "id"):
            payload = {"result": data, "ctx": session.context, "ok": ok}
            if eval_condition(t.condition, payload):
                session.current_step = t.target_step
                transitioned = True
                break

        session.last_activity_at = timezone.now()
        update_fields = ["context", "last_activity_at"]
        if transitioned:
            update_fields.append("current_step")
        session.save(update_fields=update_fields)

        return {"result": data, "saved_as": target_key, "transitioned": transitioned, "ok": ok}

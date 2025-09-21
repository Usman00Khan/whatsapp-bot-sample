import copy
from textwrap import dedent

from django.core.management.base import BaseCommand
from django.db import transaction

from flows.models import Flow, Step, Transition


FLOW_SPEC = {
    "flow_id": "dealer_portal",
    "name": "Dealer Portal",
    "start": "ROOT",
    "globals": {
        "ctx": {
            "dealer_id": "{{dealer.dealer_id}}",
            "locale": "en-IN",
            "tz": "Asia/Kolkata",
        }
    },
    "nodes": {
        "ROOT": {
            "kind": "MENU",
            "prompt": "Welcome! What do you need today?",
            "menu": [
                {
                    "id": "account",
                    "title": "Account",
                    "description": "Outstanding, credit limit, ledger, invoices",
                    "next": "ACCOUNT_MENU",
                },
                {
                    "id": "order",
                    "title": "Order",
                    "description": "Open orders, track order, reorder",
                    "next": "ORDER_MENU",
                },
                {
                    "id": "scheme",
                    "title": "Scheme",
                    "description": "View scheme & your achievement",
                    "next": "SCHEME_MENU",
                },
                {
                    "id": "support",
                    "title": "Support",
                    "description": "Raise complaint, request partner data, callback",
                    "next": "SUPPORT_MENU",
                },
                {
                    "id": "payment",
                    "title": "Payments",
                    "description": "Pay outstanding, confirm status",
                    "next": "PAYMENT_MENU",
                },
            ],
        },
        "ACCOUNT_MENU": {
            "kind": "MENU",
            "prompt": "Account 👇",
            "menu": [
                {
                    "id": "acct_outstanding",
                    "title": "View outstanding & credit limit",
                    "next": "ACTION_ACCOUNT_OUTSTANDING",
                },
                {
                    "id": "acct_ledger",
                    "title": "Ledger summary",
                    "next": "ACTION_LEDGER_SUMMARY",
                },
                {
                    "id": "acct_invoices",
                    "title": "Open invoices",
                    "next": "ACTION_OPEN_INVOICES",
                },
                {
                    "id": "back",
                    "title": "⬅️ Back",
                    "next": "ROOT",
                },
            ],
        },
        "ACTION_ACCOUNT_OUTSTANDING": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.sap.com/dealers/{{context.dealer_id}}/account/summary",
                "idempotency_key": "{{message_id}}",
                "on_success": {
                    "render": dedent(
                        """
                        *Account Summary*
                        Dealer: {{data.dealer_name}}
                        Outstanding: ₹{{data.outstanding}}
                        Credit Limit: ₹{{data.credit_limit}}
                        Available: ₹{{data.available}}
                        As of: {{data.as_of}}
                        """
                    ).strip(),
                    "next": "ACCOUNT_MENU",
                },
                "on_error": {
                    "render": "Couldn't fetch account summary. Please try again.",
                    "next": "ACCOUNT_MENU",
                },
            },
        },
        "ACTION_LEDGER_SUMMARY": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.sap.com/dealers/{{context.dealer_id}}/ledger?range=last_30d",
                "on_success": {
                    "render_list": {
                        "title": "Ledger (Last 30 days)",
                        "rows_from": "data.entries[]",
                        "row": {
                            "id": "{{item.txn_id}}",
                            "title": "{{item.date}} — {{item.type}} — ₹{{item.amount}}",
                            "description": "Balance: ₹{{item.balance_after}} | Ref: {{item.ref}}",
                        },
                        "footer": "Reply with a Txn Ref to get details, or tap Back.",
                    },
                    "next": "ACCOUNT_MENU",
                },
                "on_error": {
                    "render": "Ledger is not available right now.",
                    "next": "ACCOUNT_MENU",
                },
            },
        },
        "ACTION_OPEN_INVOICES": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.sap.com/dealers/{{context.dealer_id}}/invoices?status=OPEN",
                "on_success": {
                    "render_list": {
                        "title": "Open Invoices",
                        "rows_from": "data.invoices[]",
                        "row": {
                            "id": "{{item.invoice_no}}",
                            "title": "Inv {{item.invoice_no}} — ₹{{item.amount_due}}",
                            "description": "Due {{item.due_date}} — {{item.ageing_bucket}}",
                        },
                        "footer": "Reply with an Invoice No to receive a PDF link.",
                    },
                    "next": "ACCOUNT_MENU",
                },
                "on_error": {
                    "render": "No open invoices found or service unavailable.",
                    "next": "ACCOUNT_MENU",
                },
            },
        },
        "ORDER_MENU": {
            "kind": "MENU",
            "prompt": "Order 👇",
            "menu": [
                {
                    "id": "order_open",
                    "title": "Open orders",
                    "next": "ACTION_OPEN_ORDERS",
                },
                {
                    "id": "order_track",
                    "title": "Track an order",
                    "next": "ASK_TRACK_ORDER",
                },
                {
                    "id": "order_reorder",
                    "title": "Reorder SKUs",
                    "next": "ACTION_REORDER_SKUS",
                },
                {
                    "id": "back",
                    "title": "⬅️ Back",
                    "next": "ROOT",
                },
            ],
        },
        "ACTION_OPEN_ORDERS": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.sap.com/dealers/{{context.dealer_id}}/orders?status=OPEN",
                "on_success": {
                    "render_list": {
                        "title": "Your Open Orders",
                        "rows_from": "data.orders[]",
                        "row": {
                            "id": "{{item.order_id}}",
                            "title": "Order {{item.order_id}} — {{item.status}}",
                            "description": "Placed {{item.created_at}} · Lines: {{item.lines_count}}",
                        },
                        "footer": "Pick an order to view details or track.",
                    },
                    "next": "ORDER_MENU",
                },
                "on_error": {
                    "render": "Couldn't load open orders.",
                    "next": "ORDER_MENU",
                },
            },
        },
        "ASK_TRACK_ORDER": {
            "kind": "INPUT",
            "prompt": "Please enter your Order Number (e.g., ORD12345)",
            "validator": {
                "type": "regex",
                "pattern": "^ORD\\d{5,}$",
                "error": "That doesn't look like an order number. Try format: ORD12345.",
            },
            "on_capture": {
                "context_updates": {"track_order_id": "{{input}}"},
                "next": "ACTION_TRACK_ORDER",
            },
        },
        "ACTION_TRACK_ORDER": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.sap.com/orders/{{context.track_order_id}}/track",
                "idempotency_key": "{{message_id}}",
                "on_success": {
                    "render": dedent(
                        """
                        *Tracking {{data.order_id}}*
                        Status: {{data.current_status}}
                        ETA: {{data.eta}}
                        Carrier: {{data.carrier}} ({{data.awb}})
                        Last Update: {{data.last_update}}
                        """
                    ).strip(),
                    "next": "ORDER_MENU",
                },
                "on_error": {
                    "render": "Couldn't find that order. Want to try another number?",
                    "next": "ASK_TRACK_ORDER",
                },
            },
        },
        "ACTION_REORDER_SKUS": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.sap.com/dealers/{{context.dealer_id}}/orders/reorder",
                "on_success": {
                    "render_list": {
                        "title": "Frequently Bought SKUs",
                        "rows_from": "data.skus[]",
                        "row": {
                            "id": "{{item.sku_id}}",
                            "title": "{{item.name}}",
                            "description": "Last ordered: {{item.last_order_date}}",
                        },
                        "footer": "Reply with SKU ID to reorder.",
                    },
                    "next": "ORDER_MENU",
                },
                "on_error": {
                    "render": "No frequent SKUs found.",
                    "next": "ORDER_MENU",
                },
            },
        },
        "PAYMENT_MENU": {
            "kind": "MENU",
            "prompt": "Payments 👇",
            "menu": [
                {
                    "id": "pay_generate",
                    "title": "Pay Outstanding",
                    "next": "ACTION_GENERATE_PAYMENT_LINK",
                },
                {
                    "id": "pay_status",
                    "title": "Check Payment Status",
                    "next": "ASK_PAYMENT_REF",
                },
                {
                    "id": "back",
                    "title": "⬅️ Back",
                    "next": "ROOT",
                },
            ],
        },
        "ACTION_GENERATE_PAYMENT_LINK": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "POST",
                "url": "https://api.payments.com/link",
                "body": {
                    "dealer_id": "{{context.dealer_id}}",
                    "amount": "{{context.outstanding}}",
                },
                "idempotency_key": "{{message_id}}",
                "on_success": {
                    "render": "Pay here: {{data.payment_url}} (Link valid for 30 mins)",
                    "next": "PAYMENT_MENU",
                },
                "on_error": {
                    "render": "Couldn't generate payment link.",
                    "next": "PAYMENT_MENU",
                },
            },
        },
        "ASK_PAYMENT_REF": {
            "kind": "INPUT",
            "prompt": "Enter Payment Reference ID",
            "validator": {
                "type": "length",
                "min": 6,
                "max": 20,
                "error": "Reference ID should be 6–20 characters.",
            },
            "on_capture": {
                "context_updates": {"payment_ref": "{{input}}"},
                "next": "ACTION_PAYMENT_STATUS",
            },
        },
        "ACTION_PAYMENT_STATUS": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.payments.com/status/{{context.payment_ref}}",
                "on_success": {
                    "render": dedent(
                        """
                        *Payment Status*
                        Ref: {{data.ref}}
                        Amount: ₹{{data.amount}}
                        Status: {{data.status}}
                        Date: {{data.date}}
                        """
                    ).strip(),
                    "next": "PAYMENT_MENU",
                },
                "on_error": {
                    "render": "Couldn't fetch payment status.",
                    "next": "PAYMENT_MENU",
                },
            },
        },
        "SCHEME_MENU": {
            "kind": "MENU",
            "prompt": "Scheme 👇",
            "menu": [
                {
                    "id": "scheme_view",
                    "title": "View scheme",
                    "next": "ACTION_VIEW_SCHEME",
                },
                {
                    "id": "scheme_achievement",
                    "title": "View achievement",
                    "next": "ACTION_VIEW_ACHIEVEMENT",
                },
                {
                    "id": "back",
                    "title": "⬅️ Back",
                    "next": "ROOT",
                },
            ],
        },
        "ACTION_VIEW_SCHEME": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.sap.com/dealers/{{context.dealer_id}}/schemes/active",
                "on_success": {
                    "render_list": {
                        "title": "Active Schemes",
                        "rows_from": "data.schemes[]",
                        "row": {
                            "id": "{{item.scheme_id}}",
                            "title": "{{item.name}} — {{item.period}}",
                            "description": "Target: ₹{{item.target}} · Reward: {{item.reward_summary}}",
                        },
                        "footer": "Pick a scheme to see details.",
                    },
                    "next": "SCHEME_MENU",
                },
                "on_error": {
                    "render": "No active scheme found.",
                    "next": "SCHEME_MENU",
                },
            },
        },
        "ACTION_VIEW_ACHIEVEMENT": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.sap.com/dealers/{{context.dealer_id}}/schemes/achievement",
                "on_success": {
                    "render": dedent(
                        """
                        *Your Achievement*
                        Period: {{data.period}}
                        Target: ₹{{data.target}}
                        Achieved: ₹{{data.achieved}}
                        Balance: ₹{{data.balance}}
                        Progress: {{data.progress_pct}}%
                        """
                    ).strip(),
                    "next": "SCHEME_MENU",
                },
                "on_error": {
                    "render": "Achievement data isn't available at the moment.",
                    "next": "SCHEME_MENU",
                },
            },
        },
        "SUPPORT_MENU": {
            "kind": "MENU",
            "prompt": "Support 👇",
            "menu": [
                {
                    "id": "supp_raise",
                    "title": "Raise complaint",
                    "next": "ASK_COMPLAINT_SUBJECT",
                },
                {
                    "id": "supp_partner",
                    "title": "Request support partner data",
                    "next": "ACTION_PARTNER_DATA",
                },
                {
                    "id": "supp_callback",
                    "title": "Request callback",
                    "next": "ACTION_REQUEST_CALLBACK",
                },
                {
                    "id": "back",
                    "title": "⬅️ Back",
                    "next": "ROOT",
                },
            ],
        },
        "ASK_COMPLAINT_SUBJECT": {
            "kind": "INPUT",
            "prompt": "Briefly describe the issue (subject).",
            "validator": {
                "type": "length",
                "min": 5,
                "max": 100,
                "error": "Please enter 5–100 characters.",
            },
            "on_capture": {
                "context_updates": {"complaint_subject": "{{input}}"},
                "next": "ASK_COMPLAINT_DESC",
            },
        },
        "ASK_COMPLAINT_DESC": {
            "kind": "INPUT",
            "prompt": "Please share details (order/invoice number if relevant).",
            "validator": {
                "type": "length",
                "min": 10,
                "max": 1000,
                "error": "A few more details will help (10+ characters).",
            },
            "on_capture": {
                "context_updates": {"complaint_desc": "{{input}}"},
                "next": "ASK_COMPLAINT_PHOTO",
            },
        },
        "ASK_COMPLAINT_PHOTO": {
            "kind": "INPUT",
            "prompt": "You may upload a photo (optional). Send an image or type 'skip'.",
            "validator": {"type": "any"},
            "on_capture": {
                "context_updates": {"complaint_photo": "{{input}}"},
                "next": "CONFIRM_COMPLAINT",
            },
        },
        "CONFIRM_COMPLAINT": {
            "kind": "MENU",
            "prompt": dedent(
                """
                Submit complaint?
                *Subject:* {{context.complaint_subject}}
                *Details:* {{context.complaint_desc}}
                """
            ).strip(),
            "menu": [
                {"id": "confirm", "title": "Submit", "next": "ACTION_CREATE_TICKET"},
                {"id": "edit", "title": "Edit details", "next": "ASK_COMPLAINT_DESC"},
                {"id": "cancel", "title": "Cancel", "next": "SUPPORT_MENU"},
            ],
        },
        "ACTION_CREATE_TICKET": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "POST",
                "url": "https://api.sap.com/support/tickets",
                "body": {
                    "dealer_id": "{{context.dealer_id}}",
                    "subject": "{{context.complaint_subject}}",
                    "description": "{{context.complaint_desc}}",
                    "photo": "{{context.complaint_photo}}",
                    "channel": "whatsapp",
                },
                "idempotency_key": "{{conversation_id}}:ticket:{{hash context.complaint_subject context.complaint_desc}}",
                "on_success": {
                    "render": "Ticket *{{data.ticket_no}}* created ✅. Our team will contact you.",
                    "next": "SUPPORT_MENU",
                },
                "on_error": {
                    "render": "Couldn't create a ticket right now. Please try again.",
                    "next": "CONFIRM_COMPLAINT",
                },
            },
        },
        "ACTION_PARTNER_DATA": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "GET",
                "url": "https://api.sap.com/dealers/{{context.dealer_id}}/support/partner",
                "on_success": {
                    "render": dedent(
                        """
                        *Your Support Partner*
                        Name: {{data.name}}
                        Phone: {{data.phone}}
                        Email: {{data.email}}
                        Region: {{data.region}}
                        Hours: {{data.hours}}
                        """
                    ).strip(),
                    "next": "SUPPORT_MENU",
                },
                "on_error": {
                    "render": "Couldn't fetch partner details.",
                    "next": "SUPPORT_MENU",
                },
            },
        },
        "ACTION_REQUEST_CALLBACK": {
            "kind": "ACTION",
            "action": {
                "type": "http",
                "method": "POST",
                "url": "https://api.sap.com/support/callback",
                "body": {"dealer_id": "{{context.dealer_id}}"},
                "on_success": {
                    "render": "Callback request submitted. Your ASM/Support will reach out shortly.",
                    "next": "SUPPORT_MENU",
                },
                "on_error": {
                    "render": "Couldn't place callback request.",
                    "next": "SUPPORT_MENU",
                },
            },
        },
        "FALLBACK_INVALID_INPUT": {
            "kind": "MENU",
            "prompt": "I didn't catch that. Please use the options below.",
            "menu": [
                {
                    "id": "go_root",
                    "title": "Go to Main Menu",
                    "next": "ROOT",
                }
            ],
        },
    },
}


KIND_MAP = {
    "MENU": "ask",
    "INPUT": "ask",
    "ACTION": "api",
}


def menu_condition(option_id: str) -> str:
    raw = repr(option_id)
    text_check = f"(input.get('text') or '').strip().lower() == {repr(option_id.lower())}"
    list_check = f"input.get('raw', {{}}).get('interactive', {{}}).get('list_reply', {{}}).get('id') == {raw}"
    button_check = f"input.get('raw', {{}}).get('interactive', {{}}).get('button_reply', {{}}).get('id') == {raw}"
    return f"{text_check} or {list_check} or {button_check}"


class Command(BaseCommand):
    help = "Create or update the dealer_portal flow"

    def handle(self, *args, **options):
        spec = FLOW_SPEC

        with transaction.atomic():
            flow, _ = Flow.objects.get_or_create(
                slug=spec["flow_id"],
                defaults={
                    "name": spec.get("name", spec["flow_id"].replace("_", " ").title()),
                    "version": 1,
                    "default_context": copy.deepcopy(spec.get("globals", {}).get("ctx", {})),
                },
            )

            flow.name = spec.get("name", flow.name)
            flow.default_context = copy.deepcopy(spec.get("globals", {}).get("ctx", {}))
            flow.version += 1
            flow.is_active = True
            flow.save(update_fields=["name", "default_context", "version", "is_active"])

            Step.objects.filter(flow=flow).delete()

            steps = {}
            for node_name, node_cfg in spec.get("nodes", {}).items():
                kind = KIND_MAP.get(node_cfg.get("kind"))
                if not kind:
                    raise ValueError(f"Unsupported node kind: {node_cfg.get('kind')}")

                config = copy.deepcopy({k: v for k, v in node_cfg.items() if k != "kind"})
                config.setdefault("metadata", {})
                config["metadata"]["source_node"] = node_name

                step = Step.objects.create(
                    flow=flow,
                    key=node_name.lower(),
                    kind=kind,
                    config=config,
                )
                steps[node_name] = step

            # build transitions
            fallback_step = steps.get("FALLBACK_INVALID_INPUT")

            for node_name, node_cfg in spec.get("nodes", {}).items():
                source_step = steps[node_name]
                kind = node_cfg.get("kind")

                if kind == "MENU":
                    menu_items = node_cfg.get("menu", [])
                    for idx, item in enumerate(menu_items, start=1):
                        target = steps.get(item["next"])
                        if not target:
                            raise ValueError(f"Unknown target step {item['next']}")
                        Transition.objects.create(
                            source_step=source_step,
                            target_step=target,
                            condition=menu_condition(item["id"]),
                            priority=idx,
                        )
                    if fallback_step and node_name != "FALLBACK_INVALID_INPUT":
                        Transition.objects.create(
                            source_step=source_step,
                            target_step=fallback_step,
                            condition="True",
                            priority=999,
                        )

                elif kind == "INPUT":
                    target_name = node_cfg.get("on_capture", {}).get("next")
                    if not target_name:
                        continue
                    target = steps.get(target_name)
                    if not target:
                        raise ValueError(f"Unknown target step {target_name}")
                    Transition.objects.create(
                        source_step=source_step,
                        target_step=target,
                        condition="True",
                        priority=1,
                    )
                    if fallback_step and node_name != "FALLBACK_INVALID_INPUT":
                        Transition.objects.create(
                            source_step=source_step,
                            target_step=fallback_step,
                            condition="True",
                            priority=999,
                        )

                elif kind == "ACTION":
                    action_cfg = node_cfg.get("action", {})
                    success_next = action_cfg.get("on_success", {}).get("next")
                    if success_next:
                        target = steps.get(success_next)
                        if not target:
                            raise ValueError(f"Unknown target step {success_next}")
                        Transition.objects.create(
                            source_step=source_step,
                            target_step=target,
                            condition="ok",
                            priority=1,
                        )
                    error_next = action_cfg.get("on_error", {}).get("next")
                    if error_next:
                        target = steps.get(error_next)
                        if not target:
                            raise ValueError(f"Unknown target step {error_next}")
                        Transition.objects.create(
                            source_step=source_step,
                            target_step=target,
                            condition="not ok",
                            priority=2,
                        )

            flow.entry_step = steps[spec["start"]]
            flow.save(update_fields=["entry_step"])

        self.stdout.write(self.style.SUCCESS("dealer_portal flow loaded/updated"))

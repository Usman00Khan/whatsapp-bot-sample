# WhatsApp Dealer Portal Flow

This project hosts a Django-based WhatsApp integration that drives interactive dealer self-service flows over the Meta WhatsApp Cloud API.

## Prerequisites

- Python 3.13 (activates via the bundled `venv/`)
- SQLite (default database) or another Django-supported database configured in `whatsapp_flow/whatsapp_flow/settings.py`
- Meta WhatsApp Cloud API app with:
  - Phone number ID
  - Long-lived user/system access token
  - Webhook verify token

## Quick Start

1. **Install dependencies**
   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r whatsapp_flow/requirements.txt
   ```

2. **Configure environment**
   Set the following env vars before running the app (add to `.env` or export inline):
   - `DJANGO_SECRET_KEY`
   - `WHATSAPP_TOKEN` (Meta access token)
   - `WHATSAPP_WEBHOOK_VERIFY_TOKEN` (shared secret for webhook verification)
   - `WHATSAPP_DEFAULT_FLOW_SLUG` (set to `dealer_portal` after loading the flow)
   - `WHATSAPP_PHONE_NUMBER_ID` (if you build Graph URLs dynamically)
   - Optional: override `WHATSAPP_SENDER_URL`/`WHATSAPP_SENDER_TOKEN` if you proxy outbound messages through another service

3. **Apply migrations**
   ```bash
   source venv/bin/activate
   cd whatsapp_flow
   python manage.py migrate
   ```

4. **Load the Dealer Portal flow**
   ```bash
   python manage.py load_dealer_portal_flow
   ```
   This command creates/updates `Flow`, `Step`, and `Transition` entries that reflect the multi-menu workflow described in `load_dealer_portal_flow.py`.

5. **Run tests**
   ```bash
   python manage.py test whatsapp flows
   ```

6. **Start the server**
   ```bash
   python manage.py runserver 0.0.0.0:8000
   ```

   Expose `/whatsapp/webhook/` publicly (ngrok or load balancer) so Meta can reach it.

## WhatsApp Cloud API Setup

1. In the Meta Developer portal, enable the WhatsApp product and obtain the long-lived token.
2. Register the webhook URL (`https://<your-domain>/whatsapp/webhook/`) and set the verify token to match `WHATSAPP_WEBHOOK_VERIFY_TOKEN`.
3. Subscribe to `messages` and other desired fields.
4. Note the `Phone Number ID` and either set `WHATSAPP_SENDER_URL` to `https://graph.facebook.com/v18.0/<PHONE_NUMBER_ID>/messages` or have your send handler construct it dynamically.

## Flow Runtime

- Incoming messages trigger `whatsapp.views.whatsapp_webhook`, which routes users to the configured flow via `FlowEngine`.
- Menu/ask steps return prompts that `dispatch_step` sends to the WhatsApp API; extend that helper to format list messages, buttons, or templates as needed.
- Action steps execute outbound HTTP calls defined in the flow config; results are saved into the session context under the `save_as` key and transitions branch on the `ok` flag.
- The flow’s default context (dealer ID, locale, timezone) is seeded automatically for each session.

## Customisation

- Edit `load_dealer_portal_flow.py` to change menu labels, API endpoints, or success/error messages, then rerun `python manage.py load_dealer_portal_flow`.
- Extend `dispatch_step` to support richer message types or integrate with a different outbound sender.
- Add Django admin users (`python manage.py createsuperuser`) to manage flows from the UI if desired.

## Troubleshooting

- If `load_dealer_portal_flow` fails with missing columns, re-run database migrations.
- 403 on webhook verification: ensure Meta’s verify token matches `WHATSAPP_WEBHOOK_VERIFY_TOKEN` and your URL is publicly reachable.
- API call errors are surfaced in the session context under `<save_as>`; inspect the database or logs to diagnose failures.

## License

Released under the [MIT License](LICENSE). You are free to use, copy, modify, and distribute the project in accordance with that license.

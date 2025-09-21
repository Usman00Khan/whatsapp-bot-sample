import requests

class ApiCaller:
    def __init__(self, base_url: str = ""):
        self.base = base_url.rstrip("/")

    def call(self, step_config: dict, context: dict) -> dict:
        method = step_config.get("method", "GET").upper()
        url = step_config.get("url")
        if self.base and url and url.startswith("/"):
            url = self.base + url
        body = step_config.get("body") or {}
        # simple template fill from context
        def render(val):
            if isinstance(val, str):
                return val.format(**context)
            if isinstance(val, dict):
                return {k: render(v) for k, v in val.items()}
            if isinstance(val, list):
                return [render(v) for v in val]
            return val
        body = render(body)
        resp = requests.request(method, url, json=body, timeout=10)
        resp.raise_for_status()
        return resp.json() if resp.content else {}
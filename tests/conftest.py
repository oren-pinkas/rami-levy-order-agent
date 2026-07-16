import json


class FakeResp:
    def __init__(self, status_code=200, payload=None, text=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text is not None else json.dumps(payload)

    def json(self):
        if self._payload is None:
            raise ValueError("no JSON")
        return self._payload


class FakeHttp:
    """Mimics the subset of httpx.Client used by rami_http. Returns canned
    FakeResp routes keyed by URL substring; records calls."""

    def __init__(self, routes=None):
        self._routes = routes or {}  # url_substring -> FakeResp | callable(body)->FakeResp
        self.calls = []

    def _match(self, method, url, body):
        for key, resp in self._routes.items():
            if key in url:
                self.calls.append((method, url, body))
                return resp(body) if callable(resp) else resp
        raise AssertionError(f"no fake route for {method} {url}")

    def post(self, url, headers=None, json=None, timeout=None):
        return self._match("POST", url, json)

    def get(self, url, headers=None, timeout=None):
        return self._match("GET", url, None)

    def delete(self, url, headers=None, timeout=None):
        return self._match("DELETE", url, None)


class FakeProvider:
    """Mimics LlmProvider.call — returns preset model instances in order."""

    def __init__(self, outputs):
        self._outputs = list(outputs)
        self.calls = []

    def call(self, system, user_text, out_model, thinking=None):
        self.calls.append((system, user_text, out_model))
        return self._outputs.pop(0)

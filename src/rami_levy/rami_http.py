import httpx


class RamiHttpError(RuntimeError):
    pass


def _unwrap(resp):
    if resp.status_code != 200:
        raise RamiHttpError(f"HTTP {resp.status_code} from Rami Levy: {resp.text[:120]}")
    try:
        return resp.json()
    except Exception:
        raise RamiHttpError(f"non-JSON response from Rami Levy: {resp.text[:120]}")


def post_json(url, headers, body, client=None):
    own = client is None
    c = client or httpx.Client()
    try:
        resp = c.post(url, headers=headers, json=body, timeout=30.0)
        return _unwrap(resp)
    finally:
        if own:
            c.close()


def get_json(url, headers, client=None):
    own = client is None
    c = client or httpx.Client()
    try:
        resp = c.get(url, headers=headers, timeout=30.0)
        return _unwrap(resp)
    finally:
        if own:
            c.close()


def delete_json(url, headers, client=None):
    """DELETE with JSON-or-empty body. Site cart/delete often returns 200 + {} or empty."""
    own = client is None
    c = client or httpx.Client()
    try:
        resp = c.delete(url, headers=headers, timeout=30.0)
        if resp.status_code not in (200, 204):
            raise RamiHttpError(
                f"HTTP {resp.status_code} from Rami Levy: {resp.text[:120]}")
        if not (resp.text or "").strip():
            return {}
        try:
            return resp.json()
        except Exception:
            raise RamiHttpError(
                f"non-JSON response from Rami Levy: {resp.text[:120]}")
    finally:
        if own:
            c.close()

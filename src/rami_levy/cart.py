from dataclasses import dataclass, field
from . import rami_http

URL = "https://www.rami-levy.co.il/api/v2/cart"


@dataclass
class Cart:
    items: dict = field(default_factory=dict)
    last_response_items: list = field(default_factory=list)

    def add(self, id_, qty="1.00"):
        self.items[str(id_)] = qty

    def drop(self, id_):
        self.items.pop(str(id_), None)

    def set_qty(self, id_, qty):
        self.items[str(id_)] = qty

    def _body(self, sess):
        return {"store": sess.store, "isClub": 0, "supplyAt": sess.supply_at,
                "items": dict(self.items), "meta": None}

    def submit_and_diff(self, sess, http=None):
        body = self._body(sess)
        data = rami_http.post_json(URL, sess.headers, body, client=http)
        self.last_response_items = data.get("items") or []
        returned = {str(i["id"]) for i in self.last_response_items}
        posted = set(self.items.keys())
        return posted - returned

    def classify(self, response_items):
        posted = set(self.items.keys())
        user, system = [], []
        for it in response_items:
            (user if str(it["id"]) in posted else system).append(it)
        return user, system


def clear(sess, http=None):
    body = {"store": sess.store, "isClub": 0, "supplyAt": sess.supply_at,
            "items": {}, "meta": None}
    return rami_http.post_json(URL, sess.headers, body, client=http)

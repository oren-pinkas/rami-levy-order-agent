from rami_levy import catalog
from conftest import FakeHttp, FakeResp

BROCCOLI = {
    "id": 443167, "name": "צמד ברוקולי רמי לוי",
    "price": {"price": 18.9},
    "prop": {"by_kilo": 0},
    "department": {"name": "פירות ירקות ופיצוחים"},
    "group": {"name": "ירקות"}, "subGroup": {"name": "ירקות ארוזים"},
    "available_in": [306, 331, 412],
    "gs": {"BrandName": "", "Net_Content": None},
}
FROZEN = {**BROCCOLI, "id": 456, "name": "תפרחות ברוקולי סנפרוסט 800 גרם",
          "department": {"name": "קפוא ומצונן"},
          "gs": {"BrandName": "סנפרוסט", "Net_Content": {"text": "800 גרם"}}}


def test_project_returns_9_fields_and_normalizes_empty_brand():
    p = catalog.project(BROCCOLI, "412")
    assert p["id"] == 443167 and p["name"] == "צמד ברוקולי רמי לוי"
    assert p["brand"] is None          # '' house brand → None
    assert p["dept"] == "פירות ירקות ופיצוחים"
    assert p["by_kilo"] is False


def test_project_drops_item_not_available_at_store():
    assert catalog.project(BROCCOLI, "999") is None


def test_project_keeps_brand_and_size():
    p = catalog.project(FROZEN, "412")
    assert p["brand"] == "סנפרוסט" and p["size"] == "800 גרם"


def test_search_projects_and_filters_unavailable():
    raw = {"status": 200, "total": 2, "data": [BROCCOLI, {**FROZEN, "available_in": [999]}]}
    fake = FakeHttp({"/api/catalog": FakeResp(200, raw)})
    out = catalog.search("ברוקולי", "412", http=fake)
    assert [c["id"] for c in out] == [443167]          # frozen dropped (not avail at 412)
    body = fake.calls[0][2]
    assert body == {"q": "ברוקולי", "aggs": 0, "store": "412"}

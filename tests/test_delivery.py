from rami_levy import delivery


def test_bypass_exposes_store_and_supply_at():
    d = delivery.BypassDelivery(store="412", supply_at="2026-07-16T00:00:00.000Z")
    assert d.store == "412" and d.supply_at.startswith("2026-07-16")

from dataclasses import dataclass


@dataclass
class BypassDelivery:
    """v1: rely on the account's persisted deliveryTimesCustomer. `store` and
    `supply_at` here are read-only echoes used to build cart bodies; no supply
    endpoints are called. v2 will add InteractiveDelivery behind the same shape."""
    store: str
    supply_at: str

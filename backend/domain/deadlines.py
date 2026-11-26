from datetime import datetime, timedelta

DELIVERY_WINDOW = timedelta(days=7)
CUSTODY_WINDOW = timedelta(days=60)


def delivery_deadline(created_at: datetime) -> datetime:
    """RN03: deadline for delivering a registered item."""
    return created_at + DELIVERY_WINDOW


def custody_deadline(received_at: datetime) -> datetime:
    """RN04: custody starts when the item is received."""
    return received_at + CUSTODY_WINDOW


def is_delivery_expired(created_at: datetime, now: datetime) -> bool:
    return now >= delivery_deadline(created_at)


def is_custody_expired(received_at: datetime, now: datetime) -> bool:
    return now >= custody_deadline(received_at)

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Timezone-aware current time in UTC.

    Never use naive `datetime.now()` / `datetime.utcnow()`: comparing a naive value
    with the timezone-aware values PostgreSQL returns raises TypeError, and naive
    times are ambiguous ("which timezone was this?").
    """
    return datetime.now(UTC)

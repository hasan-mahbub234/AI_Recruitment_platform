import pytest

from app.utils.slug import MAX_SLUG_LENGTH, slugify


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Acme Inc", "acme-inc"),
        ("  Café Ünited, Inc. ", "cafe-united-inc"),
        ("ACME  inc!", "acme-inc"),
        ("a--b__c", "a-b-c"),
        ("!!!", "company"),
        ("ঢাকা টেক", "company"),  # no ASCII form → fallback
        ("", "company"),
    ],
)
def test_slugify(name, expected):
    assert slugify(name) == expected


def test_slug_is_capped_and_never_ends_with_hyphen():
    slug = slugify("a" * 149 + " bcd")
    assert len(slug) <= MAX_SLUG_LENGTH
    assert not slug.endswith("-")

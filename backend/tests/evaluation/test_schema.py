from __future__ import annotations

from evaluation.dataset import all_cases
from evaluation.fixtures import render_fixture
from evaluation.harness import FixtureCache
from evaluation.schema import EvidenceFixtureSpec, expectation_label, expectation_set


def test_every_case_has_required_fields():
    for case in all_cases():
        assert case.case_id
        assert case.split is not None
        assert case.data_source is not None
        assert case.scenario_label is not None
        assert case.claim_reason_category
        assert isinstance(case.evidence, EvidenceFixtureSpec)


def test_no_case_uses_a_customer_intent_label():
    """The schema and every case's free-text notes must never describe
    customer intent -- see schema.py's module docstring."""
    forbidden = ("fraudulent_customer", "malicious_customer", "criminal", "customer is a fraud")
    for case in all_cases():
        haystack = f"{case.scenario_label.value} {case.notes}".lower()
        for phrase in forbidden:
            assert phrase not in haystack, f"{case.case_id} notes contain forbidden phrase {phrase!r}"


def test_expectation_label_and_set_handle_all_shapes():
    assert expectation_label(None) == "UNLABELED"
    assert expectation_label("SKU_MATCH") == "SKU_MATCH"
    assert expectation_label(("A", "B")) == "A|B"

    assert expectation_set(None) == frozenset()
    assert expectation_set("SKU_MATCH") == frozenset({"SKU_MATCH"})
    assert expectation_set(("A", "B")) == frozenset({"A", "B"})


def test_to_manifest_dict_is_json_serializable_and_stable():
    import json

    for case in all_cases():
        payload = case.to_manifest_dict()
        # Must not raise -- every value is a JSON-native type.
        serialized = json.dumps(payload, sort_keys=True)
        # Re-encoding is stable (idempotent) for a frozen dataclass input.
        assert json.dumps(json.loads(serialized), sort_keys=True) == serialized


def test_fixture_rendering_is_deterministic():
    """Rendering a case's evidence bytes twice, from a fresh cache each
    time, produces byte-identical output -- the property the whole frozen
    -manifest concept depends on."""
    by_id = {case.case_id: case for case in all_cases()}
    for case in all_cases():
        cache_a = FixtureCache(by_id)
        cache_b = FixtureCache(by_id)
        first = render_fixture(case.evidence, cache_a.resolve)
        second = render_fixture(case.evidence, cache_b.resolve)
        assert first == second, f"{case.case_id} fixture rendering is not deterministic"


def test_fixture_rendering_produces_decodable_images():
    from io import BytesIO

    from PIL import Image

    by_id = {case.case_id: case for case in all_cases()}
    cache = FixtureCache(by_id)
    for case in all_cases():
        data = cache.resolve(case.case_id)
        image = Image.open(BytesIO(data))
        image.load()
        assert image.width > 0 and image.height > 0

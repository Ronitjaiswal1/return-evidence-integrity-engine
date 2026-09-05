from __future__ import annotations

from io import BytesIO

from PIL import Image

from app.config import Settings
from app.imaging.preprocessing import preprocess_image
from app.imaging.validation import validate_upload
from app.signals.base import EvidenceContext, UpstreamSignalSummary
from app.signals.claim_evidence_consistency import (
    ClaimEvidenceConsistencySignal,
    ClaimEvidenceStatus,
    NullSemanticAnalyzer,
    SemanticObservation,
)
from tests.conftest import make_structured_image


def _jpeg_bytes(image: Image.Image) -> bytes:
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _context(
    settings: Settings,
    claim_reason_category: str = "DAMAGED",
    claim_reason_text: str | None = None,
    baseline_result: UpstreamSignalSummary | None = None,
    sku_result: UpstreamSignalSummary | None = None,
) -> EvidenceContext:
    data = _jpeg_bytes(make_structured_image("a"))
    validated = validate_upload(data, "image/jpeg", settings)
    preprocessed = preprocess_image(validated.pil_image, settings)
    return EvidenceContext(
        validated_image=validated,
        preprocessed=preprocessed,
        claim_reason_category=claim_reason_category,
        claim_reason_text=claim_reason_text,
        evidence_id="ev-1",
        claim_id="claim-1",
        baseline_quality_result=baseline_result,
        sku_consistency_result=sku_result,
    )


_LEGIBLE = UpstreamSignalSummary("baseline_evidence_quality", "BASELINE_ONLY", 0.9)
_ILLEGIBLE = UpstreamSignalSummary("baseline_evidence_quality", "INSUFFICIENT_EVIDENCE", None)


class StubAnalyzer:
    """A fake Layer-2 analyzer used only to prove the optional-adapter
    interface's logic is real -- not a claim that any real VLM is wired up
    (see NullSemanticAnalyzer, the actual shipped default)."""

    def __init__(self, observation: SemanticObservation | None, available: bool = True):
        self._observation = observation
        self._available = available

    def is_available(self) -> bool:
        return self._available

    def analyze(self, context, claim_category):
        return self._observation


def test_unknown_other_category_is_insufficient_evidence(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)

    result = signal.analyze(_context(settings, claim_reason_category="OTHER", baseline_result=_LEGIBLE))

    assert result.signal_status == ClaimEvidenceStatus.INSUFFICIENT_EVIDENCE
    assert result.signal_value is None
    assert result.raw_signals["claim_category"] == "OTHER"


def test_damaged_claim_with_illegible_evidence_is_insufficient_evidence(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)

    result = signal.analyze(
        _context(settings, claim_reason_category="DAMAGED", baseline_result=_ILLEGIBLE)
    )

    assert result.signal_status == ClaimEvidenceStatus.INSUFFICIENT_EVIDENCE
    assert result.signal_value is None


def test_damaged_claim_with_legible_evidence_and_no_semantic_layer_is_claim_review(tmp_path):
    """The honest Layer-1-only result: evidence is legible, but this
    baseline cannot itself verify visible damage from pixels -- CLAIM_REVIEW,
    never a guessed CLAIM_CONSISTENT."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)

    result = signal.analyze(
        _context(settings, claim_reason_category="DAMAGED", baseline_result=_LEGIBLE)
    )

    assert result.signal_status == ClaimEvidenceStatus.CLAIM_REVIEW
    assert result.signal_value is None
    lowered = result.explanation.lower()
    assert "manual verification is recommended" in lowered
    assert "fraud" not in lowered


def test_wrong_product_defers_to_sku_match(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)
    sku = UpstreamSignalSummary("sku_consistency", "SKU_MATCH", 0.95)

    result = signal.analyze(
        _context(settings, claim_reason_category="WRONG_ITEM", baseline_result=_LEGIBLE, sku_result=sku)
    )

    assert result.signal_status == ClaimEvidenceStatus.CLAIM_CONSISTENT
    assert result.signal_value == 0.95
    assert result.raw_signals["supporting_signals"]["sku_consistency_status"] == "SKU_MATCH"


def test_wrong_product_defers_to_sku_mismatch(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)
    sku = UpstreamSignalSummary("sku_consistency", "SKU_MISMATCH", 0.2)

    result = signal.analyze(
        _context(settings, claim_reason_category="WRONG_ITEM", baseline_result=_LEGIBLE, sku_result=sku)
    )

    assert result.signal_status == ClaimEvidenceStatus.CLAIM_EVIDENCE_MISMATCH
    assert result.signal_value == 0.2
    lowered = result.explanation.lower()
    assert "does not by itself establish" in lowered
    assert "fraud detected" not in lowered


def test_wrong_product_defers_to_sku_review(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)
    sku = UpstreamSignalSummary("sku_consistency", "SKU_REVIEW", 0.8)

    result = signal.analyze(
        _context(settings, claim_reason_category="WRONG_ITEM", baseline_result=_LEGIBLE, sku_result=sku)
    )

    assert result.signal_status == ClaimEvidenceStatus.CLAIM_REVIEW


def test_wrong_product_with_no_sku_result_is_insufficient_evidence(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)

    result = signal.analyze(
        _context(settings, claim_reason_category="WRONG_ITEM", baseline_result=_LEGIBLE, sku_result=None)
    )

    assert result.signal_status == ClaimEvidenceStatus.INSUFFICIENT_EVIDENCE


def test_wrong_product_with_sku_insufficient_evidence_is_propagated(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)
    sku = UpstreamSignalSummary("sku_consistency", "INSUFFICIENT_EVIDENCE", None)

    result = signal.analyze(
        _context(settings, claim_reason_category="WRONG_ITEM", baseline_result=_LEGIBLE, sku_result=sku)
    )

    assert result.signal_status == ClaimEvidenceStatus.INSUFFICIENT_EVIDENCE


def test_empty_package_keyword_routes_via_taxonomy_not_sku(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)

    result = signal.analyze(
        _context(
            settings,
            claim_reason_category="OTHER",
            claim_reason_text="The box was empty when it arrived.",
            baseline_result=_LEGIBLE,
        )
    )

    assert result.raw_signals["claim_category"] == "EMPTY_PACKAGE"
    assert result.signal_status == ClaimEvidenceStatus.CLAIM_REVIEW


def test_default_signal_never_calls_a_semantic_analyzer():
    """The shipped default (NullSemanticAnalyzer) always reports itself
    unavailable -- Layer 1 alone must decide, matching the task brief's
    "the deterministic layer must work independently" requirement."""
    analyzer = NullSemanticAnalyzer()
    assert analyzer.is_available() is False
    assert analyzer.analyze(context=None, claim_category=None) is None  # type: ignore[arg-type]


def test_semantic_layer_visible_damage_true_yields_claim_consistent(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    stub = StubAnalyzer(SemanticObservation(visible_damage=True))
    signal = ClaimEvidenceConsistencySignal(settings, semantic_analyzer=stub)

    result = signal.analyze(
        _context(settings, claim_reason_category="DAMAGED", baseline_result=_LEGIBLE)
    )

    assert result.signal_status == ClaimEvidenceStatus.CLAIM_CONSISTENT
    assert "not a standalone determination" in result.explanation.lower()


def test_semantic_layer_visible_damage_false_yields_claim_review_not_mismatch(tmp_path):
    """Matches the task brief's own worked example: evidence that looks
    normal for a damage claim is CLAIM_REVIEW, not an accusation."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    stub = StubAnalyzer(SemanticObservation(visible_damage=False))
    signal = ClaimEvidenceConsistencySignal(settings, semantic_analyzer=stub)

    result = signal.analyze(
        _context(settings, claim_reason_category="DAMAGED", baseline_result=_LEGIBLE)
    )

    assert result.signal_status == ClaimEvidenceStatus.CLAIM_REVIEW
    assert "does not by itself establish" in result.explanation.lower()


def test_semantic_layer_inconclusive_observation_falls_back_to_layer_one(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    stub = StubAnalyzer(SemanticObservation())  # everything None -- inconclusive
    signal = ClaimEvidenceConsistencySignal(settings, semantic_analyzer=stub)

    result = signal.analyze(
        _context(settings, claim_reason_category="DAMAGED", baseline_result=_LEGIBLE)
    )

    assert result.signal_status == ClaimEvidenceStatus.CLAIM_REVIEW


def test_semantic_layer_not_consulted_for_wrong_product(tmp_path):
    """WRONG_PRODUCT/INCORRECT_ITEM go through SKU consistency, never the
    semantic layer -- even if an analyzer is registered and available."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    stub = StubAnalyzer(SemanticObservation(visible_damage=True))
    signal = ClaimEvidenceConsistencySignal(settings, semantic_analyzer=stub)
    sku = UpstreamSignalSummary("sku_consistency", "SKU_MATCH", 1.0)

    result = signal.analyze(
        _context(settings, claim_reason_category="WRONG_ITEM", baseline_result=_LEGIBLE, sku_result=sku)
    )

    assert result.signal_status == ClaimEvidenceStatus.CLAIM_CONSISTENT
    assert "semantic_observation" not in result.raw_signals.get("supporting_signals", {})


def test_unavailable_analyzer_is_never_called(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    stub = StubAnalyzer(SemanticObservation(visible_damage=True), available=False)
    signal = ClaimEvidenceConsistencySignal(settings, semantic_analyzer=stub)

    result = signal.analyze(
        _context(settings, claim_reason_category="DAMAGED", baseline_result=_LEGIBLE)
    )

    # Unavailable analyzer -> Layer 1 fallback, not the stub's observation.
    assert result.signal_status == ClaimEvidenceStatus.CLAIM_REVIEW


def test_signal_reports_error_status_never_crashes(tmp_path, monkeypatch):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)

    def _boom(*_args, **_kwargs):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr("app.signals.claim_evidence_consistency.classify_claim", _boom)

    result = signal.analyze(_context(settings, baseline_result=_LEGIBLE))

    assert result.signal_status == ClaimEvidenceStatus.ERROR
    assert result.signal_value is None


def test_never_states_fraud_outright(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = ClaimEvidenceConsistencySignal(settings)
    sku = UpstreamSignalSummary("sku_consistency", "SKU_MISMATCH", 0.1)

    result = signal.analyze(
        _context(settings, claim_reason_category="WRONG_ITEM", baseline_result=_LEGIBLE, sku_result=sku)
    )

    lowered = result.explanation.lower()
    for phrase in ("fraud detected", "fraud probability", "% fraud", "customer = fraudster", "customer is fraudulent"):
        assert phrase not in lowered

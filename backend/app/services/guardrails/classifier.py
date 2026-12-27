"""Toxicity classifier (unitary/toxic-bert), loaded once per process."""
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)

UNSAFE_INPUT_MESSAGE = "Your message contained content that violates our safety guidelines. Please rephrase your question."
UNSAFE_OUTPUT_MESSAGE = "The generated response violated our safety policies and could not be displayed."

_TOXIC_LABEL_HINTS = ("toxic", "hate", "obscene", "threat", "insult", "label_1", "bad")


class GuardrailsClassifier:
    def __init__(self, model_name: str | None = None, threshold: float | None = None):
        self.model_name = model_name or settings.GUARDRAILS_MODEL
        self.threshold = threshold if threshold is not None else settings.GUARDRAILS_THRESHOLD
        self._classifier = None

    @property
    def classifier(self):
        if self._classifier is None:
            try:
                from transformers import pipeline
                self._classifier = pipeline("text-classification", model=self.model_name, top_k=None)
            except Exception as exc:
                # Fail open so chat stays available; the warning makes the gap visible.
                logger.warning("Toxicity classifier unavailable (%s); toxicity checks disabled", exc)
                self._classifier = lambda text, **kwargs: [{"label": "clean", "score": 0.0}]
        return self._classifier

    def toxicity_score(self, text: str) -> float:
        if not text or not text.strip():
            return 0.0
        try:
            results = self.classifier(text[:2000], truncation=True)
        except Exception as exc:
            logger.warning("Toxicity classification failed: %s", exc)
            return 0.0
        return _max_toxic_score(results)

    def is_safe(self, text: str, threshold: float | None = None) -> bool:
        limit = threshold if threshold is not None else self.threshold
        return self.toxicity_score(text) < limit


def _max_toxic_score(results) -> float:
    """Handles both [{label, score}] and [[{label, score}, ...]] pipeline outputs."""
    if not results:
        return 0.0
    labels = results[0] if isinstance(results[0], list) else results
    best = 0.0
    for item in labels:
        label = str(item.get("label", "")).lower()
        if any(hint in label for hint in _TOXIC_LABEL_HINTS):
            best = max(best, float(item.get("score", 0.0)))
    return best


_classifier_instance: GuardrailsClassifier | None = None


def get_guardrails_classifier() -> GuardrailsClassifier:
    global _classifier_instance
    if _classifier_instance is None:
        _classifier_instance = GuardrailsClassifier()
    return _classifier_instance

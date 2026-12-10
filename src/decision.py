import math
from collections.abc import Callable

from .config import BASE_REVISION, MODEL_ID, MODEL_REVISION, POLICY
from .contract import Evidence


CRITERIA = {
    "cost_pressure": "A reported rise in costs or prices affecting grid infrastructure inputs.",
    "supply_constraint": "A documented physical shortage, capacity limit or increase in delivery times.",
    "other": "The excerpt lacks either signal, reports a decline, or gives insufficient evidence.",
}
QUESTION = {
    "type": "choice",
    "instructions": "Which procurement signal does this evidence explicitly report? Classify its content.",
    "criteria": CRITERIA,
}


class ModelResultError(RuntimeError):
    pass


def _answer(raw: dict) -> tuple[str, dict]:
    if not isinstance(raw, dict) or raw.get("truncated", False):
        raise ModelResultError("Model response is incomplete")
    answer = raw.get("answers")
    choice = answer.get("procurement") if isinstance(answer, dict) else None
    if not isinstance(choice, dict) or choice.get("type") != "choice":
        raise ModelResultError("Missing procurement choice")
    label, scores = choice.get("choice"), choice.get("probabilities")
    if not isinstance(label, str) or label not in CRITERIA or not isinstance(scores, dict) or set(scores) != set(CRITERIA):
        raise ModelResultError("Unexpected choice or probability labels")
    if any(type(p) not in (int, float) or not 0 <= p <= 1 for p in scores.values()):
        raise ModelResultError("Invalid classification probabilities")
    if not math.isclose(sum(scores.values()), 1.0, abs_tol=0.0002) or scores[label] != max(scores.values()):
        raise ModelResultError("Inconsistent classification probabilities")
    return label, scores


def _decision(source: Evidence, classify: Callable[[str], dict]) -> dict:
    state = f"Published on {source.published_at}\nTitle: {source.title}\nEvidence: {source.text}"
    label, probabilities = _answer(classify(state))
    return {
        "source_id": source.id,
        "url": source.url,
        "published_at": source.published_at,
        "sha256": source.fingerprint(),
        "label": label,
        "probabilities": probabilities,
    }


def analyze(evidence: list[Evidence], classifier: Callable[[str], dict]) -> dict:
    return {
        "version": 1,
        "policy": POLICY,
        "model": MODEL_ID,
        "revision": MODEL_REVISION,
        "base_revision": BASE_REVISION,
        "review_required": True,
        "decisions": [_decision(source, classifier) for source in evidence],
    }

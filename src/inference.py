from functools import partial

from .config import BASE_ID, BASE_REVISION, MODEL_ID, MODEL_REVISION, snapshot_path
from .decision import QUESTION


def _classify(model, tokenizer, state: str) -> dict:
    from kev.api import SystemOneRequest, to_answers, to_record
    from kev.model import admit

    request = SystemOneRequest(state=state, questions={"procurement": QUESTION})
    record, metadata = to_record(request)
    encoded = admit(model, tokenizer, record, truncate=False)
    raw_scores = [p.tolist() for p in model.probs(encoded)]
    return {"answers": to_answers(raw_scores, metadata), "truncated": encoded["state_truncated"]}


def load_classifier():
    import torch
    from kev.checkpoint import Checkpoint, LoadOptions

    checkpoint = Checkpoint(str(snapshot_path(MODEL_ID, MODEL_REVISION)))
    if checkpoint.meta.base != BASE_ID or checkpoint.meta.base_revision != BASE_REVISION:
        raise RuntimeError("Unexpected base model revision")
    # Resolve the pinned base directly so the offline Hub never writes a cache probe.
    checkpoint.meta.base = str(snapshot_path(BASE_ID, BASE_REVISION))
    tokenizer, model = checkpoint.load("cpu", LoadOptions(dtype=torch.bfloat16, backend="torch"))
    return partial(_classify, model, tokenizer)

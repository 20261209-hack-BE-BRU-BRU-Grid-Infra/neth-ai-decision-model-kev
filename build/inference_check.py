"""Exercise the production procurement classifier with an illustrative source."""

from time import monotonic

from src.contract import parse_request
from src.decision import analyze
from src.inference import load_classifier


def main():
    start = monotonic()
    classifier = load_classifier()
    loaded = monotonic()
    evidence = parse_request({"version": 1, "evidence": [{
        "id": "sandbox-bulletin",
        "title": "Illustrative transformer supply bulletin",
        "text": "The supplier reports that transformer delivery times increased from six to nine months.",
        "url": "https://example.org/sandbox-bulletin",
        "published_at": "2026-01-05",
    }]})
    result = analyze(evidence, classifier)
    decision = result["decisions"][0]
    if decision["source_id"] != evidence[0].id or not result["review_required"]:
        raise RuntimeError("Model result lost its evidence or review gate")
    print(f"Offline Kev {result['revision']} load {loaded-start:.1f}s, inference {monotonic()-loaded:.1f}s")
    print(f"Synthetic source {decision['label']} with scores {decision['probabilities']}", flush=True)


if __name__ == "__main__":
    main()

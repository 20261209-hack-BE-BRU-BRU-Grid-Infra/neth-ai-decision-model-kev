import asyncio
import json
import threading
import unittest
from unittest.mock import Mock

from src.server import MAX_BODY, create_app


DECISIONS = "/v1/decisions"
PAYLOAD = json.dumps({"version": 1, "evidence": [{
    "id": "material-index", "title": "Monthly bulletin", "text": "The index rose three points.",
    "url": "https://example.org/index", "published_at": "2026-12-01",
}]}).encode()
PREDICTION = {"answers": {"procurement": {
    "type": "choice", "choice": "cost_pressure",
    "probabilities": {"cost_pressure": 0.8, "supply_constraint": 0.1, "other": 0.1},
}}}


async def exchange(app, path, chunks=None, content_type=b"application/json"):
    body = [b""] if chunks is None else chunks
    incoming = iter((chunk, i < len(body) - 1) for i, chunk in enumerate(body))
    outgoing = []

    async def receive():
        chunk, more = next(incoming)
        return {"type": "http.request", "body": chunk, "more_body": more}

    async def send(event):
        outgoing.append(event)

    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1", "scheme": "http", "path": path, "query_string": b"",
        "raw_path": path.encode(), "root_path": "", "headers": [(b"content-type", content_type)],
        "method": "GET" if chunks is None else "POST", "client": ("127.0.0.1", 10000),
        "server": ("test", 80),
    }
    await app(scope, receive, send)
    start, *messages = outgoing
    return start["status"], json.loads(b"".join(msg["body"] for msg in messages))


async def wait_ready(app):
    async with asyncio.timeout(5):
        while (await exchange(app, "/health"))[0] != 200:
            await asyncio.sleep(0.01)


class DecisionHttpTests(unittest.IsolatedAsyncioTestCase):
    async def test_liveness_remains_available_while_model_loads(self):
        release = threading.Event()

        def load():
            if not release.wait(5):
                raise TimeoutError("test loader timed out")
            return Mock(return_value=PREDICTION)

        app = create_app(load)
        async with app.router.lifespan_context(app):
            try:
                self.assertEqual(await exchange(app, "/health/live"), (200, {"status": "alive"}))
                self.assertEqual((await exchange(app, "/health"))[0], 503)
                self.assertEqual(await exchange(app, DECISIONS, [PAYLOAD]), (503, {"error": "model_unavailable"}))
            finally:
                release.set()
            await wait_ready(app)
            _, health = await exchange(app, "/health")
            self.assertEqual(health["status"], "ready")
            self.assertTrue(health["revision"])

    async def test_failed_model_load_keeps_readiness_unavailable(self):
        attempted = threading.Event()

        def load():
            attempted.set()
            raise RuntimeError("test loader failed")

        app = create_app(load)
        async with app.router.lifespan_context(app):
            self.assertTrue(await asyncio.to_thread(attempted.wait, 5))
            status, data = await exchange(app, "/health")
            self.assertEqual((status, data["status"]), (503, "unavailable"))

    async def test_accepts_json_split_across_http_chunks(self):
        classifier = Mock(return_value=PREDICTION)
        app = create_app(lambda: classifier)
        async with app.router.lifespan_context(app):
            await wait_ready(app)
            status, data = await exchange(app, DECISIONS, [PAYLOAD[:29], PAYLOAD[29:]], b"application/json; charset=utf-8")
            self.assertEqual(status, 200)
            self.assertIs(data["review_required"], True)
            self.assertEqual(data["decisions"][0]["source_id"], "material-index")
            classifier.assert_called_once()

    async def test_rejects_malformed_payloads_before_classification(self):
        classifier = Mock(return_value=PREDICTION)
        app = create_app(lambda: classifier)
        cases = [
            ([b"{}"], b"application/json", 422), ([b"{"], b"application/json", 422),
            ([b"\xff"], b"application/json", 422), ([PAYLOAD], b"text/plain", 415),
            ([b" " * MAX_BODY, b"x"], b"application/json", 413),
        ]
        async with app.router.lifespan_context(app):
            await wait_ready(app)
            for chunks, content_type, expected in cases:
                with self.subTest(status=expected):
                    self.assertEqual((await exchange(app, DECISIONS, chunks, content_type))[0], expected)
            classifier.assert_not_called()

    async def test_inference_failure_returns_503_and_releases_capacity(self):
        classifier = Mock(side_effect=[RuntimeError("failed model test"), PREDICTION])
        app = create_app(lambda: classifier)
        async with app.router.lifespan_context(app):
            await wait_ready(app)
            response = await exchange(app, DECISIONS, [PAYLOAD])
            self.assertEqual(response, (503, {"error": "classification_unavailable"}))
            self.assertEqual((await exchange(app, DECISIONS, [PAYLOAD]))[0], 200)

    async def test_cancelled_request_holds_capacity_until_inference_finishes(self):
        started = threading.Event()
        release = threading.Event()

        def classify(state):
            started.set()
            if not release.wait(5):
                raise TimeoutError("test classifier timed out")
            return PREDICTION

        app = create_app(lambda: classify)
        async with app.router.lifespan_context(app):
            await wait_ready(app)
            first = asyncio.create_task(exchange(app, DECISIONS, [PAYLOAD]))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 5))
                first.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await first
                self.assertEqual(await exchange(app, DECISIONS, [PAYLOAD]), (429, {"error": "model_busy"}))
            finally:
                release.set()
            async with asyncio.timeout(5):
                while True:
                    status, _ = await exchange(app, DECISIONS, [PAYLOAD])
                    if status != 429:
                        break
                    await asyncio.sleep(0.01)
            self.assertEqual(status, 200)

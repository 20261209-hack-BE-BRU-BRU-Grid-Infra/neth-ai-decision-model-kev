import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from urllib.parse import urlsplit


MAX_SOURCES = 6
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True)
class Evidence:
    id: str
    title: str
    text: str
    url: str
    published_at: str

    def fingerprint(self) -> str:
        canonical = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return sha256(canonical.encode("utf-8")).hexdigest()


def _text(value: object, field: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Invalid {field}")
    if any(ord(c) < 32 and c not in "\t\r\n" for c in value):
        raise ValueError(f"Invalid control character in {field}")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"Invalid Unicode in {field}") from exc
    return value


def _url(value: str) -> str:
    if "\\" in value or any(c.isspace() or ord(c) == 127 for c in value):
        raise ValueError("Invalid evidence URL")
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None:
        raise ValueError("Expected an HTTPS evidence URL without credentials")
    if parts.port == 0:
        raise ValueError("Invalid evidence URL port")
    return value


def _source(value: object) -> Evidence:
    fields = {"id", "title", "text", "url", "published_at"}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("Each evidence entry needs id, title, text, url and published_at")
    identifier = _text(value["id"], "id", 128)
    if not ID.fullmatch(identifier):
        raise ValueError("Invalid evidence id")
    published_at = _text(value["published_at"], "published_at", 10)
    if not DATE.fullmatch(published_at):
        raise ValueError("Expected a publication date in YYYY-MM-DD")
    date.fromisoformat(published_at)
    return Evidence(
        identifier, _text(value["title"], "title", 240), _text(value["text"], "text", 2000),
        _url(_text(value["url"], "url", 2048)), published_at,
    )


def parse_request(payload: object) -> list[Evidence]:
    if not isinstance(payload, dict) or set(payload) != {"version", "evidence"}:
        raise ValueError("A decision request needs version and evidence")
    if type(payload["version"]) is not int or payload["version"] != 1:
        raise ValueError("Only schema version 1 is supported")
    entries = payload["evidence"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_SOURCES:
        raise ValueError(f"Supply between 1 and {MAX_SOURCES} evidence entries")
    sources = [_source(entry) for entry in entries]
    if len({source.id for source in sources}) != len(sources):
        raise ValueError("Evidence ids must be unique")
    return sources

import os
from dataclasses import dataclass
from pathlib import Path


MODEL_ID = "jaredpalmer/kev-0.8b"
MODEL_REVISION = "bf75a6a8848ea6960ff2ed108d9ed44c2941174f"
BASE_REVISION = "dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68"
BASE_ID = "Qwen/Qwen3.5-0.8B-Base"
POLICY = "procurement-signal-v1"


def snapshot_path(repo: str, revision: str) -> Path:
    cache = Path(os.environ.get("HF_HOME", "/opt/model-cache"))
    return cache / "hub" / f"models--{repo.replace('/', '--')}" / "snapshots" / revision


@dataclass(frozen=True)
class Config:
    host: str
    port: int

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            host=os.environ.get("HOST", "0.0.0.0"),
            port=int(os.environ.get("PORT", "8080")),
        )

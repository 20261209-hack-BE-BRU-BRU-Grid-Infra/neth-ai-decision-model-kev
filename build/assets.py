"""Assemble the immutable CPU inference runtime inside the remote image build."""

import hashlib
from pathlib import Path
import shutil
from urllib.request import urlopen

from huggingface_hub import snapshot_download


KEV_SOURCE = "799b730ac52de0933323fadb5174f7e639e52242"
SOURCE_ORIGIN = "https://raw.githubusercontent.com/jaredpalmer/kev"
SOURCE_FILES = {
    "LICENSE": "6b08bb37982c233aa12bcbdf19106da12f3f4fcf800773ea42e28ebeddd34fb8",
    "kev/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "kev/model.py": "2ff3b2e67c048e3bc5a0d1a32aafe50804ed315a5564fce06bb4b95697c5271c",
    "kev/checkpoint.py": "02062399977ee0da316dd52e03a79fa5e10134aa49c0b5ed801598c52042dc32",
    "kev/api.py": "2261186f0600aa1ff1425c6b7c2a305922e77c14e7d3021e62aaaba4bd5ead06",  # gitleaks:allow public file SHA-256
    "kev/cuda_graphs.py": "5ce84f0e4e5ad2177314ed3ecc9564d45d14ad9eb422e0fb079c9e1cbbb011b6",
}

ADAPTER = "jaredpalmer/kev-0.8b"
ADAPTER_REVISION = "bf75a6a8848ea6960ff2ed108d9ed44c2941174f"
BASE = "Qwen/Qwen3.5-0.8B-Base"
BASE_REVISION = "dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68"
WEIGHT_HASHES = {
    "adapter_model.safetensors": "9b908623acb162118575f4e7a94524f9c139c335be4bfb74d6cfceca01e1885a",
    "head.pt": "f400bd12802b2b105ae45d6b03774a158a3db4fccff42413734ddca2e5c920b6",
    "model.safetensors-00001-of-00001.safetensors": "c2b1e5a17d9c1e27685d92ed9b382911ebb99955ecd89052d1721241adfbab6c",
}


def fetch_runtime(destination):
    for name, expected in SOURCE_FILES.items():
        with urlopen(f"{SOURCE_ORIGIN}/{KEV_SOURCE}/{name}", timeout=60) as response:
            content = response.read(2_000_000)
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"Source digest mismatch for {name}")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)


def fetch_snapshot(repo, revision, patterns):
    path = Path(snapshot_download(repo, revision=revision, allow_patterns=patterns, max_workers=3))
    if path.name != revision:
        raise ValueError(f"Unexpected revision for {repo}")
    return path


def check_weight(path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != WEIGHT_HASHES[path.name]:
        raise ValueError(f"Weight digest mismatch for {path.name}")


def main():
    runtime = Path("/opt/kev")
    fetch_runtime(runtime)
    adapter = fetch_snapshot(ADAPTER, ADAPTER_REVISION, ["adapter*", "head.pt", "README.md", "provenance.json"])
    base = fetch_snapshot(BASE, BASE_REVISION, ["*.json", "*.txt", "*.safetensors", "LICENSE", "README.md"])
    for name in WEIGHT_HASHES:
        check_weight((base if name.startswith("model.") else adapter) / name)
    notices = runtime / "licenses"
    notices.mkdir(exist_ok=True)
    shutil.copy(base / "LICENSE", notices / "Qwen-LICENSE")
    shutil.copy(adapter / "README.md", notices / "Kev-model-card.md")
    shutil.copy(base / "README.md", notices / "Qwen-model-card.md")


if __name__ == "__main__":
    main()

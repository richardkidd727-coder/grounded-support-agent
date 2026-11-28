"""Vercel build step: bundle the embedding model with the function.

Runs after Vercel installs the dependencies (`[tool.vercel.scripts] build` in pyproject.toml).
Downloads bge-small-en-v1.5 once and copies it into `model_cache/` as plain files: the hub
cache stores files as symlinks, which a function bundle may not preserve. At runtime `app.py`
points fastembed straight at that folder, so a cold start never downloads anything.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastembed import TextEmbedding  # noqa: E402

from support_agent.config import Settings  # noqa: E402

MODEL_DIR = ROOT / "model_cache"


def main() -> None:
    model = Settings.model_fields["embedding_model"].default
    with tempfile.TemporaryDirectory() as cache:
        TextEmbedding(model_name=model, cache_dir=cache)
        snapshot = next(Path(cache).glob("models--*/snapshots/*"))
        shutil.rmtree(MODEL_DIR, ignore_errors=True)
        shutil.copytree(snapshot, MODEL_DIR)  # follows the symlinks: real files
    TextEmbedding(model_name=model, specific_model_path=str(MODEL_DIR)).embed(["check"])
    size = sum(f.stat().st_size for f in MODEL_DIR.iterdir())
    print(f"vercel build: {model} bundled in {MODEL_DIR.name}/ ({size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()

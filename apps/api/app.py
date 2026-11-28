"""Vercel entrypoint: the API as a Python function (auto-detected as `app.py` -> `app`).

* Imports the package from `src/` directly, so paths derived from the source tree (knowledge
  base, migrations) are the same as in the repo.
* Uses the embedding model the build step bundled (scripts/vercel_build.py). If it is missing,
  falls back to downloading it into /tmp, the only writable directory, on a cold start.
* Database setup is not done here: a function has no boot phase to run it in. Run
  `uv run db-prepare` against the database once, and after changing the knowledge base.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

_bundled = ROOT / "model_cache"
if any(_bundled.glob("*.onnx")):
    os.environ.setdefault("EMBEDDING_MODEL_PATH", str(_bundled))
# Writable even when the bundled model is used: fastembed creates its cache directory on every
# load, and the deployment itself is read-only.
os.environ.setdefault("EMBEDDING_CACHE_DIR", "/tmp/fastembed")  # noqa: S108
os.environ.setdefault("HF_HOME", "/tmp/huggingface")  # noqa: S108 - home is read-only

from support_agent.main import app  # noqa: E402

__all__ = ["app"]

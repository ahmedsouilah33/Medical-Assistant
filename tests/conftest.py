"""Charge l'environnement avant l'import de `main` (clé Groq requise au lifespan)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

_root = Path(__file__).resolve().parents[1]
load_dotenv(_root / ".env", override=False)

os.environ.setdefault("GROQ_API_KEY", os.environ.get("GROQ_API_KEY") or "pytest-placeholder-key")

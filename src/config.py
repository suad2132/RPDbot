"""Загрузка config/app.yaml."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_config() -> dict:
    cfg = yaml.safe_load((ROOT / "config" / "app.yaml").read_text(encoding="utf-8"))
    for key in ("knowledge_base_dir", "vector_db_dir", "system_prompt_file"):
        cfg[key] = ROOT / cfg[key]
    return cfg

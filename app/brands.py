"""Per-brand tone, languages and allowed actions. Edit brands.json to change them."""
import json
from pathlib import Path

_CONFIG = json.loads((Path(__file__).parent / "brands.json").read_text())


def brand_config(name: str | None) -> dict:
    return {**_CONFIG["default"], **_CONFIG.get(name or "", {})}


def all_brands() -> dict:
    return {name: brand_config(name) for name in _CONFIG}

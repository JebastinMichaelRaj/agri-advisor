"""Loads and sanity-checks the JSON knowledge base in app/data."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class ReferenceData:
    soils: dict
    seasons: dict
    irrigation: dict
    crops: list
    locations: dict   # keyed by lower-case city name

    def find_location(self, name: str) -> dict | None:
        """Match 'Pune' or 'Pune, IN'. Other country codes do not match."""
        parts = [part.strip().lower() for part in name.split(",")]
        entry = self.locations.get(parts[0])
        if entry and all(p in (entry["state"].lower(), "in", "india") for p in parts[1:]):
            return entry
        return None

    def season_for_month(self, month: int) -> str:
        return next(key for key, info in self.seasons.items() if month in info["months"])


def _read(name: str) -> dict:
    with open(DATA_DIR / name, encoding="utf-8") as handle:
        return json.load(handle)


def _validate_crops(crops: list, soils: dict, seasons: dict) -> None:
    """Fail at start-up, with a clear message, if someone edits crops.json badly."""
    seen = set()
    for crop in crops:
        cid = crop["id"]
        if cid in seen:
            raise ValueError(f"crops.json: duplicate id '{cid}'")
        seen.add(cid)
        for key in ("soils_preferred", "soils_tolerated"):
            unknown = set(crop[key]) - set(soils)
            if unknown:
                raise ValueError(f"crops.json: {cid}.{key} has unknown soils {sorted(unknown)}")
        for key in ("seasons_primary", "seasons_secondary"):
            unknown = set(crop[key]) - set(seasons)
            if unknown:
                raise ValueError(f"crops.json: {cid}.{key} has unknown seasons {sorted(unknown)}")
        for key in ("water_mm", "temp_c"):
            values = crop[key]
            if len(values) != 4 or values != sorted(values):
                raise ValueError(f"crops.json: {cid}.{key} must be 4 ascending numbers")


def load_reference_data() -> ReferenceData:
    options = _read("options.json")
    crops = _read("crops.json")["crops"]
    _validate_crops(crops, options["soils"], options["seasons"])
    locations = {item["name"].lower(): item for item in _read("locations.json")["locations"]}
    return ReferenceData(
        soils=options["soils"],
        seasons=options["seasons"],
        irrigation=options["irrigation"],
        crops=crops,
        locations=locations,
    )

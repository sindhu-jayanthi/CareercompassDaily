from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_yaml(relative_path: str) -> dict:
    path = ROOT / relative_path
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def load_profile() -> dict:
    return load_yaml("config/profile.yaml")


def load_regions() -> dict:
    return load_yaml("config/regions.yaml")


def load_region(region: str) -> dict:
    regions = load_regions()
    if region not in regions:
        supported = ", ".join(regions)
        raise ValueError(f"Unsupported region: {region}. Choose from: {supported}")
    config = dict(regions[region])
    config["key"] = region
    return config

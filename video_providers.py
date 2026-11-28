"""Comparatif local des coûts d'animation SYNORA.

Ce module ne contacte aucun fournisseur et ne déclenche aucune génération.
Les tarifs sont des estimations publiques relevées le 28 novembre 2026.
"""
from dataclasses import dataclass
from math import ceil


@dataclass(frozen=True)
class Provider:
    key: str
    label: str
    usd_per_second: float
    max_clip_seconds: int | None
    note: str


PROVIDERS = {
    "wan_fal_5b": Provider(
        key="wan_fal_5b",
        label="Wan 2.2 5B via fal.ai",
        usd_per_second=0.03,
        max_clip_seconds=5,
        note="Tarif public affiché : 0,15 USD par clip jusqu'à 5 s, 720p.",
    ),
    "ltx_2_3_fast": Provider(
        key="ltx_2_3_fast",
        label="LTX-2.3 Fast",
        usd_per_second=0.03,
        max_clip_seconds=None,
        note="Tarif public image-to-video : 0,03 USD/s en 720p.",
    ),
    "wan_fal_a14b": Provider(
        key="wan_fal_a14b",
        label="Wan 2.2 A14B via fal.ai",
        usd_per_second=0.08,
        max_clip_seconds=None,
        note="Tarif public image-to-video : 0,08 USD/s en 720p.",
    ),
}

# Kling is listed for comparison, but no reliable directly comparable
# public unit price was established for this project's intended workflow.
QUOTE_REQUIRED = {
    "kling": "Tarif API à confirmer selon modèle, résolution et forfait.",
}


def estimate_cost(provider_key: str, duration_minutes: int) -> dict:
    """Return a conservative estimate; this function never makes API calls."""
    if duration_minutes not in (1, 3, 5):
        raise ValueError("La durée doit être de 1, 3 ou 5 minutes.")
    if provider_key not in PROVIDERS:
        raise ValueError(f"Fournisseur non tarifé ou inconnu : {provider_key}")

    provider = PROVIDERS[provider_key]
    requested_seconds = duration_minutes * 60
    if provider.max_clip_seconds:
        clips = ceil(requested_seconds / provider.max_clip_seconds)
        billed_seconds = clips * provider.max_clip_seconds
    else:
        clips = None
        billed_seconds = requested_seconds

    return {
        "provider": provider.label,
        "duration_minutes": duration_minutes,
        "requested_seconds": requested_seconds,
        "estimated_billed_seconds": billed_seconds,
        "estimated_clips": clips,
        "estimated_usd": round(billed_seconds * provider.usd_per_second, 2),
        "note": provider.note,
        "api_calls_made": False,
        "payment_triggered": False,
    }


def compare_costs(duration_minutes: int) -> list[dict]:
    """Return estimates sorted from lowest to highest; no provider is called."""
    estimates = [estimate_cost(key, duration_minutes) for key in PROVIDERS]
    return sorted(estimates, key=lambda item: item["estimated_usd"])

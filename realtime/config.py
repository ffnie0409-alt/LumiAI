from dataclasses import dataclass
from typing import Dict


@dataclass
class RealtimeProfile:
    name: str
    frame_interval_ms: int
    preview_max_size: int
    denoise_strength: float
    detail_strength: float


PROFILES: Dict[str, RealtimeProfile] = {
    "high": RealtimeProfile("高档", 90, 896, 1.0, 1.15),
    "medium": RealtimeProfile("中档", 130, 768, 0.85, 1.0),
    "low": RealtimeProfile("低档", 180, 640, 0.75, 0.9),
}


AUTO_PROFILE_ORDER = ["high", "medium", "low"]

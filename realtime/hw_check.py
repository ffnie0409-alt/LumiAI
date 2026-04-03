import platform
from typing import Dict, Optional


def detect_hardware_profile() -> Dict[str, Optional[str]]:
    """轻量硬件检测（不依赖 torch/cuda），返回建议档位。"""
    machine = platform.machine().lower()
    system = platform.system().lower()

    profile = "low"
    reason = "未检测到独显信息，默认低档"

    # 简化策略：Apple Silicon 默认中档，x86_64 默认低档
    if system == "darwin" and ("arm" in machine or "apple" in machine):
        profile = "medium"
        reason = "检测到 Apple Silicon，建议中档"

    return {
        "system": system,
        "machine": machine,
        "profile": profile,
        "reason": reason,
    }

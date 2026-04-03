from dataclasses import dataclass
from typing import Optional


@dataclass
class FramePacket:
    frame_rgb: object
    timestamp_ms: int


class LatestFrameBuffer:
    """只保留最新帧，避免任务堆积。"""

    def __init__(self):
        self._latest: Optional[FramePacket] = None

    def push(self, packet: FramePacket):
        self._latest = packet

    def pop_latest(self) -> Optional[FramePacket]:
        packet = self._latest
        self._latest = None
        return packet

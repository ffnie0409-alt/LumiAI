from typing import Optional

from PIL import ImageGrab


class ScreenRegionCapture:
    """屏幕区域采集（x, y, w, h）。"""

    def __init__(self):
        self.region: Optional[tuple] = None

    def set_region(self, x: int, y: int, w: int, h: int):
        self.region = (x, y, x + w, y + h)

    def grab_rgb(self):
        if not self.region:
            return None
        img = ImageGrab.grab(bbox=self.region)
        return img.convert('RGB')

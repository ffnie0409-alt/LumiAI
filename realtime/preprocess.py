from typing import Optional

from PIL import Image, ImageChops, ImageFilter, ImageOps


class RealtimePreprocessor:
    def __init__(self):
        self.prev_gray: Optional[Image.Image] = None

    def build_conditions(self, frame_rgb: Image.Image):
        gray = ImageOps.grayscale(frame_rgb)
        if self.prev_gray is None:
            diff = Image.new('L', gray.size, 0)
        else:
            diff = ImageChops.difference(gray, self.prev_gray)

        roi_mask = diff.point(lambda p: 255 if p > 12 else 0)
        self.prev_gray = gray

        line_map = gray.filter(ImageFilter.FIND_EDGES)
        color_map = frame_rgb
        return line_map, color_map, roi_mask

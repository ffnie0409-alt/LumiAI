from PIL import Image, ImageEnhance


class LocalRealtimeEngine:
    """本地实时渲染占位引擎：先用图像增强模拟，后续可替换为真实AI推理。"""

    def render_preview(self, color_map: Image.Image, detail_strength: float = 1.0) -> Image.Image:
        sharp = ImageEnhance.Sharpness(color_map).enhance(1.2 * detail_strength)
        contrast = ImageEnhance.Contrast(sharp).enhance(1.08)
        return contrast

    def render_hq(self, color_map: Image.Image) -> Image.Image:
        sharp = ImageEnhance.Sharpness(color_map).enhance(1.35)
        contrast = ImageEnhance.Contrast(sharp).enhance(1.12)
        return contrast

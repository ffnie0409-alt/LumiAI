import argparse
import csv
import json
import os
from dataclasses import dataclass, asdict
from typing import Dict, List, Tuple

from PIL import Image, ImageOps


Point = Tuple[float, float]


@dataclass
class BodySpec:
    bust_cm: float
    waist_cm: float
    hip_cm: float
    shoulder_cm: float
    height_cm: float


@dataclass
class PatternParams:
    garment_length_cm: float
    chest_width_cm: float
    waist_width_cm: float
    hip_width_cm: float
    shoulder_width_cm: float
    neck_width_cm: float
    neck_depth_front_cm: float
    neck_depth_back_cm: float
    armhole_depth_cm: float
    sleeve_length_cm: float
    sleeve_opening_cm: float
    ease_cm: float


SIZE_ORDER = ["XS", "S", "M", "L", "XL", "2XL"]
BASE_SIZE = "M"
# 国内女装上装（针织/梭织常规款）MVP放码步长（每跳一码）
GRADE_RULE_PER_STEP = {
    "chest_width_cm": 2.0,
    "waist_width_cm": 1.8,
    "hip_width_cm": 2.0,
    "shoulder_width_cm": 0.4,
    "garment_length_cm": 0.8,
    "sleeve_length_cm": 0.6,
    "sleeve_opening_cm": 0.3,
    "armhole_depth_cm": 0.35,
    "neck_width_cm": 0.2,
    "neck_depth_front_cm": 0.15,
    "neck_depth_back_cm": 0.1,
}


def _extract_silhouette_bbox(image_path: str, white_threshold: int = 242) -> Dict[str, float]:
    """提取服装主体包围盒（假设背景偏白）。返回归一化比例。"""
    img = Image.open(image_path).convert("RGB")
    gray = ImageOps.grayscale(img)
    w, h = gray.size
    px = gray.load()

    min_x, min_y = w, h
    max_x, max_y = -1, -1

    for y in range(h):
        for x in range(w):
            if px[x, y] < white_threshold:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y

    if max_x < 0 or max_y < 0:
        # 背景分割失败时给保守兜底
        min_x, max_x = int(0.25 * w), int(0.75 * w)
        min_y, max_y = int(0.12 * h), int(0.9 * h)

    bbox_w = max(1, max_x - min_x)
    bbox_h = max(1, max_y - min_y)

    return {
        "img_w": w,
        "img_h": h,
        "x0": min_x,
        "y0": min_y,
        "x1": max_x,
        "y1": max_y,
        "bbox_w": bbox_w,
        "bbox_h": bbox_h,
        "width_ratio": bbox_w / float(w),
        "height_ratio": bbox_h / float(h),
    }


def _extract_binary_mask(image_path: str, white_threshold: int = 242):
    img = Image.open(image_path).convert("L")
    w, h = img.size
    data = img.load()
    mask = [[0] * w for _ in range(h)]
    for y in range(h):
        row = mask[y]
        for x in range(w):
            row[x] = 1 if data[x, y] < white_threshold else 0
    return mask, w, h


def _sample_half_width_profile(mask, w: int, h: int) -> Dict[str, float]:
    """从二值掩码抽样身体关键高度横向宽度（归一化到全图宽）。"""
    y_keys = {
        "shoulder": 0.18,
        "chest": 0.32,
        "waist": 0.54,
        "hip": 0.74,
        "hem": 0.92,
        "neck": 0.08,
    }

    result = {}
    for key, ratio in y_keys.items():
        y = max(0, min(h - 1, int(h * ratio)))
        xs = [x for x, v in enumerate(mask[y]) if v == 1]
        if not xs:
            result[key] = 0.0
            continue
        width = (max(xs) - min(xs)) / float(max(1, w))
        result[key] = width / 2.0

    return result


def infer_style_observation(image_path: str) -> Dict[str, float]:
    """从款式图提取版型观察量，用于参数化版型拟合。"""
    mask, w, h = _extract_binary_mask(image_path)
    prof = _sample_half_width_profile(mask, w, h)

    chest = max(1e-6, prof.get("chest", 0.0))
    obs = {
        "neck_to_chest": min(1.2, max(0.2, prof.get("neck", chest * 0.6) / chest)),
        "waist_to_chest": min(1.4, max(0.5, prof.get("waist", chest) / chest)),
        "hip_to_chest": min(1.6, max(0.6, prof.get("hip", chest) / chest)),
        "hem_to_chest": min(1.8, max(0.6, prof.get("hem", chest) / chest)),
        "shoulder_to_chest": min(1.3, max(0.5, prof.get("shoulder", chest) / chest)),
    }
    obs["raw_profile"] = prof
    obs["anchor_points"] = _extract_anchor_points(mask, w, h)
    return obs


def _extract_anchor_points(mask, w: int, h: int) -> Dict[str, Dict[str, float]]:
    rows = [y for y in range(h) if any(mask[y])]
    if not rows:
        return {}
    y_top = min(rows)
    y_bottom = max(rows)
    body_h = max(1, y_bottom - y_top)

    anchors = {
        "meta": {
            "top_y": y_top / float(max(1, h)),
            "bottom_y": y_bottom / float(max(1, h)),
            "body_height": body_h / float(max(1, h)),
        }
    }
    y_map = {
        "shoulder": 0.14,
        "chest": 0.28,
        "waist": 0.52,
        "hip": 0.72,
        "hem": 0.96,
    }

    for k, r in y_map.items():
        y = max(y_top, min(y_bottom, int(y_top + body_h * r)))
        xs = [x for x, v in enumerate(mask[y]) if v == 1]
        if not xs:
            continue
        left = min(xs) / float(max(1, w))
        right = max(xs) / float(max(1, w))
        anchors[k] = {
            "y": y / float(max(1, h)),
            "left": left,
            "right": right,
            "width": right - left,
        }

    # 在顶部到肩线范围内寻找最窄行，近似领口最低点
    shoulder_y = int(y_top + body_h * 0.18)
    neck_candidate_y = y_top
    neck_min_width = 1e9
    for y in range(y_top, max(y_top + 1, shoulder_y)):
        xs = [x for x, v in enumerate(mask[y]) if v == 1]
        if not xs:
            continue
        ww = max(xs) - min(xs)
        if ww < neck_min_width:
            neck_min_width = ww
            neck_candidate_y = y
    anchors["neck"] = {
        "y": neck_candidate_y / float(max(1, h)),
        "width": max(0.0, neck_min_width / float(max(1, w))) if neck_min_width < 1e9 else 0.0,
    }

    return anchors


def _params_to_shape_ratios(params: PatternParams) -> Dict[str, float]:
    chest = max(1e-6, params.chest_width_cm)
    return {
        "neck_to_chest": params.neck_width_cm / chest,
        "waist_to_chest": params.waist_width_cm / chest,
        "hip_to_chest": params.hip_width_cm / chest,
        "hem_to_chest": params.hip_width_cm / chest,
        "shoulder_to_chest": params.shoulder_width_cm / chest,
    }


def _params_to_structure_targets(params: PatternParams) -> Dict[str, float]:
    length = max(1e-6, params.garment_length_cm)
    return {
        "neck_depth_front_ratio": params.neck_depth_front_cm / length,
        "armhole_depth_ratio": params.armhole_depth_cm / length,
    }


def build_fit_report(style_obs: Dict[str, float], before_params: PatternParams, after_params: PatternParams) -> Dict[str, Dict[str, float]]:
    target = {
        "neck_to_chest": style_obs.get("neck_to_chest", 0.0),
        "waist_to_chest": style_obs.get("waist_to_chest", 0.0),
        "hip_to_chest": style_obs.get("hip_to_chest", 0.0),
        "hem_to_chest": style_obs.get("hem_to_chest", 0.0),
        "shoulder_to_chest": style_obs.get("shoulder_to_chest", 0.0),
    }
    before = _params_to_shape_ratios(before_params)
    after = _params_to_shape_ratios(after_params)

    detail = {}
    before_err_sum = 0.0
    after_err_sum = 0.0
    count = 0
    for k, t in target.items():
        be = abs(before.get(k, 0.0) - t)
        ae = abs(after.get(k, 0.0) - t)
        detail[k] = {
            "target": round(t, 4),
            "before": round(before.get(k, 0.0), 4),
            "after": round(after.get(k, 0.0), 4),
            "before_abs_err": round(be, 4),
            "after_abs_err": round(ae, 4),
        }
        before_err_sum += be
        after_err_sum += ae
        count += 1

    anchors = style_obs.get("anchor_points", {}) if isinstance(style_obs, dict) else {}
    meta = anchors.get("meta", {}) if isinstance(anchors, dict) else {}
    structure_target = {
        "neck_depth_front_ratio": 0.0,
        "armhole_depth_ratio": 0.0,
    }
    if isinstance(meta, dict):
        top_y = float(meta.get("top_y", 0.0))
        body_h = float(meta.get("body_height", 1.0))
        neck_y = float((anchors.get("neck") or {}).get("y", top_y))
        armhole_y = float((anchors.get("chest") or {}).get("y", top_y + body_h * 0.3))
        if body_h > 1e-6:
            structure_target["neck_depth_front_ratio"] = max(0.0, min(0.45, (neck_y - top_y) / body_h))
            structure_target["armhole_depth_ratio"] = max(0.0, min(0.7, (armhole_y - top_y) / body_h))

    before_struct = _params_to_structure_targets(before_params)
    after_struct = _params_to_structure_targets(after_params)

    structure_detail = {}
    struct_before_sum = 0.0
    struct_after_sum = 0.0
    struct_cnt = 0
    for k, t in structure_target.items():
        be = abs(before_struct.get(k, 0.0) - t)
        ae = abs(after_struct.get(k, 0.0) - t)
        structure_detail[k] = {
            "target": round(t, 4),
            "before": round(before_struct.get(k, 0.0), 4),
            "after": round(after_struct.get(k, 0.0), 4),
            "before_abs_err": round(be, 4),
            "after_abs_err": round(ae, 4),
        }
        struct_before_sum += be
        struct_after_sum += ae
        struct_cnt += 1

    return {
        "detail": detail,
        "before_mae": round(before_err_sum / max(1, count), 4),
        "after_mae": round(after_err_sum / max(1, count), 4),
        "improvement": round((before_err_sum - after_err_sum) / max(1, count), 4),
        "structure_detail": structure_detail,
        "structure_before_mae": round(struct_before_sum / max(1, struct_cnt), 4),
        "structure_after_mae": round(struct_after_sum / max(1, struct_cnt), 4),
        "structure_improvement": round((struct_before_sum - struct_after_sum) / max(1, struct_cnt), 4),
    }


def apply_style_fit(base_params: PatternParams, style_obs: Dict[str, float], fit_strength: float = 0.45) -> PatternParams:
    """根据款式轮廓特征对基码参数做拟合，提升款图一致性。"""
    f = max(0.0, min(1.0, fit_strength))
    p = asdict(base_params)

    chest = p["chest_width_cm"]
    target_waist = chest * style_obs.get("waist_to_chest", 1.0)
    target_hip = chest * style_obs.get("hip_to_chest", 1.0)
    target_shoulder = chest * style_obs.get("shoulder_to_chest", 0.7)
    target_neck = chest * style_obs.get("neck_to_chest", 0.4)

    # 结构安全夹紧，避免异常观测把版型拉爆
    target_waist = max(chest * 0.72, min(chest * 1.08, target_waist))
    target_hip = max(chest * 0.82, min(chest * 1.20, target_hip))
    target_shoulder = max(chest * 0.58, min(chest * 0.88, target_shoulder))
    target_neck = max(chest * 0.20, min(chest * 0.38, target_neck))

    p["waist_width_cm"] = round((1 - f) * p["waist_width_cm"] + f * target_waist, 2)
    p["hip_width_cm"] = round((1 - f) * p["hip_width_cm"] + f * target_hip, 2)
    p["shoulder_width_cm"] = round((1 - f) * p["shoulder_width_cm"] + f * target_shoulder, 2)
    p["neck_width_cm"] = round((1 - f) * p["neck_width_cm"] + f * target_neck, 2)

    # 领深与袖窿做结构点拟合（基于锚点高度）
    anchors = style_obs.get("anchor_points", {}) if isinstance(style_obs, dict) else {}
    meta = anchors.get("meta", {}) if isinstance(anchors, dict) else {}
    top_y = float(meta.get("top_y", 0.0))
    body_h = float(meta.get("body_height", 1.0))
    neck_y = float((anchors.get("neck") or {}).get("y", top_y))
    armhole_y = float((anchors.get("chest") or {}).get("y", top_y + body_h * 0.3))

    neck_depth_ratio_target = 0.18
    armhole_depth_ratio_target = 0.30
    if body_h > 1e-6:
        neck_depth_ratio_target = max(0.05, min(0.42, (neck_y - top_y) / body_h))
        armhole_depth_ratio_target = max(0.16, min(0.62, (armhole_y - top_y) / body_h))

    p["neck_depth_front_cm"] = round(max(3.0, (1 - f) * p["neck_depth_front_cm"] + f * p["garment_length_cm"] * neck_depth_ratio_target), 2)
    p["neck_depth_back_cm"] = round(max(1.2, p["neck_depth_front_cm"] * 0.42), 2)
    p["armhole_depth_cm"] = round(max(10.0, (1 - f) * p["armhole_depth_cm"] + f * p["garment_length_cm"] * armhole_depth_ratio_target), 2)

    return PatternParams(**p)


def infer_pattern_params(body: BodySpec, silhouette: Dict[str, float], fabric_weight_gsm: float = 180.0) -> PatternParams:
    """从模特体型 + 图像轮廓估算可打版参数（MVP规则版）。"""
    width_ratio = silhouette["width_ratio"]
    height_ratio = silhouette["height_ratio"]

    fullness = max(0.0, min(1.0, (width_ratio - 0.30) / 0.35))
    drape_factor = max(0.0, min(1.0, (220.0 - fabric_weight_gsm) / 140.0))

    ease_cm = 6.0 + fullness * 12.0 + drape_factor * 2.0

    garment_length = body.height_cm * (0.33 + 0.22 * height_ratio)
    chest_width = body.bust_cm / 2.0 + ease_cm
    waist_width = body.waist_cm / 2.0 + ease_cm * 0.85
    hip_width = body.hip_cm / 2.0 + ease_cm * 0.95
    shoulder_width = body.shoulder_cm + 0.8 + fullness * 1.8

    armhole_depth = body.bust_cm / 12.0 + 7.0 + fullness * 1.2
    neck_width = shoulder_width * 0.33
    neck_depth_front = neck_width * 0.78
    neck_depth_back = neck_width * 0.32

    sleeve_length = max(16.0, garment_length * 0.30)
    sleeve_opening = body.bust_cm * 0.12 + 6.0

    return PatternParams(
        garment_length_cm=round(garment_length, 2),
        chest_width_cm=round(chest_width, 2),
        waist_width_cm=round(waist_width, 2),
        hip_width_cm=round(hip_width, 2),
        shoulder_width_cm=round(shoulder_width, 2),
        neck_width_cm=round(neck_width, 2),
        neck_depth_front_cm=round(neck_depth_front, 2),
        neck_depth_back_cm=round(neck_depth_back, 2),
        armhole_depth_cm=round(armhole_depth, 2),
        sleeve_length_cm=round(sleeve_length, 2),
        sleeve_opening_cm=round(sleeve_opening, 2),
        ease_cm=round(ease_cm, 2),
    )


def grade_params(base_params: PatternParams, size_label: str) -> PatternParams:
    """按国内女装常规上装放码规则，从M码参数推导目标尺码。"""
    if size_label not in SIZE_ORDER:
        raise ValueError(f"不支持的尺码: {size_label}, 支持: {', '.join(SIZE_ORDER)}")

    step = SIZE_ORDER.index(size_label) - SIZE_ORDER.index(BASE_SIZE)
    payload = asdict(base_params)

    for key, delta in GRADE_RULE_PER_STEP.items():
        payload[key] = round(payload[key] + step * delta, 2)

    payload["ease_cm"] = round(base_params.ease_cm, 2)
    return PatternParams(**payload)


def _cm_to_mm(v: float) -> float:
    return v * 10.0


def build_tshirt_panels(params: PatternParams, seam_allowance_cm: float = 1.0) -> Dict[str, List[Point]]:
    """基于参数生成最小可生产版片（前片/后片/袖片）轮廓（单位 mm）。"""
    sa = _cm_to_mm(seam_allowance_cm)

    half_chest = _cm_to_mm(params.chest_width_cm / 2.0) + sa
    half_waist = _cm_to_mm(params.waist_width_cm / 2.0) + sa
    half_hip = _cm_to_mm(params.hip_width_cm / 2.0) + sa
    half_shoulder = _cm_to_mm(params.shoulder_width_cm / 2.0)
    body_len = _cm_to_mm(params.garment_length_cm) + sa
    armhole = _cm_to_mm(params.armhole_depth_cm)
    neck_w_half = _cm_to_mm(params.neck_width_cm / 2.0)
    neck_df = _cm_to_mm(params.neck_depth_front_cm)
    neck_db = _cm_to_mm(params.neck_depth_back_cm)

    y_arm = armhole
    y_waist = body_len * 0.58
    y_hip = body_len * 0.78

    front = [
        (0, 0),
        (half_shoulder, 0),
        (half_chest, y_arm),
        (half_waist, y_waist),
        (half_hip, y_hip),
        (half_hip, body_len),
        (0, body_len),
        (0, neck_df),
        (neck_w_half, 0),
    ]

    back = [
        (0, 0),
        (half_shoulder, 0),
        (half_chest, y_arm),
        (half_waist, y_waist),
        (half_hip, y_hip),
        (half_hip, body_len),
        (0, body_len),
        (0, neck_db),
        (neck_w_half, 0),
    ]

    sleeve_len = _cm_to_mm(params.sleeve_length_cm) + sa
    sleeve_open = _cm_to_mm(params.sleeve_opening_cm / 2.0) + sa
    cap_h = armhole * 0.62
    cap_w = half_chest * 0.92

    sleeve = [
        (0, cap_h),
        (cap_w * 0.25, 0),
        (cap_w * 0.75, 0),
        (cap_w, cap_h),
        (cap_w * 0.72, sleeve_len),
        (cap_w * 0.28, sleeve_len),
        (0, cap_h),
    ]

    return {
        "front_body": front,
        "back_body": back,
        "sleeve": sleeve,
    }


def _polyline_to_svg(points: List[Point], offset_x: float, offset_y: float, stroke: str = "#111") -> str:
    pts = " ".join([f"{x + offset_x:.2f},{y + offset_y:.2f}" for x, y in points])
    return f'<polyline points="{pts}" fill="none" stroke="{stroke}" stroke-width="1.2" />'


def export_svg(panels: Dict[str, List[Point]], out_path: str) -> None:
    w, h = 1400, 900
    blocks = [
        "<?xml version='1.0' encoding='UTF-8'?>",
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' viewBox='0 0 {w} {h}'>",
        "<rect width='100%' height='100%' fill='white' />",
        "<text x='40' y='42' font-size='24' fill='#111'>Pattern MVP (mm)</text>",
    ]

    layout = {
        "front_body": (120, 120),
        "back_body": (480, 120),
        "sleeve": (860, 140),
    }

    for name, pts in panels.items():
        ox, oy = layout[name]
        blocks.append(_polyline_to_svg(pts, ox, oy))
        blocks.append(f"<text x='{ox}' y='{oy - 14}' font-size='18' fill='#333'>{name}</text>")

    blocks.append("</svg>")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(blocks))


def _dxf_header() -> List[str]:
    return [
        "0", "SECTION", "2", "HEADER", "0", "ENDSEC",
        "0", "SECTION", "2", "TABLES", "0", "ENDSEC",
        "0", "SECTION", "2", "ENTITIES",
    ]


def _dxf_footer() -> List[str]:
    return ["0", "ENDSEC", "0", "EOF"]


def _dxf_lwpolyline(points: List[Point], layer: str = "PATTERN") -> List[str]:
    out = [
        "0", "LWPOLYLINE",
        "8", layer,
        "90", str(len(points)),
        "70", "1",  # closed
    ]
    for x, y in points:
        out.extend(["10", f"{x:.3f}", "20", f"{-y:.3f}"])
    return out


def _dxf_text(x: float, y: float, text: str, layer: str = "ANNOT") -> List[str]:
    return [
        "0", "TEXT",
        "8", layer,
        "10", f"{x:.3f}",
        "20", f"{-y:.3f}",
        "40", "8.0",
        "1", text,
    ]


def _dxf_line(x1: float, y1: float, x2: float, y2: float, layer: str = "ANNOT") -> List[str]:
    return [
        "0", "LINE",
        "8", layer,
        "10", f"{x1:.3f}",
        "20", f"{-y1:.3f}",
        "11", f"{x2:.3f}",
        "21", f"{-y2:.3f}",
    ]


def _poly_bounds(points: List[Point]) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _poly_centroid(points: List[Point]) -> Point:
    n = max(1, len(points))
    return sum(p[0] for p in points) / n, sum(p[1] for p in points) / n


def _offset_polyline_radial(points: List[Point], offset_mm: float) -> List[Point]:
    """简化缝份外扩：按几何中心做径向偏移（MVP）。"""
    cx, cy = _poly_centroid(points)
    out: List[Point] = []
    for x, y in points:
        vx = x - cx
        vy = y - cy
        d = (vx * vx + vy * vy) ** 0.5
        if d < 1e-6:
            out.append((x, y))
        else:
            out.append((x + offset_mm * vx / d, y + offset_mm * vy / d))
    return out


def _panel_notches(points: List[Point]) -> List[Tuple[Point, Point]]:
    """MVP 刀口：在1/3和2/3位置给短线。"""
    if len(points) < 4:
        return []
    a = points[len(points) // 3]
    b = points[(2 * len(points)) // 3]
    notch_len = 6.0
    return [
        ((a[0] - notch_len, a[1]), (a[0] + notch_len, a[1])),
        ((b[0], b[1] - notch_len), (b[0], b[1] + notch_len)),
    ]


def export_dxf(panels: Dict[str, List[Point]], out_path: str, seam_allowance_cm: float = 1.0) -> None:
    offsets = {
        "front_body": (0.0, 0.0),
        "back_body": (320.0, 0.0),
        "sleeve": (700.0, 0.0),
    }
    sa_mm = _cm_to_mm(seam_allowance_cm)

    lines: List[str] = []
    lines.extend(_dxf_header())

    for name, pts in panels.items():
        ox, oy = offsets[name]
        moved = [(x + ox, y + oy) for x, y in pts]

        # 轮廓层
        lines.extend(_dxf_lwpolyline(moved, layer="OUTLINE"))

        # 缝份层
        seam_poly = _offset_polyline_radial(moved, sa_mm)
        lines.extend(_dxf_lwpolyline(seam_poly, layer="SEAM"))

        # 刀口层
        for p1, p2 in _panel_notches(moved):
            lines.extend(_dxf_line(p1[0], p1[1], p2[0], p2[1], layer="NOTCH"))

        # 纱向线层（竖向）
        x_min, y_min, x_max, y_max = _poly_bounds(moved)
        gx = (x_min + x_max) / 2.0
        gy1 = y_min + 20.0
        gy2 = y_max - 20.0
        lines.extend(_dxf_line(gx, gy1, gx, gy2, layer="GRAIN"))
        lines.extend(_dxf_text(gx + 6, gy1 + 12, "GRAIN", layer="GRAIN"))

        # 标注层
        lines.extend(_dxf_text(ox + 5, oy - 12, name, layer="ANNOT"))

    lines.extend(_dxf_footer())

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def build_size_diff_table(size_params: Dict[str, Dict[str, float]]) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    if BASE_SIZE not in size_params:
        return rows

    base = size_params[BASE_SIZE]
    keys = [
        "chest_width_cm", "waist_width_cm", "hip_width_cm", "shoulder_width_cm",
        "garment_length_cm", "sleeve_length_cm", "armhole_depth_cm"
    ]

    for size in SIZE_ORDER:
        if size not in size_params:
            continue
        cur = size_params[size]
        row = {"size": size}
        for k in keys:
            row[k] = f"{cur[k]:.2f}"
            row[f"{k}_vs_{BASE_SIZE}"] = f"{(cur[k] - base[k]):+.2f}"
        rows.append(row)
    return rows


def export_reviewer_csv(size_params: Dict[str, Dict[str, float]], out_path: str) -> None:
    rows = build_size_diff_table(size_params)
    if not rows:
        return

    # 版师校核容差（相对M码差值的允许偏差，单位cm）
    tolerance = {
        "chest_width_cm": 0.5,
        "waist_width_cm": 0.5,
        "hip_width_cm": 0.5,
        "shoulder_width_cm": 0.3,
        "garment_length_cm": 0.5,
        "sleeve_length_cm": 0.4,
        "armhole_depth_cm": 0.3,
    }

    expected_step = {
        "chest_width_cm": GRADE_RULE_PER_STEP["chest_width_cm"],
        "waist_width_cm": GRADE_RULE_PER_STEP["waist_width_cm"],
        "hip_width_cm": GRADE_RULE_PER_STEP["hip_width_cm"],
        "shoulder_width_cm": GRADE_RULE_PER_STEP["shoulder_width_cm"],
        "garment_length_cm": GRADE_RULE_PER_STEP["garment_length_cm"],
        "sleeve_length_cm": GRADE_RULE_PER_STEP["sleeve_length_cm"],
        "armhole_depth_cm": GRADE_RULE_PER_STEP["armhole_depth_cm"],
    }

    base_idx = SIZE_ORDER.index(BASE_SIZE)
    check_keys = list(expected_step.keys())

    for row in rows:
        size = row["size"]
        step = SIZE_ORDER.index(size) - base_idx
        pass_flags = []

        for k in check_keys:
            actual_delta = float(row[f"{k}_vs_{BASE_SIZE}"])
            target_delta = step * expected_step[k]
            deviation = actual_delta - target_delta
            tol = tolerance[k]
            ok = abs(deviation) <= tol
            pass_flags.append(ok)

            row[f"{k}_target_vs_{BASE_SIZE}"] = f"{target_delta:+.2f}"
            row[f"{k}_deviation"] = f"{deviation:+.2f}"
            row[f"{k}_tol"] = f"±{tol:.2f}"
            row[f"{k}_pass"] = "PASS" if ok else "FAIL"

        row["overall_pass"] = "PASS" if all(pass_flags) else "FAIL"

    fields = list(rows[0].keys())
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run_pipeline(
    image_path: str,
    body: BodySpec,
    output_dir: str,
    fabric_weight_gsm: float = 180.0,
    seam_allowance_cm: float = 1.0,
    sizes: List[str] = None,
    fit_strength: float = 0.45,
) -> Dict[str, str]:
    os.makedirs(output_dir, exist_ok=True)

    target_sizes = sizes or ["M"]
    silhouette = _extract_silhouette_bbox(image_path)
    style_obs = infer_style_observation(image_path)
    rule_base_params = infer_pattern_params(body, silhouette, fabric_weight_gsm=fabric_weight_gsm)
    base_params = apply_style_fit(rule_base_params, style_obs, fit_strength=fit_strength)
    fit_report = build_fit_report(style_obs, rule_base_params, base_params)

    summary = {
        "body_spec": asdict(body),
        "silhouette": silhouette,
        "style_observation": style_obs,
        "fit_report": fit_report,
        "fit_strength": fit_strength,
        "base_rule_params": asdict(rule_base_params),
        "base_fitted_params": asdict(base_params),
        "base_size": BASE_SIZE,
        "sizes": target_sizes,
        "grade_rule_per_step": GRADE_RULE_PER_STEP,
        "fabric_weight_gsm": fabric_weight_gsm,
        "seam_allowance_cm": seam_allowance_cm,
        "size_params": {},
        "files": {},
    }

    for size in target_sizes:
        p = grade_params(base_params, size)
        panels = build_tshirt_panels(p, seam_allowance_cm=seam_allowance_cm)
        svg_path = os.path.join(output_dir, f"pattern_{size}.svg")
        dxf_path = os.path.join(output_dir, f"pattern_{size}.dxf")
        export_svg(panels, svg_path)
        export_dxf(panels, dxf_path, seam_allowance_cm=seam_allowance_cm)

        summary["size_params"][size] = asdict(p)
        summary["files"][size] = {"svg": svg_path, "dxf": dxf_path}

    size_diff_json = os.path.join(output_dir, "size_diff_report.json")
    size_diff_rows = build_size_diff_table(summary["size_params"])
    with open(size_diff_json, "w", encoding="utf-8") as f:
        json.dump(size_diff_rows, f, ensure_ascii=False, indent=2)

    reviewer_csv = os.path.join(output_dir, "reviewer_size_check.csv")
    export_reviewer_csv(summary["size_params"], reviewer_csv)

    summary["size_diff_report"] = size_diff_json
    summary["reviewer_csv"] = reviewer_csv

    json_path = os.path.join(output_dir, "inferred_params_and_grading.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    return {
        "json": json_path,
        "outdir": output_dir,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="AI生图到工业版图MVP（T恤参数化打版）")
    parser.add_argument("--image", required=True, help="输入款式图路径")
    parser.add_argument("--bust", type=float, required=True, help="模特胸围(cm)")
    parser.add_argument("--waist", type=float, required=True, help="模特腰围(cm)")
    parser.add_argument("--hip", type=float, required=True, help="模特臀围(cm)")
    parser.add_argument("--shoulder", type=float, required=True, help="模特肩宽(cm)")
    parser.add_argument("--height", type=float, required=True, help="模特身高(cm)")
    parser.add_argument("--fabric-weight", type=float, default=180.0, help="面料克重(gsm)")
    parser.add_argument("--seam", type=float, default=1.0, help="缝份(cm)")
    parser.add_argument("--fit-strength", type=float, default=0.45, help="款图拟合强度(0-1)")
    parser.add_argument("--sizes", default="S,M,L,XL", help="目标尺码，逗号分隔，例如 XS,S,M,L,XL")
    parser.add_argument("--outdir", default="pattern_outputs", help="输出目录")
    args = parser.parse_args()

    body = BodySpec(
        bust_cm=args.bust,
        waist_cm=args.waist,
        hip_cm=args.hip,
        shoulder_cm=args.shoulder,
        height_cm=args.height,
    )

    size_list = [s.strip().upper() for s in str(args.sizes or "M").split(",") if s.strip()]

    result = run_pipeline(
        image_path=args.image,
        body=body,
        output_dir=args.outdir,
        fabric_weight_gsm=args.fabric_weight,
        seam_allowance_cm=args.seam,
        sizes=size_list,
        fit_strength=args.fit_strength,
    )

    print("MVP 版图生成完成:")
    for k, v in result.items():
        print(f"- {k}: {v}")


if __name__ == "__main__":
    main()

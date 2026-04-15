import re


def _parse_gsm(weight_text):
    text = str(weight_text or '').lower()
    m = re.search(r'(\d+(?:\.\d+)?)', text)
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def _safe_float(value, default=0.0):
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or '').strip()
    m = re.search(r'-?\d+(?:\.\d+)?', text)
    if not m:
        return float(default)
    try:
        return float(m.group(0))
    except ValueError:
        return float(default)


def _safe_int(value, default=0):
    return int(round(_safe_float(value, default)))


def _clamp(value, lower=0.0, upper=1.0):
    return max(lower, min(upper, float(value)))


def _resolve_scene_complexity(info):
    scene_text = ' '.join(
        str(info.get(key, '') or '')
        for key in ['scene_pref', 'scene', 'background', 'audience_pref', 'garment_mode']
    ).lower()
    visible_layers = max(
        1,
        _safe_int(info.get('layer_count', 0), 0),
        2 if str(info.get('garment_mode', '') or '').lower() in ['layered', 'set', 'two_piece'] else 0,
    )
    object_count = max(
        1,
        _safe_int(info.get('scene_objects', 0), 0),
        _safe_int(info.get('object_count', 0), 0),
        _safe_int(info.get('crowd_count', 0), 0),
    )
    complexity = 1.0 + min(1.4, (visible_layers - 1) * 0.22) + min(1.1, (object_count - 1) * 0.04)
    if any(token in scene_text for token in ['街', 'city', 'outdoor', '户外', '展厅', 'showroom', '运动', 'sport']):
        complexity += 0.35
    if any(token in scene_text for token in ['电商主图', 'white', '棚拍', 'studio']):
        complexity -= 0.15
    return _clamp(complexity, 1.0, 3.5), visible_layers, object_count


def solve_fabric_physics(fabric_info, material_profile=None):
    info = fabric_info or {}
    profile = material_profile or {}

    gsm = _parse_gsm(info.get('weight', ''))
    drape_hint = str(profile.get('drape', '中'))
    stiff_hint = str(profile.get('stiffness', '中'))

    drape_strength = 0.62
    wrinkle_frequency = 0.52
    wrinkle_amplitude = 0.50
    edge_falloff = 0.60
    specular_level = 0.45
    shadow_softness = 0.55

    if gsm is not None:
        if gsm >= 320:
            drape_strength -= 0.18
            wrinkle_frequency -= 0.10
            wrinkle_amplitude -= 0.12
            edge_falloff -= 0.14
            shadow_softness -= 0.08
        elif gsm <= 120:
            drape_strength += 0.18
            wrinkle_frequency += 0.12
            wrinkle_amplitude += 0.08
            edge_falloff += 0.10
            shadow_softness += 0.06

    if drape_hint in ['高', 'high']:
        drape_strength += 0.12
        edge_falloff += 0.08
    elif drape_hint in ['低', 'low']:
        drape_strength -= 0.12
        edge_falloff -= 0.08

    if stiff_hint in ['高', 'high']:
        wrinkle_frequency -= 0.10
        wrinkle_amplitude -= 0.10
        shadow_softness -= 0.05
    elif stiff_hint in ['低', 'low']:
        wrinkle_frequency += 0.08
        wrinkle_amplitude += 0.06
        shadow_softness += 0.05

    comp_text = f"{info.get('name', '')} {info.get('composition', '')}".lower()
    if any(k in comp_text for k in ['丝', 'silk', '缎']):
        specular_level += 0.25
        shadow_softness += 0.04
    if any(k in comp_text for k in ['麻', 'linen']):
        specular_level -= 0.20
        wrinkle_frequency += 0.06
    if any(k in comp_text for k in ['牛仔', 'denim', '皮', 'leather']):
        specular_level -= 0.10
        drape_strength -= 0.10

    scene_complexity, visible_layers, object_count = _resolve_scene_complexity(info)

    collision_substeps = 2
    collision_margin = 0.020
    broadphase_padding = 0.080
    collision_mode = 'discrete'
    collision_precision = 0.72

    if isinstance(gsm, (int, float)) and gsm <= 140:
        collision_substeps += 1
        collision_margin -= 0.003
        collision_precision += 0.05
    if drape_hint in ['高', 'high'] or drape_strength >= 0.68:
        collision_substeps += 1
        collision_precision += 0.05
    if stiff_hint in ['高', 'high']:
        collision_margin -= 0.002
        broadphase_padding -= 0.010
        collision_precision += 0.04
    if scene_complexity >= 2.2:
        collision_substeps += 1
        broadphase_padding += 0.010
        collision_precision += 0.03

    collision_substeps = max(2, min(6, collision_substeps))
    collision_margin = max(0.010, collision_margin)
    broadphase_padding = max(0.050, broadphase_padding)
    collision_mode = 'continuous' if collision_substeps >= 4 else 'adaptive'
    collision_precision = _clamp(collision_precision, 0.0, 0.98)

    cloth_solver_iterations = 14
    cloth_relaxation_passes = 2
    cloth_batch_size = 128
    cloth_lod = 'full'
    performance_profile = 'balanced'

    if isinstance(gsm, (int, float)) and gsm >= 260:
        cloth_solver_iterations += 2
        cloth_batch_size += 32
    elif isinstance(gsm, (int, float)) and gsm <= 140:
        cloth_solver_iterations += 1
        cloth_relaxation_passes += 1
    if stiff_hint in ['高', 'high']:
        cloth_solver_iterations += 1
    if scene_complexity >= 2.0:
        cloth_solver_iterations -= 2
        cloth_batch_size += 64
        cloth_lod = 'adaptive'
        performance_profile = 'throughput'
    if scene_complexity >= 2.8:
        cloth_solver_iterations -= 1
        cloth_batch_size += 64
        cloth_relaxation_passes = max(1, cloth_relaxation_passes - 1)
        cloth_lod = 'aggressive'
        performance_profile = 'crowd_optimized'

    cloth_solver_iterations = max(8, min(22, cloth_solver_iterations))
    cloth_relaxation_passes = max(1, min(4, cloth_relaxation_passes))
    cloth_batch_size = max(64, min(384, cloth_batch_size))

    render_fps = max(
        24,
        _safe_int(info.get('target_fps', 0), 0),
        _safe_int(info.get('render_fps', 0), 0),
        60,
    )
    physics_fps = 60
    if render_fps >= 100:
        physics_fps = 90
    if scene_complexity >= 2.6:
        physics_fps = min(physics_fps, 60)
    fixed_dt = round(1.0 / float(physics_fps), 5)
    frame_budget_ms = round(1000.0 / float(render_fps), 2)
    sync_mode = 'fixed_step_lock' if render_fps == physics_fps else 'fixed_step_interpolate'
    sync_tolerance_ms = 1.2 if sync_mode == 'fixed_step_lock' else 2.4
    interpolation_window_ms = round(max(0.0, frame_budget_ms - (1000.0 / float(physics_fps))), 2)

    scene_lod_tier = 'high'
    scene_partition_mode = 'uniform_grid'
    active_collision_budget = 160
    broadphase_prune_ratio = 0.25
    island_batch_count = 4
    sleep_threshold = 0.012

    if scene_complexity >= 1.8:
        scene_lod_tier = 'adaptive'
        scene_partition_mode = 'spatial_hash'
        active_collision_budget = 128
        broadphase_prune_ratio = 0.38
        island_batch_count = 6
        sleep_threshold = 0.016
    if scene_complexity >= 2.6:
        scene_lod_tier = 'crowd'
        scene_partition_mode = 'hierarchical_spatial_hash'
        active_collision_budget = 96
        broadphase_prune_ratio = 0.52
        island_batch_count = 8
        sleep_threshold = 0.022

    state = {
        'gsm': gsm,
        'drape_strength': _clamp(drape_strength),
        'wrinkle_frequency': _clamp(wrinkle_frequency),
        'wrinkle_amplitude': _clamp(wrinkle_amplitude),
        'edge_falloff': _clamp(edge_falloff),
        'specular_level': _clamp(specular_level),
        'shadow_softness': _clamp(shadow_softness),
        'pattern_scale_lock': str(info.get('size', '') or '未提供'),
        'scene_complexity': round(scene_complexity, 2),
        'visible_layers': visible_layers,
        'object_count': object_count,
        'collision_mode': collision_mode,
        'collision_substeps': collision_substeps,
        'collision_margin': round(collision_margin, 4),
        'broadphase_padding': round(broadphase_padding, 4),
        'collision_precision': round(collision_precision, 2),
        'cloth_solver_iterations': cloth_solver_iterations,
        'cloth_relaxation_passes': cloth_relaxation_passes,
        'cloth_batch_size': cloth_batch_size,
        'cloth_lod': cloth_lod,
        'performance_profile': performance_profile,
        'render_fps': render_fps,
        'physics_fps': physics_fps,
        'fixed_dt': fixed_dt,
        'frame_budget_ms': frame_budget_ms,
        'sync_mode': sync_mode,
        'sync_tolerance_ms': sync_tolerance_ms,
        'interpolation_window_ms': interpolation_window_ms,
        'scene_partition_mode': scene_partition_mode,
        'scene_lod_tier': scene_lod_tier,
        'active_collision_budget': active_collision_budget,
        'broadphase_prune_ratio': round(broadphase_prune_ratio, 2),
        'island_batch_count': island_batch_count,
        'sleep_threshold': round(sleep_threshold, 4),
    }
    return state


def compile_physics_prompt(state):
    gsm = state.get('gsm')
    gsm_text = f"{int(gsm)}gsm" if isinstance(gsm, (int, float)) else '未知gsm'
    return (
        f"2D物理引擎参数：{gsm_text}。\n"
        f"- 下垂强度(drape_strength)：{state.get('drape_strength', 0):.2f}。\n"
        f"- 褶皱频率(wrinkle_frequency)：{state.get('wrinkle_frequency', 0):.2f}。\n"
        f"- 褶皱振幅(wrinkle_amplitude)：{state.get('wrinkle_amplitude', 0):.2f}。\n"
        f"- 边缘下坠(edge_falloff)：{state.get('edge_falloff', 0):.2f}。\n"
        f"- 高光等级(specular_level)：{state.get('specular_level', 0):.2f}。\n"
        f"- 阴影软硬(shadow_softness)：{state.get('shadow_softness', 0):.2f}。\n"
        f"- 图案物理尺度锁定：{state.get('pattern_scale_lock', '未提供')}。\n"
        f"- 碰撞检测(PHY-P1-001)：mode={state.get('collision_mode', 'adaptive')}，substeps={state.get('collision_substeps', 0)}，margin={state.get('collision_margin', 0):.4f}，precision={state.get('collision_precision', 0):.2f}。\n"
        f"- 布料求解(PHY-P1-002)：iterations={state.get('cloth_solver_iterations', 0)}，relax={state.get('cloth_relaxation_passes', 0)}，batch={state.get('cloth_batch_size', 0)}，lod={state.get('cloth_lod', 'full')}，profile={state.get('performance_profile', 'balanced')}。\n"
        f"- 帧率同步(PHY-P1-003)：render_fps={state.get('render_fps', 0)}，physics_fps={state.get('physics_fps', 0)}，fixed_dt={state.get('fixed_dt', 0):.5f}，sync={state.get('sync_mode', 'fixed_step_lock')}，budget_ms={state.get('frame_budget_ms', 0):.2f}。\n"
        f"- 大场景优化(PHY-P1-004)：partition={state.get('scene_partition_mode', 'uniform_grid')}，lod={state.get('scene_lod_tier', 'high')}，active_budget={state.get('active_collision_budget', 0)}，prune={state.get('broadphase_prune_ratio', 0):.2f}，islands={state.get('island_batch_count', 0)}。\n"
        "执行要求：严格按参数表现面料动态，禁止违背重力的悬浮褶皱。"
    )


def quick_physics_qc(state):
    reasons = []
    passed = True
    gsm = state.get('gsm')
    drape = state.get('drape_strength', 0.5)

    if isinstance(gsm, (int, float)) and gsm >= 320 and drape > 0.7:
        passed = False
        reasons.append('高克重面料下垂过高，疑似偏轻飘')
    if isinstance(gsm, (int, float)) and gsm <= 120 and drape < 0.45:
        passed = False
        reasons.append('低克重面料下垂不足，疑似偏僵硬')

    scale = str(state.get('pattern_scale_lock', '') or '')
    if not scale or scale == '未提供':
        reasons.append('未提供物理尺寸，图案尺度仅按默认估计')

    if state.get('collision_mode') != 'continuous' and state.get('collision_precision', 0.0) < 0.8:
        passed = False
        reasons.append('碰撞检测精度不足，细褶皱可能出现穿透')
    if state.get('scene_complexity', 1.0) >= 2.8 and state.get('cloth_batch_size', 0) < 192:
        passed = False
        reasons.append('复杂场景下布料批处理预算过低，性能抖动风险较高')
    if state.get('cloth_solver_iterations', 0) > 18 and state.get('performance_profile') == 'crowd_optimized':
        passed = False
        reasons.append('大场景性能配置冲突，求解迭代仍然过高')
    if state.get('render_fps', 0) > state.get('physics_fps', 0) and state.get('sync_mode') != 'fixed_step_interpolate':
        passed = False
        reasons.append('渲染帧率高于物理帧率但未启用插值同步')
    if state.get('scene_complexity', 1.0) >= 2.6 and state.get('scene_partition_mode') == 'uniform_grid':
        passed = False
        reasons.append('大规模场景仍使用基础分区策略，碰撞开销过高')
    if state.get('scene_complexity', 1.0) >= 2.6 and state.get('active_collision_budget', 999) > 120:
        passed = False
        reasons.append('大规模场景活跃碰撞预算过大，可能引发帧率下降')

    return {'passed': passed, 'reasons': reasons}

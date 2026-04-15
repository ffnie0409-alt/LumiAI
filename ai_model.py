import os
import re
import time
import json
import base64
import uuid
import requests
from io import BytesIO
from PIL import Image, ImageFilter, ImageStat, ImageChops, ImageOps
import numpy as np
from physics_2d import solve_fabric_physics, compile_physics_prompt, quick_physics_qc


class AIModel:
    FLASH_IMAGE_URL = 'https://yunwu.ai/v1beta/models/gemini-3.1-flash-image-preview:generateContent'
    PRO_IMAGE_URL = 'https://yunwu.ai/v1beta/models/gemini-3-pro-image-preview:generateContent'
    MATERIAL_PROFILES = {
        'woven_light': {'name': '梭织轻薄', 'drape': '高', 'stiffness': '低', 'thickness': '薄', 'stretch': '低', 'sheerness': '中'},
        'woven_mid': {'name': '梭织中等', 'drape': '中', 'stiffness': '中', 'thickness': '中', 'stretch': '低', 'sheerness': '低'},
        'woven_heavy': {'name': '梭织厚重', 'drape': '低', 'stiffness': '高', 'thickness': '厚', 'stretch': '低', 'sheerness': '低'},
        'knit_light': {'name': '针织轻薄', 'drape': '高', 'stiffness': '低', 'thickness': '薄', 'stretch': '高', 'sheerness': '中'},
        'knit_mid': {'name': '针织中厚', 'drape': '中', 'stiffness': '低', 'thickness': '中', 'stretch': '高', 'sheerness': '低'},
        'denim': {'name': '牛仔/挺括', 'drape': '低', 'stiffness': '高', 'thickness': '厚', 'stretch': '低', 'sheerness': '低'},
        'chiffon': {'name': '雪纺/薄纱', 'drape': '高', 'stiffness': '低', 'thickness': '薄', 'stretch': '低', 'sheerness': '高'},
        'silk': {'name': '丝绸/缎面', 'drape': '高', 'stiffness': '低', 'thickness': '薄', 'stretch': '低', 'sheerness': '中'},
        'default': {'name': '常规服装面料', 'drape': '中', 'stiffness': '中', 'thickness': '中', 'stretch': '低', 'sheerness': '低'},
    }

    def __init__(self, api_key=None, model_provider='yunwu', prompt_templates=None, yunwu_api_key=None, bailian_api_key=None):
        self.api_key = api_key
        self.model_provider = model_provider
        self.prompt_templates = prompt_templates or {}
        self.yunwu_api_key = yunwu_api_key or api_key
        self.bailian_api_key = bailian_api_key
        self.last_lineart_qc = {'passed': True, 'reasons': [], 'stage': 'none'}
        self.last_print_qc = {'passed': True, 'reasons': [], 'stage': 'none'}
        self.last_tryon_qc = {'passed': True, 'reasons': [], 'stage': 'none'}
        self.last_fabric_physics_qc = {'passed': True, 'reasons': [], 'stage': 'none'}

        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.constraints_schema = self._load_json_file(os.path.join(base_dir, 'configs', 'constraints_schema.json'), default={})
        self.fabric_profiles_ext = self._load_json_file(os.path.join(base_dir, 'configs', 'fabric_profiles.json'), default={})

    def _load_json_file(self, path, default=None):
        try:
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as ex:
            print(f'加载配置失败 {path}: {ex}')
        return default if default is not None else {}

    def update_prompt_templates(self, prompt_templates=None):
        if isinstance(prompt_templates, dict):
            self.prompt_templates.update(prompt_templates)

    def is_available(self):
        return bool(self.api_key)

    def _parse_gsm(self, weight_text):
        text = str(weight_text or '').lower()
        m = re.search(r'(\d+(?:\.\d+)?)\s*(gsm|g/m2|g/m²|g)', text)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                return None
        m2 = re.search(r'(\d+(?:\.\d+)?)', text)
        if m2:
            try:
                return float(m2.group(1))
            except ValueError:
                return None
        return None

    def _resolve_material_profile(self, fabric_name, composition, weight):
        # 优先使用用户输入的面料名称
        user_input_name = str(fabric_name or '').strip()
        if user_input_name and len(user_input_name) >= 2:
            # 用户有明确输入，直接使用
            return {
                'name': user_input_name,
                'key': 'user_input',
                'gsm': self._parse_gsm(weight),
                'source': 'user',
                'drape': '中',
                'stiffness': '中',
                'thickness': '中',
                'stretch': '低',
                'sheerness': '低',
                'confidence': 1.0,
                'match_details': {'primary_match': 'user_input', 'score': 100, 'keywords_matched': [user_input_name]},
            }
        
        name = str(fabric_name or '').lower()
        comp = str(composition or '').lower()
        text = f"{name} {comp}".strip()
        gsm = self._parse_gsm(weight)

        # 解析混纺成分并计算加权参数
        mixed_fiber_profile = self._calculate_mixed_fiber_properties(comp)
        
        # 先走扩展材质库（支持更多材质与GSM区间）
        best_key = None
        best_score = -1
        best_keywords = []
        best_confidence = 0.0
        ext_profiles = self.fabric_profiles_ext if isinstance(self.fabric_profiles_ext, dict) else {}
        
        for k, cfg in ext_profiles.items():
            if not isinstance(cfg, dict):
                continue
            
            # 使用改进的关键词权重系统
            score = 0
            matched_keywords = []
            total_keywords = len(cfg.get('keywords', []))
            
            for kw in cfg.get('keywords', []) or []:
                kw_text = str(kw or '').lower().strip()
                if kw_text and kw_text in text:
                    # 基础权重
                    keyword_weight = 3
                    # 根据关键词重要性调整权重
                    if any(high_kw in kw_text for high_kw in ['丝', 'silk', '雪纺', 'chiffon', '针织', 'knit', '牛仔', 'denim']):
                        keyword_weight = 5
                    elif any(medium_kw in kw_text for medium_kw in ['棉', 'cotton', '麻', 'linen', '涤纶', 'polyester']):
                        keyword_weight = 4
                    
                    score += keyword_weight
                    matched_keywords.append(kw_text)
            
            # GSM匹配加分
            gmin = cfg.get('gsm_min')
            gmax = cfg.get('gsm_max')
            gsm_match_bonus = 0
            if gsm is not None and isinstance(gmin, (int, float)) and isinstance(gmax, (int, float)) and gmin <= gsm <= gmax:
                gsm_match_bonus = 2
                matched_keywords.append(f'gsm_{gsm}')
            
            score += gsm_match_bonus
            
            # 计算综合评分和置信度
            max_possible_score = (len(cfg.get('keywords', [])) * 5) + 2  # 最大可能得分
            if max_possible_score > 0:
                confidence = min(1.0, score / max_possible_score)  # 计算置信度
            else:
                confidence = 0.5  # 默认置信度
            
            # 如果当前匹配得分更高，或者得分相同但置信度更高，则更新最佳匹配
            if score > best_score or (score == best_score and confidence > best_confidence):
                best_score = score
                best_key = k
                best_keywords = matched_keywords
                best_confidence = confidence

        if best_key and best_score > 0:
            cfg = ext_profiles.get(best_key, {}) or {}
            drape_map = {'high': '高', 'mid_high': '中高', 'mid': '中', 'mid_low': '中低', 'low': '低'}
            stiff_map = {'high': '高', 'mid_high': '中高', 'mid': '中', 'low': '低'}
            thick_map = {'thick': '厚', 'mid': '中', 'thin': '薄'}
            stretch_map = {'high': '高', 'mid': '中', 'low': '低'}
            sheer_map = {'high': '高', 'mid': '中', 'low': '低'}

            profile = {
                'name': str(cfg.get('label') or best_key),
                'drape': drape_map.get(str(cfg.get('drape', 'mid')).lower(), '中'),
                'stiffness': stiff_map.get(str(cfg.get('stiffness', 'mid')).lower(), '中'),
                'thickness': thick_map.get(str(cfg.get('thickness', 'mid')).lower(), '中'),
                'stretch': stretch_map.get(str(cfg.get('stretch', 'low')).lower(), '低'),
                'sheerness': sheer_map.get(str(cfg.get('sheerness', 'low')).lower(), '低'),
            }
            profile['key'] = best_key
            profile['gsm'] = gsm
            profile['gsm_range'] = f"{cfg.get('gsm_min', '?')}-{cfg.get('gsm_max', '?')}"
            profile['source'] = 'ext'
            
            # 计算置信度 (0.0-1.0)
            max_possible_score = 20  # 假设最大可能得分为20
            confidence = min(1.0, best_score / max_possible_score)
            profile['confidence'] = confidence
            profile['match_details'] = {
                'primary_match': best_key,
                'score': best_score,
                'keywords_matched': best_keywords,
                'match_type': 'extended_db'
            }
            
            # 如果检测到混纺成分，应用加权计算
            if mixed_fiber_profile:
                profile = self._apply_mixed_fiber_weights(profile, mixed_fiber_profile)
            
            return profile

        # 回退到原有简化规则
        key = 'default'
        matched_keywords = []
        if any(k in name or k in comp for k in ['牛仔', 'denim']):
            key = 'denim'
            matched_keywords.extend(['牛仔', 'denim'])
        elif any(k in name or k in comp for k in ['雪纺', '薄纱', 'chiffon', 'organza']):
            key = 'chiffon'
            matched_keywords.extend(['雪纺', 'chiffon'])
        elif any(k in name or k in comp for k in ['真丝', '丝', 'silk', 'satin']):
            key = 'silk'
            matched_keywords.extend(['丝', 'silk'])
        elif any(k in name or k in comp for k in ['针织', 'knit', '毛衫', '罗纹']):
            if gsm is not None and gsm >= 240:
                key = 'knit_mid'
            else:
                key = 'knit_light'
            matched_keywords.extend(['针织', 'knit'])
        else:
            if gsm is not None and gsm < 160:
                key = 'woven_light'
            elif gsm is not None and gsm >= 260:
                key = 'woven_heavy'
            else:
                key = 'woven_mid'
            # 根据GSM范围添加匹配关键词
            if gsm is not None:
                if gsm < 160:
                    matched_keywords.append('轻薄')
                elif gsm >= 260:
                    matched_keywords.append('厚重')
                else:
                    matched_keywords.append('中等')

        profile = dict(self.MATERIAL_PROFILES.get(key, self.MATERIAL_PROFILES['default']))
        profile['key'] = key
        profile['gsm'] = gsm
        profile['source'] = 'builtin'
        
        # 计算置信度
        builtin_confidence = 0.7  # 内置规则匹配的基础置信度
        if gsm is not None and matched_keywords:
            builtin_confidence = 0.8  # 有GSM信息的匹配置信度更高
        profile['confidence'] = builtin_confidence
        profile['match_details'] = {
            'primary_match': key,
            'score': len(matched_keywords) * 3,  # 每个关键词3分
            'keywords_matched': matched_keywords,
            'match_type': 'builtin_rules'
        }
        
        # 如果检测到混纺成分，应用加权计算
        if mixed_fiber_profile:
            profile = self._apply_mixed_fiber_weights(profile, mixed_fiber_profile)
            # 混纺面料的置信度可能稍低，因为是计算得出的
            profile['confidence'] = min(profile['confidence'], 0.85)
            
        return profile

    def _parse_composition(self, composition):
        """解析面料成分，返回纤维类型及其百分比列表"""
        if not composition:
            return []
        
        # 匹配百分比数字和纤维类型
        import re
        pattern = r'(\d+(?:\.\d+)?)%?\s*([\u4e00-\u9fa5a-zA-Z/\s]+)'
        matches = re.findall(pattern, composition.lower())
        
        fibers = []
        for match in matches:
            percentage = float(match[0])
            fiber_name = match[1].strip()
            
            # 规范化纤维名称
            fiber_type = self._normalize_fiber_type(fiber_name)
            if fiber_type:
                fibers.append({
                    'type': fiber_type,
                    'percentage': percentage,
                    'name': fiber_name
                })
        
        # 归一化百分比，使其总和为100
        total_pct = sum(f['percentage'] for f in fibers)
        if total_pct > 0 and total_pct != 100:
            for fiber in fibers:
                fiber['percentage'] = (fiber['percentage'] / total_pct) * 100
        
        return fibers

    def _normalize_fiber_type(self, fiber_name):
        """标准化纤维类型"""
        fiber_name_lower = fiber_name.lower().strip()
        
        # 天然纤维
        if any(n in fiber_name_lower for n in ['棉', 'cotton']):
            return 'cotton'
        elif any(n in fiber_name_lower for n in ['羊毛', 'wool', '羊绒', 'cashmere']):
            return 'wool'
        elif any(n in fiber_name_lower for n in ['丝', 'silk', '真丝']):
            return 'silk'
        elif any(n in fiber_name_lower for n in ['麻', 'linen', '亚麻']):
            return 'linen'
        
        # 合成纤维
        elif any(n in fiber_name_lower for n in ['涤纶', 'polyester', '聚酯纤维']):
            return 'polyester'
        elif any(n in fiber_name_lower for n in ['尼龙', 'nylon', '锦纶']):
            return 'nylon'
        elif any(n in fiber_name_lower for n in ['氨纶', 'spandex', '莱卡', 'elastane']):
            return 'spandex'
        elif any(n in fiber_name_lower for n in ['腈纶', 'acrylic']):
            return 'acrylic'
        elif any(n in fiber_name_lower for n in ['粘胶', 'viscose', '人造丝', 'rayon']):
            return 'viscose'
        
        # 混纺通常指代
        elif any(n in fiber_name_lower for n in ['混纺', 'blend']):
            return 'blend'
        
        return None

    def _get_fiber_properties(self, fiber_type):
        """获取各种纤维的基本属性"""
        properties = {
            'cotton': {'drape': '中', 'stiffness': '低', 'thickness': '中', 'stretch': '低', 'sheerness': '低'},
            'wool': {'drape': '中高', 'stiffness': '中', 'thickness': '中高', 'stretch': '低', 'sheerness': '低'},
            'silk': {'drape': '高', 'stiffness': '低', 'thickness': '薄', 'stretch': '低', 'sheerness': '中'},
            'linen': {'drape': '低', 'stiffness': '高', 'thickness': '中', 'stretch': '低', 'sheerness': '低'},
            'polyester': {'drape': '中', 'stiffness': '中', 'thickness': '中', 'stretch': '低', 'sheerness': '低'},
            'nylon': {'drape': '中', 'stiffness': '中低', 'thickness': '薄', 'stretch': '中', 'sheerness': '低'},
            'spandex': {'drape': '中', 'stiffness': '低', 'thickness': '薄', 'stretch': '高', 'sheerness': '低'},
            'acrylic': {'drape': '中', 'stiffness': '中', 'thickness': '中', 'stretch': '低', 'sheerness': '低'},
            'viscose': {'drape': '高', 'stiffness': '低', 'thickness': '薄', 'stretch': '低', 'sheerness': '中'},
        }
        return properties.get(fiber_type, properties['polyester'])  # 默认使用聚酯纤维属性

    def _calculate_mixed_fiber_properties(self, composition):
        """计算混纺面料的加权属性"""
        fibers = self._parse_composition(composition)
        if not fibers:
            return None
        
        # 如果只有一种纤维，不是混纺
        if len(fibers) <= 1:
            return None
        
        # 计算加权平均属性
        total_weight = sum(f['percentage'] for f in fibers)
        if total_weight <= 0:
            return None
        
        # 初始化加权属性
        weighted_props = {'drape': 0.0, 'stiffness': 0.0, 'thickness': 0.0, 'stretch': 0.0, 'sheerness': 0.0}
        
        # 获取每个纤维类型的属性值
        for fiber in fibers:
            fiber_pct = fiber['percentage'] / 100.0  # 转换为0-1之间的权重
            fiber_props = self._get_fiber_properties(fiber['type'])
            
            # 对每种属性进行加权计算
            for prop in weighted_props:
                # 将中文属性转换为数值以便计算
                numeric_value = self._chinese_property_to_numeric(fiber_props[prop])
                weighted_props[prop] += numeric_value * fiber_pct
        
        # 将数值转换回中文属性
        final_props = {}
        for prop in weighted_props:
            final_props[prop] = self._numeric_to_chinese_property(weighted_props[prop])
        
        return final_props

    def _chinese_property_to_numeric(self, chinese_prop):
        """将中文属性转换为数值"""
        mapping = {
            '低': 1, '中低': 2, '中': 3, '中高': 4, '高': 5,
            '薄': 1, '中': 3, '厚': 5
        }
        return mapping.get(chinese_prop, 3)  # 默认返回中等值

    def _numeric_to_chinese_property(self, numeric_value):
        """将数值转换回中文属性"""
        if numeric_value <= 1.5:
            return '低'
        elif numeric_value <= 2.5:
            return '中低'
        elif numeric_value <= 3.5:
            return '中'
        elif numeric_value <= 4.5:
            return '中高'
        else:
            return '高'

    def _apply_mixed_fiber_weights(self, base_profile, mixed_properties):
        """将混纺计算出的属性应用到基础面料档案中"""
        # 保留基础档案的名称和其他非物理属性
        updated_profile = base_profile.copy()
        
        # 更新物理属性为混纺计算的结果
        updated_profile['drape'] = mixed_properties['drape']
        updated_profile['stiffness'] = mixed_properties['stiffness']
        updated_profile['thickness'] = mixed_properties['thickness']
        updated_profile['stretch'] = mixed_properties['stretch']
        updated_profile['sheerness'] = mixed_properties['sheerness']
        
        # 标记这是混纺面料
        updated_profile['is_blend'] = True
        
        return updated_profile

    def _compile_physics_constraints(self, profile, size_text=''):
        drape = profile.get('drape', '中')
        stiffness = profile.get('stiffness', '中')
        thickness = profile.get('thickness', '中')
        stretch = profile.get('stretch', '低')
        sheerness = profile.get('sheerness', '低')
        gsm = profile.get('gsm')
        gsm_range = str(profile.get('gsm_range') or '').strip()
        if isinstance(gsm, (int, float)):
            gsm_text = f"{int(gsm)}gsm"
        elif gsm_range:
            gsm_text = f"建议克重区间 {gsm_range}gsm"
        else:
            gsm_text = '未知克重'

        wrinkle_rule = '褶皱较少，折线偏硬，轮廓挺括' if stiffness == '高' else ('褶皱自然中等，轮廓保持稳定' if stiffness == '中' else '褶皱细密自然，轮廓更柔和贴体')
        drape_rule = '垂坠感强，边缘自然下垂' if drape == '高' else ('垂坠感中等，受版型影响明显' if drape == '中' else '垂坠感弱，整体更挺直')
        thickness_rule = '面料厚实，阴影对比更明显，边缘厚度感更强' if thickness == '厚' else ('面料厚薄适中，阴影自然' if thickness == '中' else '面料轻薄，阴影柔和，避免厚重体积感')
        stretch_rule = '允许适度贴体拉伸形变，但保持服装结构逻辑' if stretch == '高' else '避免不合理拉伸或橡胶感形变'
        sheer_rule = '允许轻微透感但不得透出不合理人体细节' if sheerness == '中' else ('允许一定轻透效果，保持真实层次' if sheerness == '高' else '不应出现透视效果')

        size_rule = '图案尺度必须依据面料实拍尺寸映射，保持真实重复密度'
        if str(size_text or '').strip():
            size_rule = f'面料实拍尺寸为{size_text}，图案尺度必须按此物理尺寸映射，不得放大失真'

        # 四层物理约束系统
        gravity_constraint = '重力方向约束：所有褶皱和垂坠必须沿重力方向向下，禁止向上或无序褶皱。'
        light_consistency_constraint = '光影一致性约束：统一光源方向，避免多光源或光源混乱导致的光影错误。'
        material_authenticity_constraint = '材质真实性约束：禁止出现塑料感、纸片感、金属感等非纺织品材质错觉，必须呈现真实面料质感。'
        ergonomics_constraint = '人体工学约束：禁止穿模、悬浮、反关节等不符合人体工程学的现象，确保服装贴合人体自然状态。'
        
        # P0-002 新增物理逻辑约束
        gravity_direction_constraint = '重力方向：褶皱始终向下，禁止向上飘。'
        light_consistency_uniform_constraint = '光影一致：光源统一从左上/右上，阴影方向一致。'
        material_realism_constraint = '材质真实：禁止塑料感/纸片感/金属感。'
        ergonomic_realism_constraint = '人体工学：禁止穿模、反关节、悬浮。'
        
        # P0 物理逻辑问题紧急修复 - 重力方向定义
        gravity_rule = '褶皱方向必须始终向下，符合重力影响，禁止向上飘或水平方向。'

        return (
            f'物理面料画像：{profile.get("name", "常规面料")}，{gsm_text}。\n'
            f'- 垂坠规则：{drape_rule}。\n'
            f'- 挺括规则：{wrinkle_rule}。\n'
            f'- 厚薄规则：{thickness_rule}。\n'
            f'- 弹性规则：{stretch_rule}。\n'
            f'- 透感规则：{sheer_rule}。\n'
            f'- 尺度规则：{size_rule}。\n'
            f'- {gravity_constraint}\n'
            f'- {light_consistency_constraint}\n'
            f'- {material_authenticity_constraint}\n'
            f'- {ergonomics_constraint}\n'
            f'- {gravity_direction_constraint}\n'
            f'- {light_consistency_uniform_constraint}\n'
            f'- {material_realism_constraint}\n'
            f'- {ergonomic_realism_constraint}\n'
            '- 必须符合真实服装工艺与物理表现，不得出现塑料感、纸片感、金属感。\n'
            '- 若面料为重磅（如 >320gsm），必须呈现更强厚度感与更低飘逸度；若低克重（如 <120gsm），必须呈现更轻薄与更高动态飘逸。'
        )

    def _compile_four_layer_constraints(self, fabric_info):
        info = fabric_info or {}
        silhouette = str(info.get('silhouette', '') or 'H').upper()
        silhouette = silhouette if silhouette in ['H', 'A', 'X', 'COCOON'] else 'H'
        style_gene = str(info.get('style_gene', '') or 'minimal_luxury')
        body_pose = str(info.get('body_pose', '') or 'static')
        garment_mode = str(info.get('garment_mode', '') or 'single')

        structure_rules = {
            'H': '直身不过分收腰，侧缝垂直，整体轮廓干净。',
            'A': '上身适度贴合，下摆自然外扩，腰线清晰。',
            'X': '肩腰差明确，腰部收束，比例强调女性曲线。',
            'COCOON': '上/下收，中段适度鼓起，轮廓圆润但不臃肿。'
        }

        style_rules = {
            'french_relaxed': '法式松弛风：低饱和、自然腰线、小领口、轻松不刻意。',
            'minimal_luxury': '极简高级风：纯色或低噪纹理，线条利落，减少多余装饰。',
            'neo_chinese': '新中式风：立领/斜襟/盘扣语汇可点到为止，材质强调棉麻或丝感。',
            'elegant_premium': '贵气优雅风：收腰与柔和垂坠并重，光泽克制但有质感。'
        }

        body_line = (
            f'人体层约束：姿态={body_pose}；禁止穿模、悬浮、反关节；'
            '袖窿不得卡腋下，裙摆/下摆不得穿腿，肩线不得低于真实肩点。'
        )
        structure_line = (
            f'结构层约束：廓形={silhouette}；{structure_rules.get(silhouette, structure_rules["H"])}；'
            '门襟、省道、褶位、口袋位置需符合服装工艺与人体工学。'
        )
        physics_line = (
            '物理层约束：根据面料参数控制垂坠、挺括、弹性、光泽、皱褶密度；'
            '图案尺度必须依据客户填写的实拍物理尺寸映射，不得夸张放大。'
        )
        style_line = f'风格层约束：风格基因={style_gene}；{style_rules.get(style_gene, style_rules["minimal_luxury"])}'
        mode_line = f'服装输入模式：{garment_mode}。若客户上传上下装，则两者款式与比例均不得改变，只允许面料替换。'

        return '\n'.join([body_line, structure_line, physics_line, style_line, mode_line])

    def _feature_constraint_bundle(self, feature_key, context=None):
        cfg = {
            'fabric_replace': {'human': True, 'structure': True, 'physics': True, 'style': True},
            'virtual_tryon': {'human': True, 'structure': True, 'physics': True, 'style': True},
            'style_remodel': {'human': True, 'structure': True, 'physics': True, 'style': False},
            'print_replace': {'human': False, 'structure': True, 'physics': True, 'style': False},
            'text_to_style': {'human': False, 'structure': True, 'physics': True, 'style': True},
            'lineart': {'human': False, 'structure': True, 'physics': False, 'style': False},
        }.get(feature_key, {'human': False, 'structure': False, 'physics': False, 'style': False})

        ctx = context or {}
        lines = []
        if cfg.get('human'):
            lines.append('人体层：姿态与重心需符合现实，禁止穿模、反关节与悬浮。')
        if cfg.get('structure'):
            lines.append('结构层：领口、袖窿、门襟、省道、口袋、下摆等结构需工艺合理。')
        if cfg.get('physics'):
            lines.append('物理层：垂坠、褶皱、光泽与厚薄需匹配面料参数和重力方向。')
        if cfg.get('style'):
            gene = str(ctx.get('style_gene', '') or 'minimal_luxury')
            lines.append(f'风格层：保持同一风格基因({gene})，避免跨风格混搭。')
        return '\n'.join(lines)

    def image_to_base64(self, image, max_side=2560, jpeg_quality=95):
        if isinstance(image, str):
            img = Image.open(image)
        elif hasattr(image, 'getvalue'):
            img = Image.open(BytesIO(image.getvalue()))
        else:
            img = image
        img.load()
        w, h = img.size
        longest = max(w, h)
        if longest > max_side:
            scale = max_side / float(longest)
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
        if img.mode != 'RGB':
            img = img.convert('RGB')
        b = BytesIO()
        img.save(b, format='JPEG', quality=jpeg_quality, optimize=True)
        return base64.b64encode(b.getvalue()).decode('utf-8')

    def save_base64_image(self, base64_data, output_dir='generated_images'):
        os.makedirs(output_dir, exist_ok=True)
        fp = os.path.join(output_dir, f"{uuid.uuid4()}.png")
        with open(fp, 'wb') as f:
            f.write(base64.b64decode(base64_data))
        return fp


    def _enforce_output_resolution(self, image_path, quality='2k', aspect_ratio='9:16'):
        """直接返回原图，信任 API 输出质量"""
        return image_path  # 跳过处理，保留 API 原图细节

    def _mock_generate(self, num_images=1, quality='2k'):
        os.makedirs('generated_images', exist_ok=True)
        out = []
        q = str(quality or '2k').lower()
        size = 4096 if q == '4k' else 2048
        for _ in range(max(1, int(num_images))):
            fp = os.path.join('generated_images', f"mock_{uuid.uuid4()}.png")
            Image.new('RGB', (size, size), (245, 245, 247)).save(fp, 'PNG')
            out.append(fp)
        return out

    def _download_image(self, url, output_dir='generated_images'):
        os.makedirs(output_dir, exist_ok=True)
        resp = requests.get(url, timeout=(15, 120))
        resp.raise_for_status()
        fp = os.path.join(output_dir, f"{uuid.uuid4()}.png")
        with open(fp, 'wb') as f:
            f.write(resp.content)
        return fp

    def _extract_text_prompt(self, parts):
        texts = []
        for p in parts or []:
            t = p.get('text') if isinstance(p, dict) else None
            if t:
                texts.append(str(t))
        return '\n'.join(texts).strip()

    def _has_image_parts(self, parts):
        for p in parts or []:
            if not isinstance(p, dict):
                continue
            if p.get('inlineData') or p.get('inline_data'):
                return True
        return False

    def _enhance_prompt_with_bailian(self, prompt_text):
        raw = str(prompt_text or '').strip()
        if not raw:
            return raw
        if not self.bailian_api_key:
            return raw

        system_prompt = '你是服装AI出图提示词优化助手。请在不改变用户核心意图的前提下，将提示词改写为更适合服装商业效果图生成的高质量中文提示词。只输出优化后的提示词正文，不要解释。'

        coding_url = 'https://coding.dashscope.aliyuncs.com/apps/anthropic/v1/messages'
        coding_headers = {
            'Content-Type': 'application/json',
            'x-api-key': self.bailian_api_key,
            'anthropic-version': '2023-06-01',
        }
        coding_payload = {
            'model': 'qwen3.5-plus',
            'max_tokens': 1024,
            'system': system_prompt,
            'messages': [
                {
                    'role': 'user',
                    'content': raw,
                }
            ],
            'temperature': 0.4,
        }

        try:
            resp = requests.post(coding_url, json=coding_payload, headers=coding_headers, timeout=(15, 90))
            if resp.status_code < 400:
                data = resp.json()
                content = data.get('content') or []
                text_blocks = []
                for block in content:
                    if isinstance(block, dict) and block.get('type') == 'text':
                        text_blocks.append(str(block.get('text') or '').strip())
                enhanced = '\n'.join([t for t in text_blocks if t]).strip()
                if enhanced:
                    print('阿里百炼提示词增强成功（coding plan / qwen3.5-plus）')
                    return enhanced
            else:
                print(f'阿里百炼(coding plan)失败 status={resp.status_code}: {resp.text[:200]}')
        except Exception as ex:
            print(f'阿里百炼(coding plan)异常: {ex}')

        # 兼容回退：通用兼容接口
        fallback_url = 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'
        fallback_headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {self.bailian_api_key}',
        }
        fallback_payload = {
            'model': 'qwen3.5-plus',
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': raw},
            ],
            'temperature': 0.4,
        }

        try:
            resp = requests.post(fallback_url, json=fallback_payload, headers=fallback_headers, timeout=(15, 90))
            if resp.status_code >= 400:
                print(f'阿里百炼提示词增强失败 status={resp.status_code}: {resp.text[:200]}')
                return raw
            data = resp.json()
            choices = data.get('choices') or []
            if not choices:
                return raw
            msg = (choices[0].get('message') or {}).get('content')
            enhanced = str(msg or '').strip()
            if enhanced:
                print('阿里百炼提示词增强成功（qwen3.5-plus）')
                return enhanced
            return raw
        except Exception as ex:
            print(f'阿里百炼提示词增强异常: {ex}')
            return raw

    def _enhance_parts_text_with_bailian(self, parts):
        if not parts:
            return parts
        enhanced_parts = []
        for p in parts:
            if isinstance(p, dict) and ('text' in p):
                enhanced_parts.append({**p, 'text': self._enhance_prompt_with_bailian(p.get('text'))})
            else:
                enhanced_parts.append(p)
        return enhanced_parts

    def _call_flash(self, parts, num_images=1, quality='2k', aspect_ratio='9:16', image_size=None, enable_bailian=True):
        use_parts = self._enhance_parts_text_with_bailian(parts) if enable_bailian else parts

        yunwu_key = self.yunwu_api_key or self.api_key
        if not yunwu_key:
            return self._mock_generate(num_images, quality=quality)

        quality_key = str(quality or '2k').lower()
        is_4k = quality_key == '4k'
        # 2K 用 flash；4K 用指定 pro URL
        url = self.PRO_IMAGE_URL if is_4k else self.FLASH_IMAGE_URL
        request_timeout = (45, 600) if is_4k else (30, 300)
        retry_sleep_base = 3.0 if is_4k else 1.5
        # 拉开 2K / 4K 请求尺寸差异，避免体感一致
        final_image_size = '2160x3840' if is_4k else (image_size or '720x1280')
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {yunwu_key}'
        }

        all_paths = []
        total_images = max(1, int(num_images or 1))
        print(f'云雾开始请求 quality={quality_key}, url={url}, aspectRatio={aspect_ratio}, imageSize={final_image_size}, total_images={total_images}')

        for image_index in range(total_images):
            payload = {
                'contents': [{'role': 'user', 'parts': use_parts}],
                'generationConfig': {
                    'responseModalities': ['IMAGE'],
                    'candidateCount': 1,
                    'aspectRatio': aspect_ratio,
                    'imageSize': final_image_size,
                },
            }

            request_ok = False
            for retry in range(3):
                try:
                    resp = requests.post(url, json=payload, headers=headers, timeout=request_timeout)
                    print(f'云雾 status={resp.status_code}, quality={quality_key}, image={image_index + 1}/{total_images}, retry={retry + 1}')
                    if resp.status_code >= 500 and retry < 2:
                        time.sleep(retry_sleep_base * (retry + 1))
                        continue
                    if resp.status_code >= 400:
                        print(f'云雾失败 body={resp.text[:500]}')
                        return all_paths if all_paths else self._mock_generate(num_images, quality=quality_key)

                    result = resp.json()
                    current_paths = []
                    for cand in result.get('candidates', []):
                        for part in cand.get('content', {}).get('parts', []):
                            inline = part.get('inlineData') or part.get('inline_data')
                            if inline and inline.get('data'):
                                current_paths.append(self.save_base64_image(inline['data']))

                    if current_paths:
                        current_paths = [
                            self._enforce_output_resolution(p, quality=quality_key, aspect_ratio=aspect_ratio)
                            for p in current_paths
                        ]
                        all_paths.extend(current_paths)
                        request_ok = True
                        break

                    print('云雾未返回图片数据，改用占位图补齐当前结果')
                    all_paths.extend(self._mock_generate(1, quality=quality_key))
                    request_ok = True
                    break
                except requests.exceptions.Timeout as e:
                    print(f'云雾超时 quality={quality_key}, image={image_index + 1}/{total_images}, retry={retry + 1}: {e}')
                    if retry < 2:
                        time.sleep(retry_sleep_base * (retry + 1))
                        continue
                except Exception as e:
                    print(f'云雾请求异常 quality={quality_key}, image={image_index + 1}/{total_images}, retry={retry + 1}: {e}')
                    if retry < 2:
                        time.sleep(retry_sleep_base * (retry + 1))
                        continue

            if not request_ok:
                return all_paths if all_paths else self._mock_generate(num_images, quality=quality_key)

        return all_paths if all_paths else self._mock_generate(num_images, quality=quality_key)

    def text_to_image(self, prompt, num_images=1, series_mode=False, series_theme='', lock_items=None, quality='2k'):
        extra = []
        if series_mode:
            extra.append(f'系列化出款主题：{series_theme}' if series_theme else '系列化出款')
        if lock_items:
            extra.append('需要保持一致的元素：' + '、'.join(lock_items))
        final_prompt = str(prompt)
        if extra:
            final_prompt += '\n' + '\n'.join(extra)
        final_prompt += '\n' + self._feature_constraint_bundle('text_to_style', {'style_gene': 'minimal_luxury'})
        final_prompt += (
            '\n输出要求：16:9 横版单图，必须在同一张图中同时展示服装正面、侧面、背面三视图。'
            '三视图需要同款同材质同配色，结构一致；背景简洁统一，版面清晰可用于评审。'
        )
        return self._call_flash([{'text': final_prompt}], num_images, quality=quality, aspect_ratio='16:9')

    def lineart_to_style(self, lineart_image, color_mode='auto', palette='minimal_luxury', main_color='', sub_color='', accent_color='', num_images=1, quality='2k'):
        style_rule = self._feature_constraint_bundle('text_to_style', {'style_gene': palette})
        color_mode = str(color_mode or 'auto')
        palette = str(palette or 'minimal_luxury')

        if color_mode == 'bw':
            color_line = '配色模式：保持黑白。只允许黑/白/灰层次，不允许彩色渗入。'
        elif color_mode == 'single':
            color_line = f'配色模式：单色上色。主色={main_color or "#6750A4"}，其余区域做明暗同色系变化。'
        elif color_mode == 'custom':
            color_line = (
                f'配色模式：高级配色。主色={main_color or "#6750A4"}，'
                f'辅色={sub_color or "#A78BFA"}，点缀色={accent_color or "#F59E0B"}。'
            )
        else:
            color_line = '配色模式：自动配色（推荐），依据版型与风格基因自动生成高级配色。'

        prompt = (
            '请把输入的服装线稿转换为高质感款式图。\n'
            '硬约束：严格保持线稿结构，不得改动领口、袖型、分割线、门襟和衣长比例。\n'
            + style_rule + '\n'
            + color_line + '\n'
            '材质表现需真实：阴影层次干净、褶皱方向符合重力、避免塑料感。\n'
            '画面要求：商业美感、统一调性、背景简洁、9:16竖版。'
        )

        parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(lineart_image, 1200, 80)}},
            {'text': prompt},
        ]
        return self._call_flash(parts, num_images, quality=quality, aspect_ratio='9:16')

    def style_remodel(self, style_image, edit_instruction, num_images=1, quality='2k', mask_path=None):
        instruction = str(edit_instruction or '').strip()
        if not instruction:
            raise RuntimeError('款改款缺少修改描述。')

        profile = self.MATERIAL_PROFILES.get('default', {})
        physics_rules = self._compile_physics_constraints({
            'name': profile.get('name', '常规服装面料'),
            'drape': profile.get('drape', '中'),
            'stiffness': profile.get('stiffness', '中'),
            'thickness': profile.get('thickness', '中'),
            'stretch': profile.get('stretch', '低'),
            'sheerness': profile.get('sheerness', '低'),
            'gsm': None,
        }, '')

        use_mask = bool(mask_path and os.path.exists(mask_path))
        if use_mask:
            mode_line = '本次为局部蒙版改款：白色区域允许修改，黑色区域必须保持不变。'
        else:
            mode_line = '本次为自动改款：尽量只改指令指定部位。'

        feature_rules = self._feature_constraint_bundle('style_remodel')
        lighting_constraint = '光影约束：保持统一光源方向，避免多光源或光源混乱导致的光影错误，确保光影一致性。'
        
        # 添加光影方向约束
        lighting_direction_constraint = '光影方向约束：光源统一从左上角或右上角照射，确保所有阴影方向一致，禁止多光源造成的光影混乱。'
        
        prompt = (
            '你将进行服装款改款任务。\n'
            '用户会提供一张款式图和一条改款指令。\n'
            f'改款指令：{instruction}\n'
            f'{mode_line}\n'
            '必须严格执行：\n'
            '1. 仅修改指令明确提到的部位；未提及区域保持完全不变。\n'
            '2. 保持人物、姿态、面料质感、光影、背景、镜头构图不变。\n'
            '3. 修改结果必须符合真实服装结构、版型逻辑与工艺可生产性。\n'
            '4. 缝位、领口、袖窿、门襟、下摆等连接关系必须合理。\n'
            + feature_rules + '\n'
            + physics_rules + '\n'
            + lighting_constraint + '\n'
            + lighting_direction_constraint + '\n'
            '输出要求：9:16 竖版服装商业效果图。'
            '硬约束：褶皱方向必须向下，符合重力逻辑，不得向上飘或反向。'
        )

        parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, 1200, 76)}},
        ]
        if use_mask:
            parts.append({'inlineData': {'mimeType': 'image/png', 'data': self.image_to_base64(mask_path, 1200, 88)}})
        parts.append({'text': prompt})
        return self._call_flash(parts, num_images, quality=quality, aspect_ratio='9:16')

    def fabric_replace(self, style_image, fabric_image, fabric_info, num_images=1, quality='2k'):
        info = fabric_info or {}
        fabric_name = str(info.get('name', '') or '')
        composition = str(info.get('composition', '') or '')
        weight = str(info.get('weight', '') or '')
        width = str(info.get('width', '') or '')
        size = str(info.get('size', '') or '')
        replace_part = str(info.get('replace_part', 'full') or 'full')
        lock_color = bool(info.get('lock_color', True))

        if replace_part == 'upper':
            replace_part_text = '上装（上半身服装区域）'
        elif replace_part == 'lower':
            replace_part_text = '下装（下半身服装区域）'
        else:
            replace_part_text = '全身服装区域'

        color_rule = '面料颜色必须严格与面料上传图一致，不允许自动偏色。' if lock_color else '尽量保持与面料上传图接近的颜色。'
        profile = self._resolve_material_profile(fabric_name, composition, weight)
        physics_rules = self._compile_physics_constraints(profile, size)
        four_layer_rules = self._compile_four_layer_constraints(info)
        physics_state = solve_fabric_physics(info, profile)
        physics_2d_rules = compile_physics_prompt(physics_state)
        self.last_fabric_physics_qc = quick_physics_qc(physics_state)
        print(f"面料画像 key={profile.get('key')} gsm={profile.get('gsm')} name={profile.get('name')}")

        feature_rules = self._feature_constraint_bundle('fabric_replace', info)
        prompt = (
            '请把款式图中的指定服装区域替换为上传面料，并保持真实可生产效果。\n'
            '输出要求：9:16竖版服装图。\n'
            f'替换范围：{replace_part_text}\n'
            f'面料名称：{fabric_name}\n'
            f'面料成分：{composition}\n'
            f'面料克重：{weight}\n'
            f'面料门幅：{width}\n'
            f'面料实拍尺寸：{size}\n'
            f'{color_rule}\n'
            + feature_rules + '\n'
            + four_layer_rules + '\n'
            + physics_rules + '\n'
            + physics_2d_rules + '\n'
            '如果面料图是小样（例如 2cm×5cm / 20cm×20cm），必须按小样物理尺度理解图案密度，保持小花/小纹理比例，'
            '不要误生成成超大花。\n'
            '图案比例优先遵循面料图真实纹样密度；在服装上呈现时保持自然重复与连续，不放大到失真。\n'
            '保持人物、姿势、光影、背景与构图不变，只替换面料。'
            '硬约束：褶皱方向必须向下，符合重力逻辑，不得向上飘或反向。'
        )

        parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, 1200, 76)}},
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(fabric_image, 1100, 74)}},
            {'text': prompt},
        ]
        return self._call_flash(parts, num_images, quality=quality, aspect_ratio='9:16')

    def fabric_to_style_generate(self, fabric_image, fabric_info, num_images=1, quality='2k'):
        info = fabric_info or {}
        fabric_desc = str(info.get('fabric_desc', '') or '').strip()
        composition = str(info.get('composition', '') or '').strip()
        weight = str(info.get('weight', '') or '').strip()
        shot_size = str(info.get('shot_size', '') or '').strip()
        user_style_desc = str(info.get('user_style_desc', '') or '').strip()
        silhouette_pref = str(info.get('silhouette_pref', '自动') or '自动').strip()
        season_pref = str(info.get('season_pref', '自动') or '自动').strip()
        audience_pref = str(info.get('audience_pref', '自动') or '自动').strip()
        scene_pref = str(info.get('scene_pref', '自动') or '自动').strip()
        white_bg_only = bool(info.get('white_bg_only', False))
        full_body_model = bool(info.get('full_body_model', True))

        profile = self._resolve_material_profile(fabric_desc, composition, weight)
        physics_rules = self._compile_physics_constraints(profile, shot_size)
        feature_rules = self._feature_constraint_bundle('text_to_style', {'style_gene': 'minimal_luxury'})

        pref_clauses = []
        if silhouette_pref and silhouette_pref != '自动':
            pref_clauses.append(f'版型偏好：{silhouette_pref}')
        if season_pref and season_pref != '自动':
            pref_clauses.append(f'季节：{season_pref}')
        if audience_pref and audience_pref != '自动':
            pref_clauses.append(f'目标人群：{audience_pref}')
        if scene_pref and scene_pref != '自动':
            pref_clauses.append(f'场景：{scene_pref}')
        pref_text = '；'.join(pref_clauses) if pref_clauses else '无明确偏好（自动）'

        if user_style_desc:
            style_rule = (
                f'用户指定风格/款式/季节：{user_style_desc}。'
                f'辅助偏好：{pref_text}。'
                '请严格按用户描述生成，并与面料特性匹配。'
            )
        else:
            style_rule = (
                '用户未提供具体风格。请基于2026市场流行趋势与爆款版型进行可控随机生成1套可售卖设计。'
                f'若存在辅助偏好，请优先遵循：{pref_text}。'
                '风格可在通勤简约、法式优雅、轻运动休闲、新中式轻奢中自适应选择。'
            )

        bg_rule = '背景要求：纯白棚拍背景（白无影），禁止复杂场景与道具。' if white_bg_only else '背景要求：简洁干净，可为极简摄影棚或轻场景。'
        body_rule = '模特构图：必须全身完整入镜（含头部与鞋部），服装上下装比例完整可见。' if full_body_model else '模特构图：可输出半身或三分之二身，重点展示服装细节与面料表现。'
        ecommerce_stability_rule = ''
        if scene_pref == '电商主图' and white_bg_only:
            ecommerce_stability_rule = (
                '电商主图增强约束：采用正向或微侧标准站姿，不做夸张动作；'
                '服装主体完整居中，避免裁切关键部位（领口、袖口、门襟、下摆）；'
                '保证主图可直接用于上架展示。\n'
            )

        prompt = (
            '你是服装设计与商业视觉专家。请仅根据输入面料图生成服装款式图（不需要保留原人物）。\n'
            '输出要求：16:9横版、三位一体（正面+侧面+背面）同图展示、写真级写实风格、商业高清细节。\n'
            f'面料描述：{fabric_desc or "未提供"}\n'
            f'面料成分：{composition or "未提供"}\n'
            f'面料克重：{weight or "未提供"}\n'
            f'面料实拍尺寸：{shot_size or "未提供"}\n'
            f'{bg_rule}\n'
            f'{body_rule}\n'
            + ecommerce_stability_rule
            + style_rule + '\n'
            + feature_rules + '\n'
            + physics_rules + '\n'
            '硬约束：\n'
            '1) 单张图中必须同时包含三视图：正面、侧面、背面；三者服装款式、颜色、面料纹理完全一致。\n'
            '2) 三视图必须完整可见，不得缺失头肩或下摆关键结构，构图清晰均衡。\n'
            '3) 服装结构必须真实可生产，领口/袖窿/门襟/下摆/省道合理。\n'
            '4) 面料纹理比例必须符合实拍尺寸，不得放大失真。\n'
            '5) 画面需为写真级摄影棚质感，细节清晰，避免插画感与塑料感。\n'
            '6) 若为秋冬厚料，体现更强厚度与挺括；若为轻薄春夏料，体现更柔和垂坠。\n'
            '7) 禁止文字、水印、logo与多余装饰。'
            '硬约束：褶皱方向必须向下，符合重力逻辑，不得向上飘或反向。'
        )

        parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(fabric_image, 1300, 80)}},
            {'text': prompt},
        ]
        return self._call_flash(parts, num_images=max(1, int(num_images or 1)), quality=quality, aspect_ratio='16:9')

    def _print_replace_quality_check(self, source_image_path, output_image_path):
        reasons = []
        try:
            with Image.open(source_image_path) as src_img, Image.open(output_image_path) as out_img:
                src = src_img.convert('RGB')
                out = out_img.convert('RGB')
                sw, sh = src.size
                ow, oh = out.size
                src_ratio = (sw / sh) if sh else 0
                out_ratio = (ow / oh) if oh else 0
                if abs(src_ratio - out_ratio) > 0.25:
                    reasons.append(f'输出构图比例偏差过大({ow}:{oh})')

                src_small = src.resize((512, 512), Image.LANCZOS)
                out_small = out.resize((512, 512), Image.LANCZOS)

                src_gray = src_small.convert('L')
                out_gray = out_small.convert('L')
                src_edge = src_gray.filter(ImageFilter.FIND_EDGES)
                out_edge = out_gray.filter(ImageFilter.FIND_EDGES)
                src_edge_mean = ImageStat.Stat(src_edge).mean[0]
                out_edge_mean = ImageStat.Stat(out_edge).mean[0]
                if src_edge_mean > 1 and (out_edge_mean / src_edge_mean) < 0.58:
                    reasons.append('服装结构边缘保留不足')

                diff = ImageStat.Stat(ImageChops.difference(src_small, out_small)).mean
                diff_mean = sum(diff) / len(diff)
                if diff_mean < 4:
                    reasons.append('印花替换变化幅度过低')
                if diff_mean > 80:
                    reasons.append('整体改动过大，疑似破坏原服装结构')

                src_sat = src_small.convert('HSV').split()[1]
                out_sat = out_small.convert('HSV').split()[1]
                src_sat_mean = ImageStat.Stat(src_sat).mean[0]
                out_sat_mean = ImageStat.Stat(out_sat).mean[0]
                if src_sat_mean > 1 and (out_sat_mean / src_sat_mean) > 2.6:
                    reasons.append('颜色饱和度异常偏高，可能失真')

            return len(reasons) == 0, reasons
        except Exception as e:
            return False, [f'质检异常: {e}']

    def _analyze_pattern_scale(self, print_image_path):
        """AI自动识别图案尺度"""
        try:
            with Image.open(print_image_path) as img:
                # 获取图像尺寸
                width, height = img.size
                
                # 转换为灰度图进行简单分析
                gray = img.convert('L')
                
                # 计算基本的图案密度
                # 这里是一个简化的分析，实际应用中可以使用更复杂的图像分析算法
                # 计算图像的像素统计信息来估算图案大小
                hist = gray.histogram()
                
                # 简单判断是否为小花/大花图案
                # 这里使用简单的启发式方法
                contrast = ImageStat.Stat(gray).variance[0]
                
                # 估算图案大小
                if width <= 50 or height <= 50:
                    return "小样面料（5cm×5cm或更小），图案密集度高，单个图案元素约1-2cm"
                elif width <= 100 or height <= 100:
                    return "小样面料（10cm×10cm左右），图案密度中等，单个图案元素约2-4cm"
                else:
                    return f"面料实拍尺寸为{width}×{height}像素，需根据实际物理尺寸确定图案尺度。若为{width/10:.0f}cm×{height/10:.0f}cm实拍，则单个图案元素约2-5cm"
        except Exception as e:
            print(f"图案尺度分析失败: {e}")
            return "无法自动分析图案尺度，请手动提供尺寸信息"

    def print_replace(self, style_image, print_image, print_size, num_images=1, quality='2k', material_info=None):
        info = material_info or {}
        base_name = str(info.get('name', '') or '')
        base_composition = str(info.get('composition', '') or '')
        base_weight = str(info.get('weight', '') or '')

        # AI自动识别图案尺度
        if not print_size or print_size.strip() == '' or print_size.strip() == '未知':
            auto_pattern_scale = self._analyze_pattern_scale(print_image)
            print(f"AI自动识别图案尺度: {auto_pattern_scale}")
            # 使用AI识别结果作为打印尺寸信息
            print_size = auto_pattern_scale

        profile = self._resolve_material_profile(base_name, base_composition, base_weight)
        physics_rules = self._compile_physics_constraints(profile, print_size)
        print(f"印花底布画像 key={profile.get('key')} gsm={profile.get('gsm')} name={profile.get('name')}")

        feature_rules = self._feature_constraint_bundle('print_replace')
        prompt = (
            '请替换服装上的印花，不改变服装版型与材质真实感。\n'
            f'印花实际尺寸：{print_size}。\n'
            '输出要求：9:16竖版服装图。\n'
            f'底布参考名称：{base_name or "未提供"}。\n'
            f'底布参考成分：{base_composition or "未提供"}。\n'
            f'底布参考克重：{base_weight or "未提供"}。\n'
            + feature_rules + '\n'
            + physics_rules + '\n'
            '必须保持印花尺度与密度符合实际尺寸，不得放大或缩小失真。\n'
            '只替换印花图案，不改变原有服装结构、光影、褶皱方向与材质质感。'
            '硬约束：褶皱方向必须向下，符合重力逻辑，不得向上飘或反向。'
        )
        parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, 1200, 76)}},
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(print_image, 1100, 74)}},
            {'text': prompt},
        ]
        first_paths = self._call_flash(parts, num_images, quality=quality, aspect_ratio='9:16')
        if not first_paths:
            self.last_print_qc = {'passed': False, 'reasons': ['未返回图片'], 'stage': 'first'}
            return first_paths

        first_ok, first_reasons = self._print_replace_quality_check(style_image, first_paths[0])
        if first_ok:
            self.last_print_qc = {'passed': True, 'reasons': [], 'stage': 'first'}
            print('印花质检通过：首次生成')
            return first_paths

        print(f"印花质检未通过，准备自动重试一次，原因: {', '.join(first_reasons)}")
        retry_prompt = prompt + '\n再次强调：仅替换印花图案，必须保留原服装结构、光影与材质逻辑，印花比例严格按实际尺寸。'
        retry_parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, 1200, 76)}},
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(print_image, 1100, 74)}},
            {'text': retry_prompt},
        ]
        retry_paths = self._call_flash(retry_parts, num_images, quality=quality, aspect_ratio='9:16')
        if not retry_paths:
            self.last_print_qc = {'passed': False, 'reasons': first_reasons, 'stage': 'retry_none'}
            return first_paths

        retry_ok, retry_reasons = self._print_replace_quality_check(style_image, retry_paths[0])
        if retry_ok:
            self.last_print_qc = {'passed': True, 'reasons': first_reasons, 'stage': 'retry'}
            print('印花质检通过：重试后通过')
            return retry_paths

        self.last_print_qc = {'passed': False, 'reasons': retry_reasons, 'stage': 'retry'}
        print(f"印花质检仍未通过，返回重试结果，原因: {', '.join(retry_reasons)}")
        return retry_paths

    def extract_garment_front(self, style_image, garment_type='top', num_images=1, quality='2k'):
        garment_map = {
            'top': '上装',
            'bottom': '下装',
            'dress': '连身服',
            'set': '上下套装',
            'shoes': '鞋子',
            'hat': '帽子',
            'bag': '手提包',
        }
        garment_text = garment_map.get(garment_type, '上装')
        prompt = (
            '从输入款式图中提取指定服装/配饰单品，并重建为白底正面展示图。\n'
            f'目标品类：{garment_text}。\n'
            '输入图可能是模特上身照、平铺照、衣架图或局部遮挡图。\n'
            '输出必须仅保留该单品，其他人物、皮肤、背景、道具全部删除。\n'
            '输出要求：\n'
            '- 纯白背景；\n'
            '- 只输出单个物品的正面视角；\n'
            '- 与原实物一致：版型比例、领口/袖口/口袋/门襟/鞋面结构/包型结构必须一致；\n'
            '- 即使原图有褶皱或遮挡，也要依据服装结构推断合理正面形态，禁止不合逻辑的悬空、穿模、错位结构；\n'
            '- 保持真实物理逻辑：重力方向、受力褶皱、厚薄层次、缝线位置应合理；\n'
            '- 适合商品展示图风格，清晰干净。'
        )
        parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, 1400, 80)}},
            {'text': prompt}
        ]
        return self._call_flash(parts, num_images, quality=quality, aspect_ratio='1:1')

    def pattern_extract(self, style_image, num_images=1, extract_mode='auto', mask_image=None, quality='2k'):
        parts = [{'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, 1200, 76)}}]
        if mask_image:
            parts.append({'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(mask_image, 1100, 74)}})
        parts.append({'text': '提取图案，白底清晰输出，保留清晰纹样细节，9:16竖版输出。'})
        return self._call_flash(parts, num_images, quality=quality, aspect_ratio='9:16')

    def _lineart_quality_check(self, image_path):
        reasons = []
        try:
            with Image.open(image_path) as img:
                rgb = img.convert('RGB')
                w, h = rgb.size
                ratio = (w / h) if h else 0
                target_ratio = 16 / 9
                if abs(ratio - target_ratio) > 0.2:
                    reasons.append(f'宽高比异常({w}:{h})')

                gray = rgb.convert('L')
                hist = gray.histogram()
                total = max(1, sum(hist))
                white_ratio = sum(hist[245:256]) / total
                mid_ratio = sum(hist[80:220]) / total

                border = max(2, min(w, h) // 20)
                border_l = gray.crop((0, 0, border, h))
                border_r = gray.crop((w - border, 0, w, h))
                border_t = gray.crop((0, 0, w, border))
                border_b = gray.crop((0, h - border, w, h))
                border_hist = [0] * 256
                for piece in [border_l, border_r, border_t, border_b]:
                    ph = piece.histogram()
                    for i in range(256):
                        border_hist[i] += ph[i]
                border_total = max(1, sum(border_hist))
                border_white_ratio = sum(border_hist[245:256]) / border_total

                hsv = rgb.convert('HSV')
                sat_hist = hsv.split()[1].histogram()
                sat_total = max(1, sum(sat_hist))
                sat_sum = sum(i * sat_hist[i] for i in range(256))
                sat_mean = sat_sum / sat_total

                if border_white_ratio < 0.82:
                    reasons.append('边缘背景不够白')
                if white_ratio < 0.68:
                    reasons.append('整体底色偏灰')
                if mid_ratio > 0.24:
                    reasons.append('灰阶纹理过多')
                if sat_mean > 20:
                    reasons.append('存在明显彩色纹理')

            return len(reasons) == 0, reasons
        except Exception as e:
            return False, [f'质检异常: {e}']

    def custom_model_generate(self, description_text, num_images=1, quality='2k', reference_image=None):
        desc = str(description_text or '').strip()
        if not desc:
            raise RuntimeError('请先填写模特参数描述。')

        prompt = (
            '请生成服装电商用写实人体模特图，纯白背景，无阴影杂物，无道具，无场景元素。\n'
            '模特必须符合现实人体比例与生理逻辑，尤其是腿长、肩宽、胸腰臀比例必须可落地。\n'
            '年龄、体型、身高、体重、围度参数必须统一，不可互相矛盾。\n'
            '服装固定为：抹胸 + 贴身短裤（或用户描述的同类基础贴身服装），不得穿外套。\n'
            '整体风格：写实摄影棚效果，正面全身，细节清晰，可直接用于服装打版参考。\n'
            f'用户参数与要求：{desc}\n'
            '输出要求：9:16 竖版，人物完整入镜，纯白背景。'
        )

        parts = []
        if reference_image:
            parts.append({'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(reference_image, 1200, 78)}})
            parts.append({'text': '请在保持参考人物身份特征的前提下，结合参数进行写实重建。'})
        parts.append({'text': prompt})
        return self._call_flash(parts, num_images, quality=quality, aspect_ratio='9:16')

    def _derive_tryon_attributes(self, user_prompt=''):
        text = str(user_prompt or '').lower()
        attrs = {
            'style': '简约通勤',
            'bottom': '高腰直筒长裤',
            'color': '中低饱和中性色（灰/米白/黑）',
            'material': '梭织或细针织，质感干净',
            'scene': '简洁室内空间（展厅/工作室）',
            'lighting': '柔和主光 + 轻微侧光，阴影自然',
            'lens': '50mm 人像视角，轻微景深'
        }

        sporty_keys = ['运动', '休闲', '街头', '卫衣', '球鞋', '活力']
        formal_keys = ['通勤', '商务', '西装', '衬衫', '职业', '正式']
        elegant_keys = ['优雅', '轻奢', '法式', '温柔', '连衣裙', '高级']

        if any(k in text for k in sporty_keys):
            attrs.update({
                'style': '运动休闲',
                'bottom': '运动裤或牛仔直筒裤',
                'color': '低饱和或经典对比色，避免荧光',
                'material': '棉感针织/牛仔，偏日常',
                'scene': '城市街景或极简运动空间',
                'lighting': '自然日光，方向统一',
                'lens': '35-50mm 生活方式视角'
            })
        elif any(k in text for k in formal_keys):
            attrs.update({
                'style': '通勤商务',
                'bottom': '西裤或中长半裙',
                'color': '同色系或邻近色，偏冷静',
                'material': '顺滑梭织，垂感稳定',
                'scene': '办公楼/会议室/现代室内',
                'lighting': '柔和棚拍光，低反差',
                'lens': '50mm 商业人像视角'
            })
        elif any(k in text for k in elegant_keys):
            attrs.update({
                'style': '优雅轻奢',
                'bottom': '垂坠感半裙或修身长裤',
                'color': '中低饱和暖灰/奶油色系',
                'material': '缎感或细腻针织',
                'scene': '精品店/艺术展陈空间',
                'lighting': '柔光主导，边缘高光克制',
                'lens': '50-85mm 质感人像视角'
            })

        return attrs

    def _recommend_tryon_template(self, attrs):
        style = str((attrs or {}).get('style', ''))
        if '运动' in style:
            return 'street'
        if '商务' in style or '通勤' in style:
            return 'commercial'
        if '优雅' in style or '轻奢' in style:
            return 'indoor_luxe'
        return 'commercial'

    def _build_tryon_prompt(self, user_prompt='', pose_template='auto', style_template='auto', garment_mode='full'):
        custom_text = str(user_prompt or '').strip()
        attrs = self._derive_tryon_attributes(custom_text)

        pose_map = {
            'auto': '自然放松站姿，肩颈放松，重心自然偏移，表情自然不过度夸张。',
            'walk': '通勤走动姿态，一脚前迈，手臂自然摆动，神态自信自然。',
            'lookback': '回眸半步姿态，身体微转，视线轻回头，动作柔和。',
            'lean': '轻倚站姿，重心微偏，手部动作自然，避免僵直站桩。',
            'street': '街拍抓拍微动态，步态轻快，姿态不对称且自然。',
        }
        template_map = {
            'commercial': '高端女装商业宣传片，自动替换高级简约室内光影背景，柔和自然光，浅景深，色彩高级柔和。',
            'street': '高端时尚街拍风，自动生成真实城市街道或轻奢咖啡馆背景，自然光影，时尚杂志氛围。',
            'studio_white': '专业服装商业棚拍，纯白高级背景，柔和均匀影棚灯光，电商主图质感。',
            'indoor_luxe': '轻奢室内大片，现代展厅或艺术空间背景，柔和侧光与高级层次阴影。',
            'new_chinese': '新中式时尚大片，极简东方美学空间，朦胧窗景与水墨意境，电影级国风色调。',
        }
        pose_text = pose_map.get(pose_template, pose_map['auto'])
        selected_template = style_template if style_template in template_map else self._recommend_tryon_template(attrs)
        template_text = template_map.get(selected_template, template_map['commercial'])

        if custom_text:
            scene_text = f'在以下用户要求基础上执行并保持整体调性一致：{custom_text}'
        else:
            scene_text = (
                f'先分析上衣产品属性关键词（风格、版型、材质、色彩、正式度），'
                f'再自动生成匹配下装属性：{attrs["bottom"]}；'
                f'色彩策略：{attrs["color"]}；材质策略：{attrs["material"]}；'
                f'再选择匹配背景环境：{attrs["scene"]}；'
                f'光线与镜头：{attrs["lighting"]}，{attrs["lens"]}。'
            )

        garment_mode_text_map = {
            'full': '输入为全身单品（连衣裙/连体），不得改动该单品结构与细节。',
            'split': '输入为上装+下装，必须按两件原始搭配试穿，严禁改色改款改结构。',
            'top_only': '输入仅上装，必须保持上装完全不变，自动补齐匹配下装。',
            'bottom_only': '输入仅下装，必须保持下装完全不变，自动补齐匹配上装。',
        }
        garment_mode_text = garment_mode_text_map.get(garment_mode, garment_mode_text_map['full'])

        prompt = (
            '请执行写实模特试穿任务。\n'
            '输入包含服装图（可为单品或上下装组合），以及可选的模特参考图。\n'
            '你必须按“调性一致”流程生成：\n'
            'A. 先提取上衣产品属性关键词（风格、廓形、材质感、色彩体系、季节感、正式度）；\n'
            'B. 基于这些关键词自动推导匹配下装（仅生成可搭配下装，不改动上衣核心结构）；\n'
            'C. 基于整套穿搭选择相匹配的背景场景与灯光；\n'
            'D. 再输出最终试穿图。\n'
            '硬约束：\n'
            f'0. 服装输入模式要求：{garment_mode_text}\n'
            '1. 已提供的服装必须保持一致：颜色、图案、领口、袖型、衣长、廓形、关键分割线不得改变。\n'
            '2. 人体比例与重心必须符合现实规律，避免穿帮、悬浮、穿模。\n'
            '3. 下装或上装的自动补齐必须服务于已提供服装的调性，不允许风格冲突。\n'
            '4. 神态自然、避免僵硬站桩，不要证件照式表情。\n'
            '5. 模特动作自然流畅，符合人体工学，不僵硬，不扭曲，关节合理，姿势真实自然，布料随身体动态自然垂坠。\n'
            f'场景模板：{template_text}\n'
            f'自动搭配策略：{attrs["style"]}。\n'
            f'姿势模板：{pose_text}\n'
            f'场景与搭配要求：{scene_text}\n'
            '输出要求：写实商业效果图，9:16竖版，高清细节。'
            '硬约束：褶皱方向必须向下，符合重力逻辑，不得向上飘或反向。'
        )
        return prompt

    def _score_tryon_naturalness(self, image_path):
        try:
            with Image.open(image_path) as img:
                rgb = img.convert('RGB').resize((384, 640), Image.LANCZOS)
                arr = np.asarray(rgb).astype(np.float32)
                gray = np.mean(arr, axis=2)

                # 边缘密度：过低可能过度平滑，过高可能噪声/结构异常
                gx = np.abs(np.diff(gray, axis=1))
                gy = np.abs(np.diff(gray, axis=0))
                edge_density = (np.mean(gx > 14) + np.mean(gy > 14)) / 2.0

                # 亮度与对比稳定性
                mean_l = float(np.mean(gray))
                std_l = float(np.std(gray))

                # 左右轻微不对称可视作更自然（避免绝对对称站桩）
                mid = gray.shape[1] // 2
                left = gray[:, :mid]
                right = np.fliplr(gray[:, -mid:])
                asym = float(np.mean(np.abs(left - right))) / 255.0

                score = 0.0
                score += max(0.0, 1.0 - abs(edge_density - 0.18) / 0.18) * 40.0
                score += max(0.0, 1.0 - abs(mean_l - 145.0) / 90.0) * 20.0
                score += max(0.0, 1.0 - abs(std_l - 52.0) / 40.0) * 20.0
                score += min(1.0, asym / 0.10) * 20.0
                return float(score)
        except Exception:
            return 0.0

    def virtual_tryon(self, style_image, model_image=None, user_prompt='', quality='2k', pose_template='auto', style_template='auto', num_images=1, garment_mode='full', second_garment_image=None):
        custom_text = str(user_prompt or '').strip()
        prompt = self._build_tryon_prompt(custom_text, pose_template=pose_template, style_template=style_template, garment_mode=garment_mode)

        style_max_side = 1600 if str(quality or '2k').lower() == '4k' else 1280
        model_max_side = 1800 if str(quality or '2k').lower() == '4k' else 1400

        parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, style_max_side, 82)}},
        ]
        if second_garment_image and os.path.exists(second_garment_image):
            parts.append({'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(second_garment_image, style_max_side, 82)}})
            parts.append({'text': '第二张服装图已提供，请按两件原始服装进行组合试穿，禁止改变其款式与颜色。'})
        if model_image and os.path.exists(model_image):
            parts.append({'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(model_image, model_max_side, 84)}})
            parts.append({'text': '请保持参考模特身份特征与体态基线一致。'})
        parts.append({'text': prompt})

        try:
            # 用户有明确输入时，不做提示词优化；仅在自动模式下走系统策略
            enable_prompt_opt = not bool(custom_text)
            try_count = max(1, int(num_images or 1))
            paths = self._call_flash(parts, try_count, quality=quality, aspect_ratio='9:16', enable_bailian=enable_prompt_opt)
        except Exception:
            # 回退到旧逻辑（保底）
            fallback_prompt = (
                '请执行写实模特试穿任务。\n'
                '输入包含服装款式图，以及可选的模特参考图。\n'
                '要求：\n'
                '1. 模特穿上输入款式图对应服装，款式结构、领口、袖型、衣长、廓形必须一致。\n'
                '2. 人体比例与重心必须符合现实规律，腿长、肩宽、胸腰臀关系自然。\n'
                '3. 背景与光影必须符合现实物理逻辑，避免穿帮、悬浮、穿模。\n'
                '4. 如无用户描述，自动按服装风格生成合理姿势、搭配和背景。\n'
                f'场景与搭配要求：{custom_text or "根据服装风格自动搭配：包包与配饰简洁高级，姿势自然，背景环境与服装风格一致，光线与阴影方向统一。"}\n'
                '输出要求：写实商业效果图，9:16竖版。'
            '硬约束：褶皱方向必须向下，符合重力逻辑，不得向上飘或反向。'
            )
            fb_parts = [
                {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, style_max_side, 82)}},
            ]
            if second_garment_image and os.path.exists(second_garment_image):
                fb_parts.append({'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(second_garment_image, style_max_side, 82)}})
                fb_parts.append({'text': '第二张服装图已提供，请按两件原始服装进行组合试穿，禁止改变其款式与颜色。'})
            if model_image and os.path.exists(model_image):
                fb_parts.append({'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(model_image, model_max_side, 84)}})
                fb_parts.append({'text': '请保持参考模特身份特征与体态基线一致。'})
            fb_parts.append({'text': fallback_prompt})
            try_count = max(1, int(num_images or 1))
            paths = self._call_flash(fb_parts, try_count, quality=quality, aspect_ratio='9:16', enable_bailian=False)

        # 多图优选：自动挑选自然度最佳结果置顶
        valid_paths = [p for p in (paths or []) if p and os.path.exists(p)]
        if len(valid_paths) > 1:
            scored = sorted([(self._score_tryon_naturalness(p), p) for p in valid_paths], key=lambda x: x[0], reverse=True)
            best = scored[0][1]
            others = [p for _, p in scored[1:]]
            paths = [best] + others
        else:
            paths = valid_paths

        ok = bool(paths and os.path.exists(paths[0]))
        self.last_tryon_qc = {
            'passed': ok,
            'reasons': [] if ok else ['未返回有效试穿图'],
            'stage': 'first' if ok else 'none'
        }
        return paths

    def style_to_lineart(self, style_image, num_images=1, body_part='full', quality='4k', with_annotations=False):
        if body_part == 'upper':
            body_part_text = '仅上装服装部分'
        elif body_part == 'lower':
            body_part_text = '仅下装服装部分'
        else:
            body_part_text = '完整服装部分'

        prompt = (
            '将输入款式图转换为服装生产线稿。\n'
            f'范围：{body_part_text}。\n'
            '只保留服装，不要人物、模特、头部、手脚、皮肤、配饰、场景、背景元素。\n'
            '必须是纯白背景。\n'
            '禁止生成任何面料纹路、印花、花纹、针织肌理、褶皱贴图、材质明暗纹理，只保留服装轮廓线、结构线、缝线、分割线、口袋、门襟、领口、袖口等生产线稿信息。\n'
            '必须在同一张16:9横版图片中同时展示服装正面与背面，两者并排排版。\n'
            '正面和背面必须是同一款服装，结构一致，背面不能再次生成正面。\n'
            + ('需要带中文文字说明，使用简洁专业的服装工艺标注。\n' if with_annotations else '不要生成任何文字说明、尺寸标注、箭头、标签、编号、水印。\n')
            + '输出为清晰、干净、可用于生产的工业线稿，线条准确，只有服装结构。'
        )
        parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, 1200, 76)}},
            {'text': prompt}
        ]

        first_paths = self._call_flash(parts, 1, quality=quality, aspect_ratio='16:9')
        if not first_paths:
            self.last_lineart_qc = {'passed': False, 'reasons': ['未返回图片'], 'stage': 'first'}
            return first_paths

        first_ok, first_reasons = self._lineart_quality_check(first_paths[0])
        if first_ok:
            self.last_lineart_qc = {'passed': True, 'reasons': [], 'stage': 'first'}
            print('线稿质检通过：首次生成')
            return first_paths

        print(f"线稿质检未通过，准备自动重试一次，原因: {', '.join(first_reasons)}")
        retry_prompt = prompt + '\n再次强调：严格保证纯白背景、无面料纹理、仅服装线稿、16:9单图正反并排。'
        retry_parts = [
            {'inlineData': {'mimeType': 'image/jpeg', 'data': self.image_to_base64(style_image, 1200, 76)}},
            {'text': retry_prompt}
        ]
        retry_paths = self._call_flash(retry_parts, 1, quality=quality, aspect_ratio='16:9')
        if not retry_paths:
            self.last_lineart_qc = {'passed': False, 'reasons': first_reasons, 'stage': 'retry_none'}
            return first_paths

        retry_ok, retry_reasons = self._lineart_quality_check(retry_paths[0])
        if retry_ok:
            self.last_lineart_qc = {'passed': True, 'reasons': first_reasons, 'stage': 'retry'}
            print('线稿质检通过：重试后通过')
            return retry_paths

        self.last_lineart_qc = {'passed': False, 'reasons': retry_reasons, 'stage': 'retry'}
        print(f"线稿质检仍未通过，返回重试结果，原因: {', '.join(retry_reasons)}")
        return retry_paths


_ai_model_instance = None


def get_ai_model(api_key=None, force_new=False, model_provider='yunwu'):
    global _ai_model_instance
    if force_new or _ai_model_instance is None:
        _ai_model_instance = AIModel(api_key=api_key, model_provider=model_provider)
    return _ai_model_instance

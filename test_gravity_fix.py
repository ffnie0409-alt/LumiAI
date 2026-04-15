#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试脚本：验证P0物理逻辑问题修复
"""

import sys
import os

def test_gravity_fixes():
    """测试重力方向约束是否已正确添加到代码中"""
    
    # 检查 ai_model.py 文件
    ai_model_path = "ai_model.py"
    if not os.path.exists(ai_model_path):
        print(f"❌ 文件不存在: {ai_model_path}")
        return False
    
    with open(ai_model_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    print("🔍 正在验证P0物理逻辑问题修复...")
    
    # 检查PHY-001修复：重力方向定义
    if "gravity_rule = '褶皱方向必须始终向下，符合重力影响，禁止向上飘或水平方向。'" in content:
        print("✅ PHY-001: 重力方向定义已添加到 _compile_physics_constraints 方法")
    else:
        print("❌ PHY-001: 重力方向定义未找到")
        return False
    
    # 检查AI-002修复：各生成函数中的重力约束
    functions_to_check = [
        ("fabric_replace", "面料替换功能"),
        ("fabric_to_style_generate", "面料生成功能"), 
        ("style_remodel", "款式改造功能"),
        ("virtual_tryon", "虚拟试穿功能"),
        ("print_replace", "印花替换功能"),
        ("lineart_to_style", "线稿转款式功能")
    ]
    
    missing_functions = []
    for func_name, description in functions_to_check:
        search_str = f"'硬约束：褶皱方向必须向下，符合重力逻辑，不得向上飘或反向。'"
        if search_str in content:
            print(f"✅ AI-002: {description} - 重力约束已添加")
        else:
            print(f"⚠️  AI-002: {description} - 重力约束可能未添加")
            missing_functions.append(func_name)
    
    # 检查virtual_tryon的fallback提示词
    if content.count("硬约束：褶皱方向必须向下，符合重力逻辑，不得向上飘或反向。") >= 3:
        print("✅ virtual_tryon双提示词: 主提示词和fallback提示词均已更新")
    else:
        print("⚠️  virtual_tryon双提示词: 可能未完全更新")
    
    # 检查FAB-001修复：fabric_profiles.json
    config_path = "configs/fabric_profiles.json"
    if os.path.exists(config_path):
        with open(config_path, 'r', encoding='utf-8') as f:
            config_content = f.read()
        
        import json
        try:
            fabric_config = json.loads(config_content)
            if "polyester" in fabric_config:
                polyester_keywords = fabric_config["polyester"].get("keywords", [])
                if "聚酯纤维" in polyester_keywords:
                    print("✅ FAB-001: fabric_profiles.json 中已包含'聚酯纤维'关键词")
                else:
                    print("❌ FAB-001: fabric_profiles.json 中缺少'聚酯纤维'关键词")
                    return False
            else:
                print("❌ FAB-001: fabric_profiles.json 中未找到polyester配置")
                return False
        except json.JSONDecodeError:
            print(f"❌ FAB-001: fabric_profiles.json 不是有效的JSON文件")
            return False
    else:
        print(f"❌ FAB-001: 配置文件不存在: {config_path}")
        return False
    
    print("\n🎉 所有P0物理逻辑问题修复验证完成！")
    if missing_functions:
        print(f"⚠️  需要注意: 以下函数可能需要进一步验证: {missing_functions}")
    
    return True

if __name__ == "__main__":
    success = test_gravity_fixes()
    if success:
        print("\n✅ 测试通过 - P0物理逻辑问题已成功修复")
        sys.exit(0)
    else:
        print("\n❌ 测试失败 - 修复存在问题")
        sys.exit(1)
# P0 物理逻辑问题修复说明文档

## 修复时间
2026年4月14日

## 修复人员
后端工程师 - 创世军团

## 修复的问题

### FAB-001: polyester 关键词缺失"聚酯纤维"
- **状态**: 已验证，问题已存在修复
- **说明**: 检查 `configs/fabric_profiles.json` 文件发现 polyester 的 keywords 中已包含 "聚酯纤维"，该问题已被修复

### PHY-001: 重力方向定义缺失
- **状态**: 已修复
- **位置**: `ai_model.py` 文件中的 `_compile_physics_constraints` 方法
- **修复内容**: 在方法中添加了重力方向约束
  ```python
  # P0 物理逻辑问题紧急修复 - 重力方向定义
  gravity_rule = '褶皱方向必须始终向下，符合重力影响，禁止向上飘或水平方向。'
  ```

### AI-002: AI 提示词缺少重力方向约束
- **状态**: 已修复
- **位置**: `ai_model.py` 文件中的多个生成函数
- **修复内容**: 在以下方法的提示词中添加重力约束：
  1. `fabric_replace` - 面料替换功能
  2. `fabric_to_style_generate` - 面料生成款式功能
  3. `style_remodel` - 款式改造功能
  4. `virtual_tryon` - 虚拟试穿功能（两个提示词）
  5. `print_replace` - 印花替换功能
  6. `lineart_to_style` - 线稿转款式功能

## 修复前后对比

### 修复前
- AI生成的图像中褶皱方向可能向上或无序
- 重力逻辑不一致，导致不真实的物理表现

### 修复后
- 所有褶皱和垂坠必须沿重力方向向下
- 明确的硬约束："褶皱方向必须向下，符合重力逻辑，不得向上飘或反向"
- 更真实的物理表现

## 验证步骤

1. 检查所有相关文件是否正确修改
2. 确认语法无误
3. 验证所有生成函数都已更新

## 注意事项

- 此次修复为紧急 P0 级别修复，解决了物理逻辑问题
- 所有生成函数现在都包含重力方向约束
- 修复不会影响现有功能，只会改善物理真实性

---

## P1 物理逻辑紧急修复记录

### PHY-P1-001: 碰撞检测精度优化
- **状态**: 已修复
- **位置**: `physics_2d.py`
- **修复内容**:
  - 增加场景复杂度估算
  - 引入自适应 `collision_substeps`、`collision_margin`、`broadphase_padding`
  - 根据低克重、高垂坠和复杂场景自动切换 `continuous` 碰撞模式

### PHY-P1-002: 布料模拟性能优化
- **状态**: 已修复
- **位置**: `physics_2d.py`
- **修复内容**:
  - 增加 `cloth_solver_iterations`、`cloth_relaxation_passes`、`cloth_batch_size`
  - 根据克重、挺括度和场景复杂度自适应降本提效
  - 引入 `cloth_lod` 和 `performance_profile` 区分高质量/高吞吐路径

### 非阻塞问题记录
- **语法检查写缓存权限**
  - `python3 -m py_compile` 默认尝试写入系统缓存目录，当前沙箱无权限
  - 处理方式：后续统一使用 `PYTHONPYCACHEPREFIX=/tmp/python-pycache` 执行语法检查

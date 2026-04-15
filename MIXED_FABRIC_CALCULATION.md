# 混纺面料计算文档

## 功能概述
实现了混纺面料的自动解析和物理参数加权计算功能，支持如"65% 棉+35% 涤纶"的混纺面料成分解析，并根据各纤维的物理特性进行加权计算，得到准确的面料物理属性。

## 主要函数

### `_parse_composition(composition)`
解析面料成分字符串，返回纤维类型及其百分比列表。

**参数:**
- composition: 面料成分字符串，如"65% 棉+35% 涤纶"

**返回:**
- 纤维信息列表，包含类型、百分比和名称

### `_normalize_fiber_type(fiber_name)`
标准化纤维类型名称，将不同表达方式统一为标准类型。

**支持的纤维类型:**
- 天然纤维：棉(cotton)、羊毛(wool)、丝(silk)、麻(linen)
- 合成纤维：涤纶(polyester)、尼龙(nylon)、氨纶(spandex)、腈纶(acrylic)、粘胶(viscose)

### `_get_fiber_properties(fiber_type)`
获取各种纤维的基本物理属性。

**属性包括:**
- 垂坠性(drape)
- 挺括性(stiffness) 
- 厚薄度(thickness)
- 弹性(stretch)
- 透感(sheerness)

### `_calculate_mixed_fiber_properties(composition)`
计算混纺面料的加权物理属性，根据各纤维占比进行加权平均。

### `_apply_mixed_fiber_weights(base_profile, mixed_properties)`
将混纺计算出的属性应用到基础面料档案中。

## 计算原理
1. 解析混纺成分，获取各纤维类型及占比
2. 查询各纤维的标准物理属性
3. 按照占比对各属性进行加权计算
4. 将计算结果应用到底层面料档案上

## 示例
输入："65% 棉+35% 涤纶"
输出：基于棉和涤纶物理属性的加权混合面料档案
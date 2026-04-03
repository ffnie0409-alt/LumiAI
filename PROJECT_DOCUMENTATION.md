# 兔线服装设计 AI 助手 - 完整项目文档

## 项目概述

**项目名称**: 兔线 (Tuxian) - 服装设计 AI 助手
**技术架构**: PyQt5 桌面应用 + SQLite 数据库 + 云雾 API (Gemini 2.5 Flash)
**主要功能**:
- 款式替换面料
- 款式替换印花
- 文本生款式图
- 衣服图案提取

---

## 技术栈

### Python 依赖包 (requirements.txt)
```
streamlit
requests
Pillow
zhipuai
dashscope
PyQt5
```

### 核心框架
- **UI 框架**: PyQt5 (跨平台桌面应用)
- **数据库**: SQLite3 (轻量级本地数据库)
- **AI 模型**: 云雾 API (gemini-2.5-flash-image-preview)
- **短信服务**: push.spug.cc (短信验证码)

---

## 项目目录结构

```
trae_projects/
├── main.py                      # 程序入口，AppController 主控制器
├── database.py                  # SQLite 数据库操作
├── ai_model.py                  # AI 模型接口（云雾 API 对接）
├── sms_service.py               # 短信验证码服务
├── requirements.txt             # Python 依赖包
├── app_data.db                  # SQLite 数据库文件（自动生成）
│
├── ui/                          # UI 界面模块
│   ├── __init__.py
│   ├── login_window.py          # 登录/注册/找回密码窗口
│   ├── main_window.py           # 主功能窗口（用户界面）
│   ├── admin_window.py          # 管理员后台窗口
│   └── supplier_window.py       # 供应商窗口（预留）
│
├── user_data/                   # 用户数据（按用户ID分文件夹）
│   ├── {user_id}/
│   │   ├── style_images/        # 历史款式图
│   │   ├── fabric_images/       # 历史印花图
│   │   └── generated_images/    # 历史生成图
│
├── generated_images/            # 旧版生成图片文件夹（兼容）
├── assets/                      # 资源文件
│   └── logo.png
└── .streamlit/                  # 旧版 Streamlit 配置（兼容）
    └── config.toml
```

---

## 数据库设计 (database.py)

### 数据库表结构

#### 1. users 表 - 用户表
```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    phone TEXT UNIQUE,
    password_hash TEXT NOT NULL,
    balance REAL DEFAULT 0.0,
    is_active INTEGER DEFAULT 1,
    is_admin INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
```

#### 2. suppliers 表 - 供应商表（预留）
```sql
CREATE TABLE suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    phone TEXT UNIQUE,
    password_hash TEXT NOT NULL,
    company_name TEXT NOT NULL,
    contact_info TEXT,
    qualification TEXT,
    is_approved INTEGER DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
```

#### 3. fabrics 表 - 面料表（预留）
```sql
CREATE TABLE fabrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    composition TEXT,
    weight TEXT,
    size TEXT,
    image_path TEXT,
    is_approved INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id)
)
```

#### 4. transactions 表 - 交易记录表（预留）
```sql
CREATE TABLE transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    amount REAL NOT NULL,
    description TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
)
```

#### 5. generations 表 - 生成记录表（预留）
```sql
CREATE TABLE generations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    function_type TEXT NOT NULL,
    prompt TEXT,
    image_paths TEXT,
    cost REAL NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
)
```

#### 6. settings 表 - 系统设置表
```sql
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
)
```

**默认设置项**:
- `generation_cost`: 生成费用（默认 1.0）
- `model_provider`: AI 模型提供商（默认 'yunwu'）
- `api_key`: API 密钥
- `fabric_replace_prompt`: 款式替换面料系统提示词
- `print_replace_prompt`: 款式替换印花系统提示词
- `text_to_style_prompt`: 文本生款式图系统提示词
- `extract_pattern_prompt`: 衣服图案提取系统提示词

### 数据库核心方法

```python
# 用户管理
create_user(username, email, password, is_admin=False)
get_user_by_username(username)
get_user_by_id(user_id)
get_user_by_phone(phone)
get_user_by_email(email)
update_user_password(user_id, new_password)
update_user_phone(user_id, phone)
toggle_user_active(user_id)

# 供应商管理（预留）
create_supplier(...)
get_supplier_by_username(username)
approve_supplier(supplier_id)

# 面料管理（预留）
add_fabric(...)
get_approved_fabrics()
approve_fabric(fabric_id)

# 系统设置
get_setting(key, default=None)
set_setting(key, value)

# 初始化
init_db()  # 自动创建表和默认数据
```

**默认管理员账号**:
- 用户名: `admin`
- 密码: `admin123`
- 邮箱: `admin@example.com`

---

## AI 模型对接 (ai_model.py)

### 云雾 API 对接

**API 端点**: `https://yunwu.ai/v1beta/models/gemini-2.5-flash-image-preview:generateContent`

**请求格式**:
```python
payload = {
    "contents": [
        {
            "role": "user",
            "parts": [
                {
                    "inlineData": {
                        "mimeType": "image/png",
                        "data": base64_encoded_image
                    }
                },
                {"text": prompt}
            ]
        }
    ],
    "generationConfig": {
        "responseModalities": ["IMAGE"]
    }
}
```

**响应格式**:
```json
{
    "candidates": [
        {
            "content": {
                "parts": [
                    {
                        "inlineData": {
                            "data": "base64_encoded_image_data"
                        }
                    }
                ]
            }
        }
    ]
}
```

### 核心 AI 方法

```python
# 款式替换面料
fabric_replace(style_image, fabric_image, fabric_info, num_images=1)
# fabric_info = {
#     'name': 面料名称,
#     'composition': 面料成分,
#     'weight': 面料克重,
#     'size': 面料尺寸
# }

# 款式替换印花
print_replace(style_image, print_image, print_size, num_images=1)
# print_size = "宽x高 (cm)"

# 文本生款式图
text_to_image(prompt, num_images=1)

# 图片后处理（确保2K高清）
ensure_2k_resolution(image_path)
```

### 重试机制
- 最大重试次数: 3 次
- 重试间隔: 2 秒
- 失败回退: 模拟生成模式（返回占位路径）

---

## 短信验证码服务 (sms_service.py)

**短信服务商**: push.spug.cc

**核心方法**:
```python
# 发送真实验证码
send_verification_code(phone, app_name="兔线")
# 返回: (success, code_or_error)

# 发送测试验证码（固定 123456）
send_test_code(phone, app_name="兔线")

# 验证验证码
verify_code(phone, code)
# 返回: True/False

# 验证码有效期: 5 分钟 (300 秒)
```

---

## 应用控制器 (main.py)

### AppController 类

**职责**:
- 管理登录窗口和各功能窗口的切换
- 初始化数据库和 AI 模型
- 处理用户登录和登出

**窗口切换逻辑**:
```
登录窗口 (LoginWindow)
    ├─→ 用户登录 ──→ is_admin=True ──→ 管理员后台 (AdminWindow)
    │                              └─→ is_admin=False ─→ 主功能窗口 (MainWindow)
    │
    └─→ 供应商登录 ──→ 供应商窗口 (SupplierWindow)
```

**登录数据格式**:
```python
{
    'type': 'user' | 'supplier' | 'admin',
    'data': user_dict | supplier_dict,
    'is_admin': True | False  # 仅 user 类型时使用
}
```

---

## UI 界面详解

### 1. LoginWindow - 登录窗口 (ui/login_window.py)

**功能**:
- 密码登录 / 短信验证码登录（切换）
- 用户注册（服装设计师 / 面料供应商）
- 找回密码
- 快速测试登录
- 管理员快速登录

**快速测试登录**:
- 用户: testuser / test@example.com
- 密码: Testuser123

**管理员快速登录**:
- 用户: admin / admin@example.com
- 密码: Admin123
- is_admin: True

**UI 设计风格**: 苹果风格
- 大量留白
- 圆角设计
- 柔和阴影
- 卡片式布局
- 极简滚动条

---

### 2. MainWindow - 主功能窗口 (ui/main_window.py)

#### 功能卡片（4个）
1. **款式替换面料** - 款式图 + 面料图 → 新款式图
2. **款式替换印花** - 款式图 + 印花图 → 新款式图
3. **文本生款式图** - 文本描述 → 款式图
4. **衣服图案提取** - 衣服图 → 提取印花图案

#### 款式替换面料页面布局
```
┌─────────────────────────────────────────────────────────────┐
│  款式替换面料                                              │
├─────────────────────┬─────────────────────────────────────┤
│                     │                                     │
│   左边操作区        │         右边生成结果区             │
│                     │                                     │
│  ┌─────────────┐   │  ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐ │
│  │ 款式图上传  │   │  │ 图1 │ │ 图2 │ │ 图3 │ │ 图4 │ │
│  │   (9:16)   │   │  └─────┘ └─────┘ └─────┘ └─────┘ │
│  └─────────────┘   │                                     │
│  ┌─────────────┐   │  [←] [历史生成图片滚动] [→]      │
│  │ 历史款式图  │   │                                     │
│  └─────────────┘   │                                     │
│                     │                                     │
│  ┌─────────────┐   │                                     │
│  │ 面料图上传  │   │                                     │
│  └─────────────┘   │                                     │
│  ┌─────────────┐   │                                     │
│  │ 历史面料图  │   │                                     │
│  └─────────────┘   │                                     │
│                     │                                     │
│  面料参数:          │                                     │
│  - 面料描述         │                                     │
│  - 面料成分         │                                     │
│  - 面料克重         │                                     │
│                     │                                     │
│  生成数量: [1] [2] [3] [4]  │                         │
│                     │                                     │
│  [开始生成]         │                                     │
│                     │                                     │
└─────────────────────┴─────────────────────────────────────┘
```

#### 款式替换印花页面布局
```
┌─────────────────────────────────────────────────────────────┐
│  款式替换印花                                              │
├─────────────────────┬─────────────────────────────────────┤
│                     │                                     │
│   左边操作区        │         右边生成结果区             │
│                     │                                     │
│  ┌─────────────┐   │  ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐ │
│  │ 款式图上传  │   │  │ 图1 │ │ 图2 │ │ 图3 │ │ 图4 │ │
│  │   (9:16)   │   │  └─────┘ └─────┘ └─────┘ └─────┘ │
│  └─────────────┘   │                                     │
│  ┌─────────────┐   │  [←] [历史生成图片滚动] [→]      │
│  │ 历史款式图  │   │                                     │
│  └─────────────┘   │                                     │
│                     │  每张图片下方显示生成时间         │
│  ┌─────────────┐   │                                     │
│  │ 印花图上传  │   │                                     │
│  └─────────────┘   │                                     │
│  ┌─────────────┐   │                                     │
│  │ 历史印花图  │   │                                     │
│  └─────────────┘   │                                     │
│                     │                                     │
│  面料参数:          │                                     │
│  - 面料材质         │                                     │
│  - 面料克重         │                                     │
│                     │                                     │
│  印花尺寸:          │                                     │
│  - 宽度 [____] cm  │                                     │
│  - 高度 [____] cm  │                                     │
│                     │                                     │
│  衣服颜色:          │                                     │
│  ○ 不改变衣服颜色   │                                     │
│  ○ 改变衣服颜色     │                                     │
│                     │                                     │
│  生成数量: [1] [2] [3] [4]  │                         │
│                     │                                     │
│  [开始生成]         │                                     │
│                     │                                     │
└─────────────────────┴─────────────────────────────────────┘
```

#### 核心 UI 组件

**DragDropUploadArea** - 拖拽上传区域
- 支持点击上传和拖拽上传
- 自动保存图片到用户数据目录
- 9:16 比例固定

**DraggableImageSlot** - 可拖动图片槽
- 显示生成图片
- 右键点击下载
- 左键点击放大查看
- 下方显示生成时间（北京时间）

**LoadingDialog** - 加载对话框
- 显示加载动画
- 提示"请耐心等待"

**GenerateWorker** - 后台工作线程
- QThread 子类
- 后台运行 AI 生成任务
- 避免界面卡死

**历史图片去重逻辑**
- 使用图片路径而非 QPixmap 对象来去重
- 新图片插入到列表前面

---

### 3. AdminWindow - 管理员后台 (ui/admin_window.py)

**功能**:
- 用户管理
- 供应商管理
- 面料审核
- 系统设置
  - API Key 设置（云雾 / 通义）
  - 生成费用设置
  - 系统提示词设置（4个功能）

**系统提示词设置**:
- 款式替换面料 - 系统提示词
- 款式替换印花 - 系统提示词
- 文本生款式图 - 系统提示词
- 衣服图案提取 - 系统提示词

---

## 历史图片持久化

### 用户数据目录结构
```
user_data/
└── {user_id}/
    ├── style_images/        # 历史款式图
    ├── fabric_images/       # 历史印花图
    └── generated_images/    # 历史生成图
```

### 加载流程
1. 程序启动时调用 `load_history_images()`
2. 扫描用户数据目录中的图片
3. 按修改时间倒序排列
4. 去重（使用文件路径）
5. 加载到内存列表

### 保存流程
1. 用户上传图片时
2. 自动保存到对应目录
3. 文件名: `{uuid}.png` / `{uuid}.jpeg`
4. 同时添加到内存历史列表（去重）

### 历史生成图片时间戳
- 文件名格式: `YYYYMMDD_HHMMSS_{uuid}.png`
- 从文件名解析时间戳
- 显示格式: `YYYY-MM-DD HH:MM:SS`

---

## 快速启动指南

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 运行程序
```bash
python3 main.py
```

### 3. 快速测试
- 点击"⚡ 快速测试登录"进入普通用户界面
- 点击"🔐 管理员快速登录"进入管理员后台

### 4. 配置 API Key
1. 登录管理员后台
2. 进入"系统设置"
3. 输入云雾 API Key
4. 点击保存

### 5. 开始使用
1. 上传款式图和面料/印花图
2. 填写参数
3. 选择生成数量
4. 点击"开始生成"

---

## 关键代码要点

### 1. sqlite3.Row 转字典
```python
if hasattr(data, 'keys'):
    data = dict(data)
```

### 2. PyQt5 信号槽
```python
self.login_success.connect(self.on_login_success)
```

### 3. QThread 后台任务
```python
worker = GenerateWorker(...)
worker.finished.connect(...)
worker.start()
self.current_worker = worker  # 保持引用
```

### 4. 图片去重
```python
# 错误做法（QPixmap 不可比较）
if pixmap not in self.style_history:

# 正确做法（用路径去重）
if img_path not in self.style_history_paths:
```

### 5. 用户权限判断
```python
is_admin = login_data.get('is_admin', False)
if is_admin:
    # 显示管理员后台
else:
    # 显示普通用户界面
```

---

## 注意事项

1. **数据库文件**: `app_data.db` 会自动创建在项目根目录
2. **用户数据目录**: `user_data/` 会自动创建
3. **API Key**: 需要在管理员后台配置才能使用真实 AI 生成
4. **图片格式**: 支持 PNG, JPG, JPEG, BMP, GIF
5. **生成图片**: 确保是 2K 高清分辨率
6. **历史图片**: 使用文件路径来去重，不是 QPixmap 对象

---

## 版本历史

- **v1.0**: PyQt5 桌面版，4个核心功能，手机号验证，管理员后台

---

**文档结束**

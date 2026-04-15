# ============================================================
# database.py — SQLite 数据库封装
# 职责：
#   1. 建表（首次运行自动建表，后续兼容旧表 ALTER COLUMN）
#   2. 提供所有业务模块所需的 CRUD 方法
#   3. 密码哈希（SHA-256）
# 表清单：
#   users              普通用户（含管理员）
#   suppliers          面料供应商
#   fabrics            供应商上传的面料
#   transactions       交易流水（预留）
#   generations        AI 生成记录（预留）
#   settings           系统配置（API Key、提示词等）
#   production_library 生产图库
# ============================================================

import sqlite3
import hashlib
from datetime import datetime, timedelta
import os
import re
import bcrypt


def _resolve_shared_data_dir():
    """统一数据目录：源码版/打包版共用同一份用户数据。"""
    # 生产环境强制固定目录，彻底杜绝多库问题
    if os.name == 'nt':
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
        return os.path.join(base, 'LumiAI')

    # macOS / Linux
    return os.path.join(os.path.expanduser('~'), '.lumi_ai')


DATA_DIR = _resolve_shared_data_dir()
os.makedirs(DATA_DIR, exist_ok=True)

# 数据库与历史目录统一放到 DATA_DIR，避免运行目录变化导致多库
DB_PATH = os.path.join(DATA_DIR, 'app_data.db')
IMAGES_DIR = os.path.join(DATA_DIR, 'generated_images')
FABRIC_DIR = os.path.join(DATA_DIR, 'fabric_images')

os.makedirs(IMAGES_DIR, exist_ok=True)
os.makedirs(FABRIC_DIR, exist_ok=True)


class Database:
    """
    SQLite 数据库操作类。
    每个方法独立获取/释放连接，避免多线程冲突。
    row_factory = sqlite3.Row 让结果行可按列名访问。
    """

    def __init__(self):
        self.db_path = DB_PATH
        self.init_db()  # 构造时自动建表

    def get_connection(self):
        """创建并返回新的数据库连接，结果行支持列名访问。"""
        conn = sqlite3.connect(self.db_path, timeout=8, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('PRAGMA journal_mode=WAL;')
            conn.execute('PRAGMA synchronous=NORMAL;')
            conn.execute('PRAGMA busy_timeout=5000;')
            conn.execute('PRAGMA foreign_keys=ON;')
        except sqlite3.OperationalError:
            pass
        return conn

    def init_db(self):
        """
        初始化数据库：建表、兼容旧列、插入默认数据。
        重复运行安全（IF NOT EXISTS + try/except）。
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        # ── 用户表 ──────────────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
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
        ''')

        # ── 供应商表 ────────────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS suppliers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT UNIQUE,
                password_hash TEXT NOT NULL,
                company_name TEXT NOT NULL,
                contact_info TEXT,
                qualification TEXT,
                balance REAL DEFAULT 0.0,
                is_approved INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # 旧表兼容：安全添加列（已有则忽略）
        try:
            cursor.execute('ALTER TABLE users ADD COLUMN phone TEXT')
        except sqlite3.OperationalError:
            pass

        for col in ['company_name TEXT', 'position TEXT', 'contact_info TEXT']:
            try:
                cursor.execute(f'ALTER TABLE users ADD COLUMN {col}')
            except sqlite3.OperationalError:
                pass

        try:
            cursor.execute('ALTER TABLE suppliers ADD COLUMN phone TEXT')
        except sqlite3.OperationalError:
            pass

        try:
            cursor.execute('ALTER TABLE suppliers ADD COLUMN balance REAL DEFAULT 0.0')
        except sqlite3.OperationalError:
            pass

        # 登录安全字段：失败计数与临时锁定截止时间
        for alter_sql in [
            'ALTER TABLE users ADD COLUMN failed_login_count INTEGER DEFAULT 0',
            'ALTER TABLE users ADD COLUMN locked_until TEXT',
            'ALTER TABLE suppliers ADD COLUMN failed_login_count INTEGER DEFAULT 0',
            'ALTER TABLE suppliers ADD COLUMN locked_until TEXT',
        ]:
            try:
                cursor.execute(alter_sql)
            except sqlite3.OperationalError:
                pass

        # ── 面料表 ──────────────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS fabrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supplier_id INTEGER NOT NULL,
                name TEXT,
                fabric_no TEXT NOT NULL DEFAULT '',
                composition TEXT,
                weight TEXT,
                width TEXT,
                size TEXT,
                image_path TEXT,
                is_approved INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (supplier_id) REFERENCES suppliers(id)
            )
        ''')

        for col_def in ['fabric_no TEXT', 'width TEXT']:
            try:
                cursor.execute(f'ALTER TABLE fabrics ADD COLUMN {col_def}')
            except sqlite3.OperationalError:
                pass

        # 同一供应商下禁止重复面料编号；不同供应商可重复
        try:
            cursor.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_fabrics_supplier_fabric_no ON fabrics(supplier_id, fabric_no)')
        except sqlite3.OperationalError:
            pass

        # ── 交易记录表（预留）───────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                type TEXT NOT NULL,
                amount REAL NOT NULL,
                description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')

        # ── AI 生成记录表（预留）────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS generations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                function_type TEXT NOT NULL,
                prompt TEXT,
                image_paths TEXT,
                cost REAL NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')

        # ── 预扣费流水（线上扣费闭环）────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS billing_precharges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                scene TEXT,
                amount REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                reason TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                settled_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')

        # ── 生成反馈闭环表（自动优化用）──────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS generation_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                function_type TEXT NOT NULL,
                strategy_version TEXT DEFAULT 'v1',
                input_json TEXT,
                output_paths TEXT,
                physics_score REAL,
                structure_score REAL,
                style_score REAL,
                regenerated INTEGER DEFAULT 0,
                downloaded INTEGER DEFAULT 0,
                favorited INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')

        # ── 登录审计表（防爆破与安全追踪）────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS login_audits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT,
                account_type TEXT,
                account_id INTEGER,
                success INTEGER DEFAULT 0,
                event_type TEXT DEFAULT 'login',
                reason TEXT,
                ip TEXT,
                user_agent TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # ── 卡密充值表 ──────────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS recharge_cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                card_code TEXT UNIQUE NOT NULL,
                amount REAL NOT NULL,
                status TEXT DEFAULT 'unused',
                used_by_user_id INTEGER,
                used_by_account_type TEXT,
                used_by_account_id INTEGER,
                used_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (used_by_user_id) REFERENCES users(id)
            )
        ''')

        for col_def in ['used_by_account_type TEXT', 'used_by_account_id INTEGER']:
            try:
                cursor.execute(f'ALTER TABLE recharge_cards ADD COLUMN {col_def}')
            except sqlite3.OperationalError:
                pass

        # ── 供应商交易记录表 ─────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS supplier_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supplier_id INTEGER NOT NULL,
                type TEXT NOT NULL,
                amount REAL NOT NULL,
                description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (supplier_id) REFERENCES suppliers(id)
            )
        ''')

        # ── 充值安全审计表 ───────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS recharge_audits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_type TEXT,
                account_id INTEGER,
                card_code TEXT,
                success INTEGER DEFAULT 0,
                reason TEXT,
                ip TEXT,
                user_agent TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # ── 系统配置表 ──────────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        ''')

        # 插入默认配置（已存在则跳过）
        default_settings = [
            ('generation_cost', '1.0'),
            ('generation_cost_2k', '1.0'),
            ('generation_cost_4k', '2.0'),
            ('model_provider', 'yunwu'),
            ('api_key', ''),
            # 四个功能的系统提示词模板（支持占位符）
            ('fabric_replace_prompt', (
                "请帮我把款式图中的面料替换成指定的面料。\n\n"
                "面料信息：\n"
                "- 名称：{fabric_name}\n"
                "- 成分：{composition}\n"
                "- 克重：{weight}\n"
                "- 门幅：{width}\n"
                "- 实拍尺寸：{size}\n\n"
                "非常重要的要求：\n"
                "1. 替换范围必须严格为：{replace_part_text}。未指定区域保持原图不变\n"
                "2. 保持款式图中的模特、光影、镜头、画面尺寸完全不变\n"
                "3. 准确展现面料的质感（挺阔性、垂坠感、轻薄度等）\n"
                "4. {color_rule}\n"
                "5. {texture_rule}\n"
                "6. 如果面料有印花图案，请准确展现图案颜色与密度\n"
                "7. 考虑面料实拍尺寸与成衣尺寸的比例关系\n"
                "8. 生成2K分辨率的图片\n"
                "9. 确保是真实可落地的成衣效果，不是概念图\n"
                "10. 颜色是第一优先级，必须完美还原面料上传图颜色"
            )),
            ('print_replace_prompt', (
                "请帮我把款式图中的印花替换成指定的印花。\n\n"
                "印花信息：\n"
                "- 实际尺寸：{print_size}\n\n"
                "要求：\n"
                "1. 保持款式图中的模特、光影、镜头、画面尺寸完全不变\n"
                "2. 只替换印花，不改变面料质感\n"
                "3. 准确展现印花的实际尺寸比例\n"
                "4. 生成2K分辨率的图片\n"
                "5. 确保是真实可落地的成衣效果"
            )),
            ('text_to_style_prompt', "{fashion_prefix}{user_prompt}{series_rules}{lock_rules}"),
            ('extract_pattern_prompt', (
                "请根据我提供的图片，提取其中的刺绣图案或印花图案：\n"
                "{mode_prompt}\n"
                "图片中的图案可能不完整、有遮挡、角度倾斜或局部缺失，请根据现有纹样的结构、风格、线条、元素特征，逻辑推演并补全为完整、对称、规整的完整图案。\n"
                "图案需保持原有风格不变，线条流畅，细节统一，符合服装印花/刺绣的工业应用标准。\n"
                "请输出4K超高清图案图片（3840x3840像素），要求：\n"
                "- 纯白色背景，图案居中展示\n"
                "- 线条清晰锐利无锯齿，细节层次丰富\n"
                "- 颜色还原准确，层次分明\n"
                "- 路径清晰，适合直接用于制版、打版、绣花机输出或面料印花生产\n"
                "- 图案结构必须符合现实服装工艺逻辑，不出现不合理、无法生产的线条或造型\n"
                "- 最终输出4K高分辨率，商业印刷级别品质"
            )),
            ('strategy_version_default', 'v1'),
            ('strategy_rollout_ratio_v2', '0.1'),
        ]
        for key, value in default_settings:
            cursor.execute('SELECT * FROM settings WHERE key = ?', (key,))
            if not cursor.fetchone():
                cursor.execute('INSERT INTO settings (key, value) VALUES (?, ?)', (key, value))

        # ── 生产图库表 ──────────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS production_library (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                image_path TEXT NOT NULL,
                item_no TEXT NOT NULL,
                factory TEXT,
                supplier_name TEXT,
                fabric_no TEXT,
                color_no TEXT,
                line_drawing_path TEXT,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')

        # ── 图案库表 ────────────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS pattern_library (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                image_path TEXT NOT NULL,
                pattern_no TEXT NOT NULL,
                name TEXT,
                style TEXT,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')

        # ── 线稿库表 ────────────────────────────────────────────
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS lineart_library (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                source_image_path TEXT,
                image_path TEXT NOT NULL,
                lineart_no TEXT NOT NULL,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')

        # 默认管理员（首次运行时创建）
        cursor.execute('SELECT * FROM users WHERE is_admin = 1')
        if not cursor.fetchone():
            password_hash = self.hash_password('admin123')
            cursor.execute(
                'INSERT INTO users (username, email, password_hash, is_admin) VALUES (?, ?, ?, ?)',
                ('admin', 'admin@example.com', password_hash, 1)
            )

        conn.commit()
        conn.close()

    # ──────────────────────────────────────────────────────────
    # 密码工具
    # ──────────────────────────────────────────────────────────

    def hash_password(self, password):
        """明文密码 → bcrypt 哈希字符串。"""
        raw = str(password or '').encode('utf-8')
        return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12)).decode('utf-8')

    def _legacy_sha256(self, password):
        return hashlib.sha256(str(password or '').encode('utf-8')).hexdigest()

    def verify_password(self, password, password_hash):
        """验证明文密码是否与哈希匹配（兼容旧 SHA-256）。"""
        plain = str(password or '')
        hashed = str(password_hash or '')
        if not hashed:
            return False
        if hashed.startswith('$2a$') or hashed.startswith('$2b$') or hashed.startswith('$2y$'):
            try:
                return bcrypt.checkpw(plain.encode('utf-8'), hashed.encode('utf-8'))
            except Exception:
                return False
        return self._legacy_sha256(plain) == hashed

    # ──────────────────────────────────────────────────────────
    # 用户 CRUD
    # ──────────────────────────────────────────────────────────

    def create_user(self, username, email, password, is_admin=False):
        """创建用户（无手机号）。重复用户名/邮箱返回 None。新注册用户默认赠送30点（管理员除外）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            password_hash = self.hash_password(password)
            init_balance = 0.0 if is_admin else 30.0
            cursor.execute(
                'INSERT INTO users (username, email, password_hash, is_admin, balance) VALUES (?, ?, ?, ?, ?)',
                (username, email, password_hash, 1 if is_admin else 0, init_balance)
            )
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()

    def create_user_with_phone(self, username, email, phone, password):
        """创建用户（含手机号，短信注册流程）。冲突返回 None。新注册默认赠送30点。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            password_hash = self.hash_password(password)
            cursor.execute(
                'INSERT INTO users (username, email, phone, password_hash, balance) VALUES (?, ?, ?, ?, ?)',
                (username, email, phone, password_hash, 30.0)
            )
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()

    def get_user_by_username(self, username):
        """按用户名查询，返回 sqlite3.Row 或 None。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = cursor.fetchone()
        conn.close()
        return user

    def register_user_login_failure(self, user_id, lock_after=5, lock_minutes=15):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT failed_login_count FROM users WHERE id = ?', (user_id,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return
        failed = int((row['failed_login_count'] or 0)) + 1
        locked_until = None
        if failed >= int(lock_after):
            locked_until = (datetime.utcnow() + timedelta(minutes=int(lock_minutes))).isoformat()
            failed = 0
        cursor.execute('UPDATE users SET failed_login_count = ?, locked_until = ? WHERE id = ?', (failed, locked_until, user_id))
        conn.commit()
        conn.close()

    def reset_user_login_failure(self, user_id):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE users SET failed_login_count = 0, locked_until = NULL WHERE id = ?', (user_id,))
        conn.commit()
        conn.close()

    def is_user_locked(self, user_row):
        ts = (user_row['locked_until'] if user_row and 'locked_until' in user_row.keys() else None)
        if not ts:
            return False
        try:
            return datetime.utcnow() < datetime.fromisoformat(str(ts))
        except Exception:
            return False

    def get_user_by_id(self, user_id):
        """按 ID 查询用户。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))
        user = cursor.fetchone()
        conn.close()
        return user

    def get_user_by_phone(self, phone):
        """按手机号查询用户（短信登录）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE phone = ?', (phone,))
        user = cursor.fetchone()
        conn.close()
        return user

    def get_user_by_email(self, email):
        """按邮箱查询用户（注册去重）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE email = ?', (email,))
        user = cursor.fetchone()
        conn.close()
        return user

    def get_all_users(self):
        """获取所有用户（含最近登录/最近使用），按注册时间倒序（管理员后台用）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT
                u.*,
                (
                    SELECT MAX(la.created_at)
                    FROM login_audits la
                    WHERE la.account_type = 'user'
                      AND la.account_id = u.id
                      AND la.success = 1
                ) AS last_login_at,
                (
                    SELECT MAX(ts)
                    FROM (
                        SELECT MAX(g.created_at) AS ts FROM generations g WHERE g.user_id = u.id
                        UNION ALL
                        SELECT MAX(t.created_at) AS ts FROM transactions t WHERE t.user_id = u.id
                        UNION ALL
                        SELECT MAX(la2.created_at) AS ts
                        FROM login_audits la2
                        WHERE la2.account_type = 'user' AND la2.account_id = u.id AND la2.success = 1
                    ) tmp
                ) AS last_active_at
            FROM users u
            ORDER BY u.created_at DESC
        ''')
        users = cursor.fetchall()
        conn.close()
        return users

    def update_user_balance(self, user_id, amount):
        """更新余额（amount 为正则充值，为负则扣费）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE users SET balance = balance + ? WHERE id = ?', (amount, user_id))
        conn.commit()
        conn.close()

    def update_user_phone(self, user_id, phone):
        """更新手机号，冲突返回 False。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('UPDATE users SET phone = ? WHERE id = ?', (phone, user_id))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()

    def update_user_password(self, user_id, new_password):
        """重置用户密码（找回密码 / 修改密码）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        password_hash = self.hash_password(new_password)
        cursor.execute('UPDATE users SET password_hash = ? WHERE id = ?', (password_hash, user_id))
        conn.commit()
        conn.close()
        return True

    def toggle_user_active(self, user_id):
        """切换用户启用/禁用状态。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT is_active FROM users WHERE id = ?', (user_id,))
        user = cursor.fetchone()
        if user:
            new_status = 0 if user['is_active'] else 1
            cursor.execute('UPDATE users SET is_active = ? WHERE id = ?', (new_status, user_id))
            conn.commit()
        conn.close()

    def update_user_profile(self, user_id, company_name='', position='', contact_info=''):
        """更新用户个人资料（公司名称、职位、联系方式）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'UPDATE users SET company_name=?, position=?, contact_info=? WHERE id=?',
            (company_name, position, contact_info, user_id)
        )
        conn.commit()
        conn.close()

    # ──────────────────────────────────────────────────────────
    # 供应商 CRUD
    # ──────────────────────────────────────────────────────────

    def create_supplier(self, username, email, password, company_name, contact_info, qualification):
        """创建供应商账号（无手机号）。冲突返回 None。新注册默认赠送30点。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            password_hash = self.hash_password(password)
            cursor.execute(
                'INSERT INTO suppliers (username, email, password_hash, company_name, contact_info, qualification, balance) VALUES (?, ?, ?, ?, ?, ?, ?)',
                (username, email, password_hash, company_name, contact_info, qualification, 30.0)
            )
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()

    def create_supplier_with_phone(self, username, email, phone, password, company_name, contact_info, qualification):
        """创建供应商账号（含手机号）。冲突返回 None。新注册默认赠送30点。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            password_hash = self.hash_password(password)
            cursor.execute(
                'INSERT INTO suppliers (username, email, phone, password_hash, company_name, contact_info, qualification, balance) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (username, email, phone, password_hash, company_name, contact_info, qualification, 30.0)
            )
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()

    def get_supplier_by_username(self, username):
        """按用户名查询供应商。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM suppliers WHERE username = ?', (username,))
        supplier = cursor.fetchone()
        conn.close()
        return supplier

    def register_supplier_login_failure(self, supplier_id, lock_after=5, lock_minutes=15):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT failed_login_count FROM suppliers WHERE id = ?', (supplier_id,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return
        failed = int((row['failed_login_count'] or 0)) + 1
        locked_until = None
        if failed >= int(lock_after):
            locked_until = (datetime.utcnow() + timedelta(minutes=int(lock_minutes))).isoformat()
            failed = 0
        cursor.execute('UPDATE suppliers SET failed_login_count = ?, locked_until = ? WHERE id = ?', (failed, locked_until, supplier_id))
        conn.commit()
        conn.close()

    def reset_supplier_login_failure(self, supplier_id):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE suppliers SET failed_login_count = 0, locked_until = NULL WHERE id = ?', (supplier_id,))
        conn.commit()
        conn.close()

    def is_supplier_locked(self, supplier_row):
        ts = (supplier_row['locked_until'] if supplier_row and 'locked_until' in supplier_row.keys() else None)
        if not ts:
            return False
        try:
            return datetime.utcnow() < datetime.fromisoformat(str(ts))
        except Exception:
            return False

    def get_supplier_by_id(self, supplier_id):
        """按 ID 查询供应商。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM suppliers WHERE id = ?', (supplier_id,))
        supplier = cursor.fetchone()
        conn.close()
        return supplier

    def update_supplier_balance(self, supplier_id, amount):
        """更新供应商余额（amount 为正则充值，为负则扣费）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE suppliers SET balance = balance + ? WHERE id = ?', (amount, supplier_id))
        conn.commit()
        conn.close()

    def get_supplier_by_phone(self, phone):
        """按手机号查询供应商（短信登录）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM suppliers WHERE phone = ?', (phone,))
        supplier = cursor.fetchone()
        conn.close()
        return supplier

    def get_supplier_by_email(self, email):
        """按邮箱查询供应商（注册去重）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM suppliers WHERE email = ?', (email,))
        supplier = cursor.fetchone()
        conn.close()
        return supplier

    def get_all_suppliers(self):
        """获取所有供应商，按注册时间倒序。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM suppliers ORDER BY created_at DESC')
        suppliers = cursor.fetchall()
        conn.close()
        return suppliers

    def approve_supplier(self, supplier_id):
        """审核通过供应商（管理员操作）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE suppliers SET is_approved = 1 WHERE id = ?', (supplier_id,))
        conn.commit()
        conn.close()

    def update_supplier_phone(self, supplier_id, phone):
        """更新供应商手机号，冲突返回 False。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('UPDATE suppliers SET phone = ? WHERE id = ?', (phone, supplier_id))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()

    def update_supplier_password(self, supplier_id, new_password):
        """重置供应商密码。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        password_hash = self.hash_password(new_password)
        cursor.execute('UPDATE suppliers SET password_hash = ? WHERE id = ?', (password_hash, supplier_id))
        conn.commit()
        conn.close()
        return True

    def update_supplier_profile(self, supplier_id, company_name, contact_info='', qualification=''):
        """更新供应商资料，公司名称必填。"""
        if not company_name or not company_name.strip():
            raise ValueError('供应商公司名称不能为空')
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'UPDATE suppliers SET company_name=?, contact_info=?, qualification=? WHERE id=?',
            (company_name.strip(), contact_info, qualification, supplier_id)
        )
        conn.commit()
        conn.close()

    # ──────────────────────────────────────────────────────────
    # 面料 CRUD
    # ──────────────────────────────────────────────────────────

    def fabric_no_exists(self, supplier_id, fabric_no):
        """检查某供应商下是否已存在相同面料编号（忽略大小写与首尾空格）。"""
        if not fabric_no or not str(fabric_no).strip():
            return False
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'SELECT 1 FROM fabrics WHERE supplier_id = ? AND lower(trim(fabric_no)) = lower(trim(?)) LIMIT 1',
            (supplier_id, str(fabric_no).strip())
        )
        row = cursor.fetchone()
        conn.close()
        return row is not None

    def add_fabric(self, supplier_id, name='', fabric_no='', composition='',
                   weight='', width='', size='', image_path=''):
        """供应商上传面料（默认自动通过）。返回新面料 ID。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO fabrics (supplier_id, name, fabric_no, composition, weight, width, size, image_path, is_approved) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)',
            (supplier_id, name, fabric_no, composition, weight, width, size, image_path)
        )
        conn.commit()
        fabric_id = cursor.lastrowid
        conn.close()
        return fabric_id

    def get_approved_fabrics(self):
        """获取所有已审核通过的面料（用户面料库选择用）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT f.*, s.company_name, s.username AS supplier_username, s.contact_info
            FROM fabrics f
            JOIN suppliers s ON f.supplier_id = s.id
            WHERE f.is_approved = 1 AND s.is_approved = 1
            ORDER BY f.created_at DESC
        ''')
        fabrics = cursor.fetchall()
        conn.close()
        return fabrics

    def get_all_fabrics(self):
        """获取所有面料（含待审核），管理员后台用。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT f.*, s.company_name, s.username as supplier_username FROM fabrics f
            JOIN suppliers s ON f.supplier_id = s.id
            ORDER BY f.created_at DESC
        ''')
        fabrics = cursor.fetchall()
        conn.close()
        return fabrics

    def get_supplier_fabrics(self, supplier_id):
        """获取指定供应商上传的所有面料（供应商「我的面料」页用）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'SELECT * FROM fabrics WHERE supplier_id = ? ORDER BY created_at DESC',
            (supplier_id,)
        )
        fabrics = cursor.fetchall()
        conn.close()
        return fabrics

    def approve_fabric(self, fabric_id):
        """审核通过面料（管理员操作）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE fabrics SET is_approved = 1 WHERE id = ?', (fabric_id,))
        conn.commit()
        conn.close()

    # ──────────────────────────────────────────────────────────
    # 交易记录
    # ──────────────────────────────────────────────────────────

    def add_transaction(self, user_id, type, amount, description):
        """记录一笔交易（充值或消费）。返回交易 ID。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO transactions (user_id, type, amount, description) VALUES (?, ?, ?, ?)',
            (user_id, type, amount, description)
        )
        conn.commit()
        transaction_id = cursor.lastrowid
        conn.close()
        return transaction_id

    # ──────────────────────────────────────────────────────────
    # 卡密充值
    # ──────────────────────────────────────────────────────────

    def batch_create_recharge_cards(self, amount, count, prefix='LUMI'):
        """批量创建卡密。返回实际创建数量。"""
        import uuid
        conn = self.get_connection()
        cursor = conn.cursor()
        created = 0
        for _ in range(max(0, int(count))):
            code = f"{prefix}-{str(amount).replace('.', '')}-{uuid.uuid4().hex[:12].upper()}"
            try:
                cursor.execute(
                    'INSERT INTO recharge_cards (card_code, amount, status) VALUES (?, ?, ?)',
                    (code, float(amount), 'unused')
                )
                created += 1
            except sqlite3.IntegrityError:
                continue
        conn.commit()
        conn.close()
        return created

    def get_recharge_cards_by_amount(self, amount):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'SELECT * FROM recharge_cards WHERE amount = ? ORDER BY created_at DESC',
            (float(amount),)
        )
        rows = cursor.fetchall()
        conn.close()
        return rows

    def search_recharge_cards(self, keyword='', amount=None):
        """搜索卡密（可按关键字、面额过滤）。"""
        conn = self.get_connection()
        cursor = conn.cursor()

        kw = (keyword or '').strip()
        params = []
        sql = 'SELECT * FROM recharge_cards WHERE 1=1'
        if amount is not None:
            sql += ' AND amount = ?'
            params.append(float(amount))
        if kw:
            sql += ' AND card_code LIKE ?'
            params.append(f'%{kw}%')
        sql += ' ORDER BY created_at DESC'

        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        conn.close()
        return rows

    def redeem_recharge_card(self, account_id, card_code, account_type='user'):
        """兑换卡密：支持 user/supplier。成功返回 (True, amount, msg)。"""
        raw_code = (card_code or '').strip()
        matched = re.search(r'(LUMI-\d+-[A-Z0-9]{12})', raw_code.upper())
        if matched:
            code = matched.group(1)
        else:
            code = raw_code.split(',')[0].strip().upper() if raw_code else ''
        if not code:
            return False, 0, '卡密无效或不可用'

        acct_type = (account_type or 'user').strip().lower()
        if acct_type not in ('user', 'supplier'):
            return False, 0, '卡密无效或不可用'

        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('BEGIN IMMEDIATE')
            cursor.execute('SELECT id, amount, status FROM recharge_cards WHERE card_code = ?', (code,))
            card = cursor.fetchone()
            if not card:
                conn.rollback()
                conn.close()
                return False, 0, '卡密无效或不可用'

            cursor.execute(
                "UPDATE recharge_cards SET status='used', used_by_user_id=?, used_by_account_type=?, used_by_account_id=?, used_at=CURRENT_TIMESTAMP WHERE id=? AND status='unused'",
                (account_id if acct_type == 'user' else None, acct_type, account_id, card['id'])
            )
            if int(cursor.rowcount or 0) != 1:
                conn.rollback()
                conn.close()
                return False, 0, '卡密无效或不可用'

            amount = float(card['amount'] or 0)
            if acct_type == 'supplier':
                cursor.execute('UPDATE suppliers SET balance = balance + ? WHERE id = ?', (amount, account_id))
                cursor.execute(
                    'INSERT INTO supplier_transactions (supplier_id, type, amount, description) VALUES (?, ?, ?, ?)',
                    (account_id, 'recharge', amount, f'卡密充值：{code}')
                )
            else:
                cursor.execute('UPDATE users SET balance = balance + ? WHERE id = ?', (amount, account_id))
                cursor.execute(
                    'INSERT INTO transactions (user_id, type, amount, description) VALUES (?, ?, ?, ?)',
                    (account_id, 'recharge', amount, f'卡密充值：{code}')
                )

            conn.commit()
            conn.close()
            return True, amount, '充值成功'
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            conn.close()
            return False, 0, '卡密无效或不可用'

    def add_recharge_audit(self, account_type, account_id, card_code, success, reason='', ip='', user_agent=''):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            '''
            INSERT INTO recharge_audits (account_type, account_id, card_code, success, reason, ip, user_agent)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                str(account_type or ''),
                int(account_id or 0),
                str(card_code or ''),
                1 if success else 0,
                str(reason or ''),
                str(ip or ''),
                str(user_agent or ''),
            )
        )
        conn.commit()
        conn.close()

    def count_recent_failed_redeems(self, seconds=300, account_id=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        sql = '''
            SELECT COUNT(1) AS cnt
            FROM recharge_audits
            WHERE success = 0
              AND datetime(created_at) >= datetime('now', ?)
        '''
        params = [f'-{max(1, int(seconds))} seconds']
        if account_id is not None:
            sql += ' AND account_id = ?'
            params.append(int(account_id))
        cursor.execute(sql, tuple(params))
        row = cursor.fetchone()
        conn.close()
        return int((row['cnt'] if row and 'cnt' in row.keys() else 0) or 0)

    def get_user_transactions(self, user_id, limit=50):
        """获取指定用户最近 N 条交易记录。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'SELECT * FROM transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?',
            (user_id, limit)
        )
        transactions = cursor.fetchall()
        conn.close()
        return transactions

    def get_all_transactions(self, limit=None):
        """获取全部交易记录（管理员后台用）。limit=None 表示不限制。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        if limit is None:
            cursor.execute('''
                SELECT t.*, u.username FROM transactions t
                JOIN users u ON t.user_id = u.id
                ORDER BY t.created_at DESC
            ''')
        else:
            cursor.execute('''
                SELECT t.*, u.username FROM transactions t
                JOIN users u ON t.user_id = u.id
                ORDER BY t.created_at DESC LIMIT ?
            ''', (limit,))
        transactions = cursor.fetchall()
        conn.close()
        return transactions

    def add_supplier_transaction(self, supplier_id, type, amount, description):
        """记录供应商交易流水。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO supplier_transactions (supplier_id, type, amount, description) VALUES (?, ?, ?, ?)',
            (supplier_id, type, amount, description)
        )
        conn.commit()
        tx_id = cursor.lastrowid
        conn.close()
        return tx_id

    def get_supplier_transactions(self, supplier_id, limit=50):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'SELECT * FROM supplier_transactions WHERE supplier_id = ? ORDER BY created_at DESC LIMIT ?',
            (supplier_id, int(limit or 50))
        )
        rows = cursor.fetchall()
        conn.close()
        return rows

    # ──────────────────────────────────────────────────────────
    # AI 生成记录
    # ──────────────────────────────────────────────────────────

    def add_generation(self, user_id, function_type, prompt, image_paths, cost):
        """记录一次 AI 生成操作。返回记录 ID。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO generations (user_id, function_type, prompt, image_paths, cost) VALUES (?, ?, ?, ?, ?)',
            (user_id, function_type, prompt, image_paths, cost)
        )
        conn.commit()
        generation_id = cursor.lastrowid
        conn.close()
        return generation_id

    def get_user_generations(self, user_id, limit=50):
        """获取指定用户最近 N 条生成记录。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'SELECT * FROM generations WHERE user_id = ? ORDER BY created_at DESC LIMIT ?',
            (user_id, limit)
        )
        generations = cursor.fetchall()
        conn.close()
        return generations

    def get_user_generation_history(self, user_id, limit=50):
        """get_user_generations 的别名，兼容旧调用。"""
        return self.get_user_generations(user_id, limit)

    # ──────────────────────────────────────────────────────────
    # 系统配置
    # ──────────────────────────────────────────────────────────

    def get_setting(self, key, default=None):
        """读取系统配置值，键不存在时返回 default。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT value FROM settings WHERE key = ?', (key,))
        result = cursor.fetchone()
        conn.close()
        return result['value'] if result else default

    def set_setting(self, key, value):
        """写入或更新系统配置（INSERT OR REPLACE）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('REPLACE INTO settings (key, value) VALUES (?, ?)', (key, str(value)))
        conn.commit()
        conn.close()

    def add_generation_feedback(self, user_id, function_type, strategy_version='v1', input_json='', output_paths='',
                                physics_score=None, structure_score=None, style_score=None,
                                regenerated=0, downloaded=0, favorited=0):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            '''
            INSERT INTO generation_feedback (
                user_id, function_type, strategy_version, input_json, output_paths,
                physics_score, structure_score, style_score,
                regenerated, downloaded, favorited
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                user_id, function_type, strategy_version, input_json, output_paths,
                physics_score, structure_score, style_score,
                int(bool(regenerated)), int(bool(downloaded)), int(bool(favorited))
            )
        )
        conn.commit()
        rid = cursor.lastrowid
        conn.close()
        return rid

    def get_generation_feedback(self, function_type=None, strategy_version=None, limit=200):
        conn = self.get_connection()
        cursor = conn.cursor()
        sql = 'SELECT * FROM generation_feedback WHERE 1=1'
        params = []
        if function_type:
            sql += ' AND function_type = ?'
            params.append(function_type)
        if strategy_version:
            sql += ' AND strategy_version = ?'
            params.append(strategy_version)
        sql += ' ORDER BY created_at DESC LIMIT ?'
        params.append(max(1, int(limit or 200)))
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        conn.close()
        return rows

    def add_login_audit(self, username, account_type, account_id, success, event_type='login', reason='', ip='', user_agent=''):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            '''
            INSERT INTO login_audits (username, account_type, account_id, success, event_type, reason, ip, user_agent)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                str(username or ''),
                str(account_type or ''),
                int(account_id or 0),
                1 if success else 0,
                str(event_type or 'login'),
                str(reason or ''),
                str(ip or ''),
                str(user_agent or ''),
            )
        )
        conn.commit()
        conn.close()

    def count_recent_failed_logins(self, seconds=300):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            '''
            SELECT COUNT(1) AS cnt
            FROM login_audits
            WHERE success = 0
              AND datetime(created_at) >= datetime('now', ?)
            ''',
            (f'-{max(1, int(seconds))} seconds',)
        )
        row = cursor.fetchone()
        conn.close()
        return int((row['cnt'] if row and 'cnt' in row.keys() else 0) or 0)

    def get_security_overview(self, minutes=60):
        conn = self.get_connection()
        cursor = conn.cursor()
        window = f'-{max(1, int(minutes))} minutes'
        cursor.execute("SELECT COUNT(1) AS c FROM login_audits WHERE datetime(created_at) >= datetime('now', ?)", (window,))
        login_total = int((cursor.fetchone()['c']) or 0)
        cursor.execute("SELECT COUNT(1) AS c FROM login_audits WHERE success=0 AND datetime(created_at) >= datetime('now', ?)", (window,))
        login_failed = int((cursor.fetchone()['c']) or 0)
        cursor.execute("SELECT COUNT(1) AS c FROM recharge_audits WHERE datetime(created_at) >= datetime('now', ?)", (window,))
        redeem_total = int((cursor.fetchone()['c']) or 0)
        cursor.execute("SELECT COUNT(1) AS c FROM recharge_audits WHERE success=0 AND datetime(created_at) >= datetime('now', ?)", (window,))
        redeem_failed = int((cursor.fetchone()['c']) or 0)
        conn.close()
        return {
            'minutes': int(minutes),
            'login_total': login_total,
            'login_failed': login_failed,
            'redeem_total': redeem_total,
            'redeem_failed': redeem_failed,
        }

    def get_top_attack_ips(self, minutes=60, limit=10):
        conn = self.get_connection()
        cursor = conn.cursor()
        window = f'-{max(1, int(minutes))} minutes'
        cursor.execute(
            '''
            SELECT ip, COUNT(1) AS cnt
            FROM (
                SELECT ip, created_at, success FROM login_audits
                UNION ALL
                SELECT ip, created_at, success FROM recharge_audits
            ) t
            WHERE (ip IS NOT NULL AND ip != '')
              AND success = 0
              AND datetime(created_at) >= datetime('now', ?)
            GROUP BY ip
            ORDER BY cnt DESC
            LIMIT ?
            ''',
            (window, max(1, int(limit or 10)))
        )
        rows = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return rows

    def get_recent_security_events(self, minutes=60, limit=100):
        conn = self.get_connection()
        cursor = conn.cursor()
        window = f'-{max(1, int(minutes))} minutes'
        cursor.execute(
            '''
            SELECT 'login' AS source, username AS principal, event_type, success, reason, ip, user_agent, created_at
            FROM login_audits
            WHERE datetime(created_at) >= datetime('now', ?)
            UNION ALL
            SELECT 'redeem' AS source, (account_type || ':' || account_id) AS principal, 'redeem' AS event_type, success, reason, ip, user_agent, created_at
            FROM recharge_audits
            WHERE datetime(created_at) >= datetime('now', ?)
            ORDER BY created_at DESC
            LIMIT ?
            ''',
            (window, window, max(1, int(limit or 100)))
        )
        rows = [dict(r) for r in cursor.fetchall()]
        conn.close()
        return rows

    # ──────────────────────────────────────────────────────────
    # 生产图库
    # ──────────────────────────────────────────────────────────

    def generate_item_no(self, user_id):
        """
        生成全局唯一货号（6位补零数字，如 000001）。
        利用 sqlite_sequence 的自增序列确保全局唯一且严格递增。
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT seq FROM sqlite_sequence WHERE name='production_library'")
        row = cursor.fetchone()
        next_id = (row[0] + 1) if row else 1
        conn.close()
        return f"{next_id:06d}"  # 补零到6位，如 000001

    def add_to_production_library(self, user_id, image_path, factory='',
                                   supplier_name='', fabric_no='', color_no='', notes=''):
        """
        将生成图片加入生产图库，自动生成唯一货号。
        :return: (row_id, item_no) 元组
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        item_no = self.generate_item_no(user_id)
        cursor.execute(
            'INSERT INTO production_library (user_id, image_path, item_no, factory, supplier_name, fabric_no, color_no, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (user_id, image_path, item_no, factory, supplier_name, fabric_no, color_no, notes)
        )
        conn.commit()
        row_id = cursor.lastrowid
        conn.close()
        return row_id, item_no

    def get_production_library(self, user_id):
        """获取指定用户的生产图库列表，按创建时间倒序。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'SELECT * FROM production_library WHERE user_id=? ORDER BY created_at DESC',
            (user_id,)
        )
        items = cursor.fetchall()
        conn.close()
        return items

    def get_production_item(self, item_id):
        """按 ID 查询单条生产图库记录。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM production_library WHERE id=?', (item_id,))
        item = cursor.fetchone()
        conn.close()
        return item

    def update_production_item(self, item_id, item_no, factory, supplier_name,
                                fabric_no, color_no, notes):
        """
        更新生产图库条目。货号可手动修改，但不能与其他条目重复。
        :raises ValueError: 货号冲突时抛出
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        # 检查货号唯一性（排除本条记录自身）
        cursor.execute(
            'SELECT id FROM production_library WHERE item_no=? AND id!=?',
            (item_no, item_id)
        )
        if cursor.fetchone():
            conn.close()
            raise ValueError(f'货号 {item_no} 已被使用，请换一个')
        cursor.execute(
            'UPDATE production_library SET item_no=?, factory=?, supplier_name=?, fabric_no=?, color_no=?, notes=? WHERE id=?',
            (item_no, factory, supplier_name, fabric_no, color_no, notes, item_id)
        )
        conn.commit()
        conn.close()

    def delete_production_item(self, item_id):
        """从生产图库删除指定条目。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM production_library WHERE id=?', (item_id,))
        conn.commit()
        conn.close()

    # ── 图案库 CRUD ─────────────────────────────────────────────

    def add_to_pattern_library(self, user_id, image_path, name='', style='', notes=''):
        """将提取图案加入图案库，自动生成图案编号（PA-YYYYMMDD-XXXX）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        today = datetime.now().strftime('%Y%m%d')
        cursor.execute("SELECT seq FROM sqlite_sequence WHERE name='pattern_library'")
        row = cursor.fetchone()
        seq = (row['seq'] + 1) if row else 1
        pattern_no = f'PA-{today}-{seq:04d}'
        cursor.execute(
            'INSERT INTO pattern_library (user_id, image_path, pattern_no, name, style, notes) VALUES (?, ?, ?, ?, ?, ?)',
            (user_id, image_path, pattern_no, name, style, notes)
        )
        item_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return item_id, pattern_no

    def get_pattern_library(self, user_id):
        """获取指定用户的所有图案库条目，按创建时间倒序。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'SELECT * FROM pattern_library WHERE user_id=? ORDER BY created_at DESC',
            (user_id,)
        )
        rows = cursor.fetchall()
        conn.close()
        return rows

    def update_pattern_item(self, item_id, pattern_no, name='', style='', notes=''):
        """更新图案库条目信息。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'UPDATE pattern_library SET pattern_no=?, name=?, style=?, notes=? WHERE id=?',
            (pattern_no, name, style, notes, item_id)
        )
        conn.commit()
        conn.close()

    def delete_pattern_item(self, item_id):
        """从图案库删除指定条目。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM pattern_library WHERE id=?', (item_id,))
        conn.commit()
        conn.close()

    # ── 线稿库 CRUD ─────────────────────────────────────────────

    def add_to_lineart_library(self, user_id, image_path, source_image_path='', notes=''):
        """将线稿加入线稿库，自动生成编号（LA-YYYYMMDD-XXXX）。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        today = datetime.now().strftime('%Y%m%d')
        cursor.execute("SELECT seq FROM sqlite_sequence WHERE name='lineart_library'")
        row = cursor.fetchone()
        seq = (row['seq'] + 1) if row else 1
        lineart_no = f'LA-{today}-{seq:04d}'
        cursor.execute(
            'INSERT INTO lineart_library (user_id, source_image_path, image_path, lineart_no, notes) VALUES (?, ?, ?, ?, ?)',
            (user_id, source_image_path, image_path, lineart_no, notes)
        )
        item_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return item_id, lineart_no

    def get_lineart_library(self, user_id):
        """获取指定用户线稿库，按创建时间倒序。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            'SELECT * FROM lineart_library WHERE user_id=? ORDER BY created_at DESC',
            (user_id,)
        )
        rows = cursor.fetchall()
        conn.close()
        return rows

    def delete_lineart_item(self, item_id):
        """从线稿库删除指定条目。"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM lineart_library WHERE id=?', (item_id,))
        conn.commit()
        conn.close()

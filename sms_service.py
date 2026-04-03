# ============================================================
# sms_service.py — 短信验证码服务
# 使用 push.spug.cc 发送短信验证码。
# 验证码存储在内存字典中，有效期 5 分钟（300 秒）。
# 提供两种模式：
#   - 真实发送：send_verification_code()，调用 push.spug.cc API
#   - 测试模式：send_test_code()，固定返回 123456，不发真实短信
# 模块底部创建全局单例 sms_service，供各窗口直接导入使用。
# ============================================================

import random
import requests
import time
from datetime import datetime, timedelta


class SMSService:
    """
    短信验证码服务类。
    - 生成随机 6 位数字验证码
    - 调用 push.spug.cc API 发送短信
    - 在内存中存储验证码及过期时间
    - 提供验证接口（自动检查过期）
    """

    def __init__(self, template_id, api_key=None):
        """
        :param template_id: push.spug.cc 短信模板 ID
        :param api_key: 预留字段，当前 API 不需要
        """
        self.template_id = template_id
        self.api_key = api_key
        self.base_url = f"https://push.spug.cc/send/{template_id}"
        # 验证码存储字典：{手机号: {'code': '123456', 'created_at': ..., 'expires_at': ...}}
        self.verification_codes = {}
        self.code_expire_seconds = 300  # 验证码有效期 5 分钟

    def generate_code(self, length=6):
        """生成指定长度的随机数字验证码。"""
        return ''.join(random.choices('0123456789', k=length))

    def store_code(self, phone, code):
        """
        将验证码存入内存，同时记录创建时间和过期时间。
        同一手机号重复发送时会覆盖旧验证码。
        """
        self.verification_codes[phone] = {
            'code': code,
            'created_at': datetime.now(),
            'expires_at': datetime.now() + timedelta(seconds=self.code_expire_seconds)
        }

    def verify_code(self, phone, code):
        """
        验证用户输入的验证码是否正确且未过期。
        :param phone: 手机号
        :param code: 用户输入的验证码字符串
        :return: True=验证通过，False=验证失败或已过期
        """
        if phone not in self.verification_codes:
            return False  # 该手机号未发送过验证码

        code_data = self.verification_codes[phone]

        if datetime.now() > code_data['expires_at']:
            return False  # 验证码已过期

        if code_data['code'] == code:
            return True  # 验证通过

        return False  # 验证码错误

    def send_verification_code(self, phone, app_name="兔线"):
        """
        发送真实短信验证码（调用 push.spug.cc GET 接口）。
        成功时将验证码存入内存并返回 (True, code)。
        失败时返回 (False, 错误描述)。
        """
        code = self.generate_code(6)

        try:
            # 构造请求 URL：name=应用名，code=验证码，targets=目标手机号
            test_url = (
                f"https://push.spug.cc/send/v3aDVjBz1VjJeX9M"
                f"?name=%E5%85%94%E7%BA%BF&code={code}&targets={phone}"
            )

            headers = {
                'User-Agent': (
                    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                    'AppleWebKit/537.36 (KHTML, like Gecko) '
                    'Chrome/120.0.0.0 Safari/537.36'
                )
            }

            response = requests.get(test_url, headers=headers, timeout=10)

            if response.status_code == 200:
                self.store_code(phone, code)  # 发送成功后才存储
                return True, code
            else:
                return False, f'HTTP错误: {response.status_code}'

        except Exception as e:
            return False, str(e)

    def send_test_code(self, phone, app_name="兔线"):
        """
        测试模式：不发真实短信，固定使用验证码 123456。
        开发调试时使用，避免消耗短信配额。
        """
        code = "123456"
        self.store_code(phone, code)
        return True, code


# ── 全局单例 ──────────────────────────────────────────────────
# 各窗口通过 `from sms_service import sms_service` 直接使用。
# template_id 在 LoginWindow.init_sms_service() 中设置。
sms_service = SMSService("")

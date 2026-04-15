import os
import uuid
import requests


class APIClient:
    def __init__(self, base_url=None):
        self.base_url = (base_url or os.getenv('LUMI_API_BASE_URL') or 'https://luminous-ai.cn/api').rstrip('/')
        self.token = None
        self.last_status_code = 200

    def set_token(self, token):
        self.token = token

    def _headers(self):
        h = {'Content-Type': 'application/json'}
        if self.token:
            h['Authorization'] = f'Bearer {self.token}'
        return h

    def login_password(self, username, password):
        r = requests.post(
            f'{self.base_url}/auth/login/password',
            json={'username': username, 'password': password},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '登录失败')
            except Exception:
                return False, '登录失败'

        payload = r.json()
        data = payload.get('data') if isinstance(payload, dict) else None

        merged_payload = payload if isinstance(payload, dict) else {}
        # 仅当 data 本身就是“业务层包”（含 type/token/access_token/user）时才上浮。
        # 注意：用户资料里也可能有 is_admin 字段，不能据此判断，否则会丢失顶层 token。
        if isinstance(data, dict) and any(k in data for k in ('type', 'token', 'access_token', 'user')):
            merged_payload = data

        token = None
        if isinstance(merged_payload, dict):
            token = merged_payload.get('token') or merged_payload.get('access_token')
        if not token and isinstance(data, dict):
            token = data.get('token') or data.get('access_token')
        if token:
            self.set_token(token)

        # 统一成桌面端需要的结构：{'type','data','is_admin',...}
        account_type = merged_payload.get('type') if isinstance(merged_payload, dict) else None
        user_obj = None
        if isinstance(merged_payload, dict):
            user_obj = merged_payload.get('user') or merged_payload.get('profile')

        norm_data = None
        if isinstance(merged_payload, dict):
            norm_data = merged_payload.get('data')
        if not isinstance(norm_data, dict):
            norm_data = user_obj if isinstance(user_obj, dict) else {}

        is_admin = False
        if isinstance(merged_payload, dict):
            is_admin = bool(merged_payload.get('is_admin', False))
        if isinstance(norm_data, dict):
            is_admin = bool(is_admin or norm_data.get('is_admin', False))

        # 若服务端未返回 type，做保守推断（默认 user）
        if not account_type:
            if is_admin:
                account_type = 'user'
            elif isinstance(norm_data, dict) and norm_data.get('company_name'):
                account_type = 'supplier'
            else:
                account_type = 'user'

        if account_type == 'admin':
            account_type = 'user'
            is_admin = True

        normalized = {
            'type': account_type,
            'data': norm_data,
            'is_admin': is_admin,
        }
        if token:
            normalized['token'] = token

        return True, normalized

    def redeem_card(self, card_code):
        r = requests.post(
            f'{self.base_url}/recharge/redeem',
            json={'card_code': card_code},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '充值失败')
            except Exception:
                return False, '充值失败'
        return True, r.json()

    def get_me(self):
        r = requests.get(
            f'{self.base_url}/auth/me',
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code == 401:
            self.token = None
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取用户信息失败')
            except Exception:
                return False, '获取用户信息失败'
        return True, r.json()

    def get_my_transactions(self, limit=50):
        r = requests.get(
            f'{self.base_url}/transactions/my',
            params={'limit': int(limit)},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取交易记录失败')
            except Exception:
                return False, '获取交易记录失败'
        return True, r.json()

    def billing_precharge(self, scene, amount):
        request_id = str(uuid.uuid4())
        r = requests.post(
            f'{self.base_url}/billing/precharge',
            json={'scene': scene, 'amount': float(amount), 'request_id': request_id},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '预扣费失败')
            except Exception:
                return False, '预扣费失败'
        return True, r.json()

    def billing_finalize(self, billing_id, success=True, reason=''):
        r = requests.post(
            f'{self.base_url}/billing/finalize',
            json={'billing_id': int(billing_id), 'success': bool(success), 'reason': reason},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '结算失败')
            except Exception:
                return False, '结算失败'
        return True, r.json()

    def admin_get_users(self):
        r = requests.get(
            f'{self.base_url}/admin/users',
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取用户列表失败')
            except Exception:
                return False, '获取用户列表失败'
        return True, r.json()

    def admin_topup_user(self, user_id, amount, description='管理员手动充值'):
        r = requests.post(
            f'{self.base_url}/admin/users/{int(user_id)}/topup',
            json={'amount': float(amount), 'description': str(description or '管理员手动充值')},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '用户充值失败')
            except Exception:
                return False, '用户充值失败'
        return True, r.json()

    def admin_toggle_user_active(self, user_id):
        r = requests.post(
            f'{self.base_url}/admin/users/{int(user_id)}/toggle-active',
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '切换用户状态失败')
            except Exception:
                return False, '切换用户状态失败'
        return True, r.json()

    def admin_get_transactions(self, limit=None):
        params = {}
        if limit is not None:
            params['limit'] = int(limit)
        r = requests.get(
            f'{self.base_url}/admin/transactions',
            params=params,
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取交易记录失败')
            except Exception:
                return False, '获取交易记录失败'
        return True, r.json()

    def admin_get_cards(self, amount=None, keyword=''):
        params = {}
        if amount is not None:
            params['amount'] = float(amount)
        if keyword:
            params['keyword'] = str(keyword)
        r = requests.get(
            f'{self.base_url}/admin/cards',
            params=params,
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取卡密列表失败')
            except Exception:
                return False, '获取卡密列表失败'
        return True, r.json()

    def admin_generate_cards(self, amount, count):
        r = requests.post(
            f'{self.base_url}/admin/cards/generate',
            json={'amount': float(amount), 'count': int(count)},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '生成卡密失败')
            except Exception:
                return False, '生成卡密失败'
        return True, r.json()

    def admin_get_settings(self):
        r = requests.get(
            f'{self.base_url}/admin/settings',
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取系统配置失败')
            except Exception:
                return False, '获取系统配置失败'
        return True, r.json()

    def admin_set_setting(self, key, value):
        r = requests.post(
            f'{self.base_url}/admin/settings',
            json={'key': str(key), 'value': str(value)},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '保存系统配置失败')
            except Exception:
                return False, '保存系统配置失败'
        return True, r.json()

    def admin_security_overview(self, minutes=60):
        r = requests.get(
            f'{self.base_url}/admin/security/overview',
            params={'minutes': int(minutes)},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取安全概览失败')
            except Exception:
                return False, '获取安全概览失败'
        return True, r.json()

    def admin_security_top_ips(self, minutes=60, limit=10):
        r = requests.get(
            f'{self.base_url}/admin/security/top-ips',
            params={'minutes': int(minutes), 'limit': int(limit)},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取安全IP失败')
            except Exception:
                return False, '获取安全IP失败'
        return True, r.json()

    def admin_security_events(self, minutes=60, limit=100):
        r = requests.get(
            f'{self.base_url}/admin/security/events',
            params={'minutes': int(minutes), 'limit': int(limit)},
            headers=self._headers(),
            timeout=12
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取安全事件失败')
            except Exception:
                return False, '获取安全事件失败'
        return True, r.json()

    def register(self, role, username, phone, email, password):
        r = requests.post(
            f'{self.base_url}/auth/register',
            json={
                'role': str(role or ''),
                'username': str(username or ''),
                'phone': str(phone or ''),
                'email': str(email or ''),
                'password': str(password or ''),
            },
            headers=self._headers(),
            timeout=12,
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '注册失败')
            except Exception:
                return False, '注册失败'
        return True, r.json()

    def reset_password(self, role, phone, new_password):
        r = requests.post(
            f'{self.base_url}/auth/password/reset',
            json={
                'role': str(role or ''),
                'phone': str(phone or ''),
                'new_password': str(new_password or ''),
            },
            headers=self._headers(),
            timeout=12,
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '密码重置失败')
            except Exception:
                return False, '密码重置失败'
        return True, r.json()

    def supplier_get_my_fabrics(self):
        r = requests.get(
            f'{self.base_url}/supplier/fabrics/my',
            headers=self._headers(),
            timeout=12,
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取面料列表失败')
            except Exception:
                return False, '获取面料列表失败'
        return True, r.json()

    def supplier_add_fabric(self, name, fabric_no, image_path, composition='', weight='', width='', size=''):
        r = requests.post(
            f'{self.base_url}/supplier/fabrics',
            json={
                'name': str(name or ''),
                'fabric_no': str(fabric_no or ''),
                'image_path': str(image_path or ''),
                'composition': str(composition or ''),
                'weight': str(weight or ''),
                'width': str(width or ''),
                'size': str(size or ''),
            },
            headers=self._headers(),
            timeout=12,
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '上传面料失败')
            except Exception:
                return False, '上传面料失败'
        return True, r.json()

    def update_user_profile(self, company_name='', position='', contact_info=''):
        r = requests.post(
            f'{self.base_url}/auth/profile/user',
            json={
                'company_name': str(company_name or ''),
                'position': str(position or ''),
                'contact_info': str(contact_info or ''),
            },
            headers=self._headers(),
            timeout=12,
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '保存资料失败')
            except Exception:
                return False, '保存资料失败'
        return True, r.json()

    def update_supplier_profile(self, company_name='', contact_info='', qualification=''):
        r = requests.post(
            f'{self.base_url}/auth/profile/supplier',
            json={
                'company_name': str(company_name or ''),
                'contact_info': str(contact_info or ''),
                'qualification': str(qualification or ''),
            },
            headers=self._headers(),
            timeout=12,
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '保存资料失败')
            except Exception:
                return False, '保存资料失败'
        return True, r.json()

    def change_password(self, old_password, new_password):
        r = requests.post(
            f'{self.base_url}/auth/password/change',
            json={
                'old_password': str(old_password or ''),
                'new_password': str(new_password or ''),
            },
            headers=self._headers(),
            timeout=12,
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '密码修改失败')
            except Exception:
                return False, '密码修改失败'
        return True, r.json()

    def auth_get_setting(self, key):
        r = requests.get(
            f'{self.base_url}/auth/settings/{key}',
            headers=self._headers(),
            timeout=12,
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '获取配置失败')
            except Exception:
                return False, '获取配置失败'
        return True, r.json()

    def auth_set_setting(self, key, value):
        r = requests.post(
            f'{self.base_url}/auth/settings',
            json={'key': str(key or ''), 'value': str(value if value is not None else '')},
            headers=self._headers(),
            timeout=12,
        )
        self.last_status_code = int(r.status_code)
        if r.status_code >= 400:
            try:
                return False, r.json().get('detail', '保存配置失败')
            except Exception:
                return False, '保存配置失败'
        return True, r.json()

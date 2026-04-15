from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import secrets
import os
import jwt

from fastapi import FastAPI, HTTPException, Depends, Header, Request
from pydantic import BaseModel

from database import Database

app = FastAPI(title='Lumi API', version='1.0.1')
db = Database()
IDEMPOTENT_PRECHARGE: Dict[str, Dict[str, Any]] = {}

TOKEN_TTL_HOURS = 24
JWT_SECRET = os.getenv('LUMI_JWT_SECRET', 'change-me-in-production')
JWT_ALGO = 'HS256'

# 登录安全：内存限流（生产建议 Redis）
LOGIN_RATE_BY_IP: Dict[str, Dict[str, Any]] = {}
LOGIN_RATE_BY_USER: Dict[str, Dict[str, Any]] = {}
LOGIN_WINDOW_SECONDS = 60
LOGIN_IP_MAX_ATTEMPTS = 12
LOGIN_USER_WINDOW_SECONDS = 300
LOGIN_USER_MAX_ATTEMPTS = 10

REDEEM_RATE_BY_IP: Dict[str, Dict[str, Any]] = {}
REDEEM_RATE_BY_ACCOUNT: Dict[str, Dict[str, Any]] = {}
REDEEM_WINDOW_SECONDS = 60
REDEEM_IP_MAX_ATTEMPTS = 10
REDEEM_ACCOUNT_MAX_ATTEMPTS = 6


class LoginPasswordRequest(BaseModel):
    username: str
    password: str


class RedeemCardRequest(BaseModel):
    card_code: str


class GenerateCardsRequest(BaseModel):
    amount: float
    count: int


class BillingPrechargeRequest(BaseModel):
    scene: str
    amount: float
    request_id: str = ''


class BillingFinalizeRequest(BaseModel):
    billing_id: int
    success: bool = True
    reason: str = ''


class AdminUserTopupRequest(BaseModel):
    amount: float
    description: str = '管理员手动充值'


class AdminSettingUpsertRequest(BaseModel):
    key: str
    value: str


class RegisterRequest(BaseModel):
    role: str
    username: str
    phone: str
    email: str
    password: str


class ResetPasswordRequest(BaseModel):
    role: str
    phone: str
    new_password: str


class SupplierFabricCreateRequest(BaseModel):
    name: str = ''
    fabric_no: str
    image_path: str
    composition: str = ''
    weight: str = ''
    width: str = ''
    size: str = ''


class UserProfileUpdateRequest(BaseModel):
    company_name: str = ''
    position: str = ''
    contact_info: str = ''


class SupplierProfileUpdateRequest(BaseModel):
    company_name: str = ''
    contact_info: str = ''
    qualification: str = ''


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class AuthSettingUpsertRequest(BaseModel):
    key: str
    value: str


def _issue_token(account_type: str, account_id: int, username: str, is_admin: bool = False):
    now = datetime.utcnow()
    payload = {
        'account_type': account_type,
        'account_id': int(account_id or 0),
        'username': str(username or ''),
        'is_admin': bool(is_admin),
        'iat': int(now.timestamp()),
        'exp': int((now + timedelta(hours=TOKEN_TTL_HOURS)).timestamp()),
        'jti': secrets.token_urlsafe(12),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


def _client_ip(request: Request) -> str:
    xff = request.headers.get('x-forwarded-for', '')
    if xff:
        return xff.split(',')[0].strip()
    return (request.client.host if request.client else 'unknown') or 'unknown'


def _check_login_rate_limit(ip: str, username: str):
    now = datetime.utcnow()

    ip_key = str(ip or 'unknown')
    ip_state = LOGIN_RATE_BY_IP.get(ip_key)
    if not ip_state or now > ip_state['reset_at']:
        ip_state = {'count': 0, 'reset_at': now + timedelta(seconds=LOGIN_WINDOW_SECONDS)}
    ip_state['count'] += 1
    LOGIN_RATE_BY_IP[ip_key] = ip_state
    if ip_state['count'] > LOGIN_IP_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail='请求过于频繁，请稍后再试')

    user_key = str((username or '').lower())
    user_state = LOGIN_RATE_BY_USER.get(user_key)
    if not user_state or now > user_state['reset_at']:
        user_state = {'count': 0, 'reset_at': now + timedelta(seconds=LOGIN_USER_WINDOW_SECONDS)}
    user_state['count'] += 1
    LOGIN_RATE_BY_USER[user_key] = user_state
    if user_state['count'] > LOGIN_USER_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail='该账号尝试次数过多，请稍后再试')


def _mark_login_success(ip: str, username: str):
    LOGIN_RATE_BY_IP.pop(str(ip or 'unknown'), None)
    LOGIN_RATE_BY_USER.pop(str((username or '').lower()), None)


def get_current_session(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(status_code=401, detail='未登录')
    token = authorization.replace('Bearer ', '').strip()
    if not token:
        raise HTTPException(status_code=401, detail='未登录')
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail='登录已过期')
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail='登录已失效')

    return {
        'account_type': str(payload.get('account_type') or ''),
        'account_id': int(payload.get('account_id') or 0),
        'username': str(payload.get('username') or ''),
        'is_admin': bool(payload.get('is_admin') or False),
    }


@app.get('/health')
def health():
    return {'ok': True}


@app.post('/auth/login/password')
def login_password(req: LoginPasswordRequest, request: Request):
    username = (req.username or '').strip()
    password = (req.password or '').strip()
    ip = _client_ip(request)
    user_agent = (request.headers.get('user-agent') or '').strip()

    if not username or not password:
        db.add_login_audit(username, '', 0, False, event_type='invalid_input', reason='用户名或密码不能为空', ip=ip, user_agent=user_agent)
        raise HTTPException(status_code=400, detail='用户名或密码不能为空')

    try:
        _check_login_rate_limit(ip, username)
    except HTTPException:
        db.add_login_audit(username, '', 0, False, event_type='rate_limited', reason='登录限流触发', ip=ip, user_agent=user_agent)
        recent_failed = db.count_recent_failed_logins(300)
        if recent_failed >= 30:
            print(f"[SECURITY_ALERT] 登录失败激增：最近5分钟失败 {recent_failed} 次，IP={ip}, username={username}")
        raise

    # admin
    if username == 'admin' and password == 'admin123':
        _mark_login_success(ip, username)
        db.add_login_audit(username, 'admin', 0, True, event_type='login_success', reason='admin login', ip=ip, user_agent=user_agent)
        token = _issue_token('admin', 0, 'admin', True)
        return {'token': token, 'type': 'admin', 'data': {'username': 'admin'}, 'is_admin': True}

    user = db.get_user_by_username(username)
    if not user and username.isdigit():
        user = db.get_user_by_phone(username)

    if user:
        if db.is_user_locked(user):
            db.add_login_audit(username, 'user', int(user['id']), False, event_type='locked', reason='账号临时锁定', ip=ip, user_agent=user_agent)
            raise HTTPException(status_code=429, detail='账号已临时锁定，请稍后再试')
        if not db.verify_password(password, user['password_hash']):
            db.register_user_login_failure(int(user['id']))
            db.add_login_audit(username, 'user', int(user['id']), False, event_type='password_error', reason='密码错误', ip=ip, user_agent=user_agent)
            raise HTTPException(status_code=400, detail='密码错误')
        if not user['is_active']:
            raise HTTPException(status_code=403, detail='账号已禁用')
        if not str(user['password_hash'] or '').startswith('$2'):
            db.update_user_password(int(user['id']), password)
        db.reset_user_login_failure(int(user['id']))
        _mark_login_success(ip, username)
        db.add_login_audit(username, 'user', int(user['id']), True, event_type='login_success', reason='密码登录成功', ip=ip, user_agent=user_agent)
        is_admin = bool(user['is_admin']) if 'is_admin' in user.keys() else False
        token = _issue_token('user', int(user['id']), str(user['username'] or ''), is_admin=is_admin)
        fresh_user = db.get_user_by_id(int(user['id']))
        return {'token': token, 'type': 'user', 'data': dict(fresh_user or user), 'is_admin': is_admin}

    supplier = db.get_supplier_by_username(username)
    if not supplier and username.isdigit():
        supplier = db.get_supplier_by_phone(username)

    if supplier:
        if db.is_supplier_locked(supplier):
            db.add_login_audit(username, 'supplier', int(supplier['id']), False, event_type='locked', reason='账号临时锁定', ip=ip, user_agent=user_agent)
            raise HTTPException(status_code=429, detail='账号已临时锁定，请稍后再试')
        if not db.verify_password(password, supplier['password_hash']):
            db.register_supplier_login_failure(int(supplier['id']))
            db.add_login_audit(username, 'supplier', int(supplier['id']), False, event_type='password_error', reason='密码错误', ip=ip, user_agent=user_agent)
            raise HTTPException(status_code=400, detail='密码错误')
        if not supplier['is_approved']:
            raise HTTPException(status_code=403, detail='账号审核中')
        if not str(supplier['password_hash'] or '').startswith('$2'):
            db.update_supplier_password(int(supplier['id']), password)
        db.reset_supplier_login_failure(int(supplier['id']))
        _mark_login_success(ip, username)
        db.add_login_audit(username, 'supplier', int(supplier['id']), True, event_type='login_success', reason='密码登录成功', ip=ip, user_agent=user_agent)
        token = _issue_token('supplier', int(supplier['id']), str(supplier['username'] or ''))
        fresh_supplier = db.get_supplier_by_id(int(supplier['id']))
        return {'token': token, 'type': 'supplier', 'data': dict(fresh_supplier or supplier), 'is_admin': False}

    db.add_login_audit(username, '', 0, False, event_type='not_found', reason='用户不存在', ip=ip, user_agent=user_agent)
    recent_failed = db.count_recent_failed_logins(300)
    if recent_failed >= 30:
        print(f"[SECURITY_ALERT] 登录失败激增：最近5分钟失败 {recent_failed} 次，IP={ip}, username={username}")
    raise HTTPException(status_code=404, detail='用户不存在')


@app.get('/auth/me')
def me(sess=Depends(get_current_session)):
    if sess['account_type'] == 'user':
        row = db.get_user_by_id(sess['account_id'])
        if not row:
            raise HTTPException(status_code=404, detail='用户不存在')
        return {'type': 'user', 'data': dict(row)}
    if sess['account_type'] == 'supplier':
        row = db.get_supplier_by_id(sess['account_id'])
        if not row:
            raise HTTPException(status_code=404, detail='供应商不存在')
        return {'type': 'supplier', 'data': dict(row)}
    return {'type': 'admin', 'data': {'username': 'admin'}}


@app.post('/auth/register')
def auth_register(req: RegisterRequest):
    role = (req.role or '').strip()
    username = (req.username or '').strip()
    phone = (req.phone or '').strip()
    email = (req.email or '').strip()
    password = (req.password or '').strip()

    if role not in ('服装设计师', '面料供应商'):
        raise HTTPException(status_code=400, detail='无效的账号类型')
    if not username or not phone or not email or not password:
        raise HTTPException(status_code=400, detail='请完整填写注册信息')

    if role == '服装设计师':
        if db.get_user_by_username(username):
            raise HTTPException(status_code=400, detail='用户名已存在')
        if db.get_user_by_phone(phone):
            raise HTTPException(status_code=400, detail='手机号已被注册')
        user_id = db.create_user_with_phone(username, email, phone, password)
        if not user_id:
            raise HTTPException(status_code=400, detail='注册失败，请检查信息是否重复')
        return {'ok': True, 'message': '注册成功，请登录'}

    if db.get_supplier_by_username(username):
        raise HTTPException(status_code=400, detail='用户名已存在')
    if db.get_supplier_by_phone(phone):
        raise HTTPException(status_code=400, detail='手机号已被注册')
    supplier_id = db.create_supplier_with_phone(username, email, phone, password, '', '', '')
    if not supplier_id:
        raise HTTPException(status_code=400, detail='注册失败，请检查信息是否重复')
    return {'ok': True, 'message': '注册成功，请等待管理员审核后登录'}


@app.post('/auth/password/reset')
def auth_password_reset(req: ResetPasswordRequest):
    role = (req.role or '').strip()
    phone = (req.phone or '').strip()
    new_password = (req.new_password or '').strip()

    if role not in ('服装设计师', '面料供应商'):
        raise HTTPException(status_code=400, detail='无效的账号类型')
    if not phone or not new_password:
        raise HTTPException(status_code=400, detail='手机号和新密码不能为空')

    if role == '服装设计师':
        user = db.get_user_by_phone(phone)
        if not user:
            raise HTTPException(status_code=404, detail='该手机号未注册')
        db.update_user_password(int(user['id']), new_password)
        return {'ok': True, 'message': '密码重置成功'}

    supplier = db.get_supplier_by_phone(phone)
    if not supplier:
        raise HTTPException(status_code=404, detail='该手机号未注册')
    db.update_supplier_password(int(supplier['id']), new_password)
    return {'ok': True, 'message': '密码重置成功'}


@app.get('/supplier/fabrics/my')
def supplier_my_fabrics(sess=Depends(get_current_session)):
    if sess['account_type'] != 'supplier':
        raise HTTPException(status_code=403, detail='仅供应商可访问')
    rows = db.get_supplier_fabrics(sess['account_id'])
    return {'items': [dict(r) for r in rows]}


@app.post('/auth/profile/user')
def update_user_profile(req: UserProfileUpdateRequest, sess=Depends(get_current_session)):
    if sess['account_type'] != 'user':
        raise HTTPException(status_code=403, detail='仅用户可访问')
    db.update_user_profile(
        sess['account_id'],
        company_name=(req.company_name or '').strip(),
        position=(req.position or '').strip(),
        contact_info=(req.contact_info or '').strip(),
    )
    row = db.get_user_by_id(sess['account_id'])
    return {'ok': True, 'data': dict(row) if row else None}


@app.post('/auth/profile/supplier')
def update_supplier_profile(req: SupplierProfileUpdateRequest, sess=Depends(get_current_session)):
    if sess['account_type'] != 'supplier':
        raise HTTPException(status_code=403, detail='仅供应商可访问')
    db.update_supplier_profile(
        sess['account_id'],
        company_name=(req.company_name or '').strip(),
        contact_info=(req.contact_info or '').strip(),
        qualification=(req.qualification or '').strip(),
    )
    row = db.get_supplier_by_id(sess['account_id'])
    return {'ok': True, 'data': dict(row) if row else None}


@app.post('/auth/password/change')
def change_password(req: ChangePasswordRequest, sess=Depends(get_current_session)):
    old_password = (req.old_password or '').strip()
    new_password = (req.new_password or '').strip()
    if not old_password or not new_password:
        raise HTTPException(status_code=400, detail='请填写完整信息')

    if sess['account_type'] == 'user':
        row = db.get_user_by_id(sess['account_id'])
        if not row:
            raise HTTPException(status_code=404, detail='用户不存在')
        if not db.verify_password(old_password, row['password_hash']):
            raise HTTPException(status_code=400, detail='当前密码不正确')
        db.update_user_password(sess['account_id'], new_password)
        return {'ok': True, 'message': '密码修改成功'}

    if sess['account_type'] == 'supplier':
        row = db.get_supplier_by_id(sess['account_id'])
        if not row:
            raise HTTPException(status_code=404, detail='供应商不存在')
        if not db.verify_password(old_password, row['password_hash']):
            raise HTTPException(status_code=400, detail='当前密码不正确')
        db.update_supplier_password(sess['account_id'], new_password)
        return {'ok': True, 'message': '密码修改成功'}

    raise HTTPException(status_code=403, detail='当前角色不可修改密码')


@app.get('/auth/settings/{key}')
def auth_get_setting(key: str, sess=Depends(get_current_session)):
    if sess['account_type'] not in ('user', 'supplier'):
        raise HTTPException(status_code=403, detail='仅登录用户可访问')
    v = db.get_setting(key, '')
    return {'key': key, 'value': str(v if v is not None else '')}


@app.post('/auth/settings')
def auth_set_setting(req: AuthSettingUpsertRequest, sess=Depends(get_current_session)):
    if sess['account_type'] not in ('user', 'supplier'):
        raise HTTPException(status_code=403, detail='仅登录用户可访问')
    key = (req.key or '').strip()
    if not key:
        raise HTTPException(status_code=400, detail='key 不能为空')
    db.set_setting(key, str(req.value if req.value is not None else ''))
    return {'ok': True, 'key': key, 'value': str(req.value if req.value is not None else '')}


@app.post('/supplier/fabrics')
def supplier_add_fabric(req: SupplierFabricCreateRequest, sess=Depends(get_current_session)):
    if sess['account_type'] != 'supplier':
        raise HTTPException(status_code=403, detail='仅供应商可访问')

    fabric_no = (req.fabric_no or '').strip()
    image_path = (req.image_path or '').strip()
    if not fabric_no:
        raise HTTPException(status_code=400, detail='请填写面料编号（必填）')
    if db.fabric_no_exists(sess['account_id'], fabric_no):
        raise HTTPException(status_code=400, detail=f'面料编号「{fabric_no}」已存在，请更换后再提交')
    if not image_path:
        raise HTTPException(status_code=400, detail='请选择面料图片（必填）')

    fabric_id = db.add_fabric(
        supplier_id=sess['account_id'],
        name=(req.name or '').strip(),
        fabric_no=fabric_no,
        image_path=image_path,
        composition=(req.composition or '').strip(),
        weight=(req.weight or '').strip(),
        width=(req.width or '').strip(),
        size=(req.size or '').strip(),
    )
    row = db.get_supplier_fabrics(sess['account_id'])
    latest = None
    for r in row:
        if int(r['id']) == int(fabric_id):
            latest = dict(r)
            break
    return {'ok': True, 'id': int(fabric_id), 'item': latest}


@app.post('/recharge/redeem')
def redeem(req: RedeemCardRequest, request: Request, sess=Depends(get_current_session)):
    acct_type = sess['account_type']
    if acct_type not in ('user', 'supplier'):
        raise HTTPException(status_code=403, detail='当前角色不可充值')

    ip = _client_ip(request)
    user_agent = (request.headers.get('user-agent') or '').strip()
    now = datetime.utcnow()
    ip_key = str(ip or 'unknown')
    acct_key = f"{acct_type}:{int(sess['account_id'])}"

    ip_state = REDEEM_RATE_BY_IP.get(ip_key)
    if not ip_state or now > ip_state['reset_at']:
        ip_state = {'count': 0, 'reset_at': now + timedelta(seconds=REDEEM_WINDOW_SECONDS)}
    ip_state['count'] += 1
    REDEEM_RATE_BY_IP[ip_key] = ip_state
    if ip_state['count'] > REDEEM_IP_MAX_ATTEMPTS:
        db.add_recharge_audit(acct_type, int(sess['account_id']), req.card_code, False, reason='redeem_rate_limited_ip', ip=ip, user_agent=user_agent)
        raise HTTPException(status_code=429, detail='请求过于频繁，请稍后再试')

    acct_state = REDEEM_RATE_BY_ACCOUNT.get(acct_key)
    if not acct_state or now > acct_state['reset_at']:
        acct_state = {'count': 0, 'reset_at': now + timedelta(seconds=REDEEM_WINDOW_SECONDS)}
    acct_state['count'] += 1
    REDEEM_RATE_BY_ACCOUNT[acct_key] = acct_state
    if acct_state['count'] > REDEEM_ACCOUNT_MAX_ATTEMPTS:
        db.add_recharge_audit(acct_type, int(sess['account_id']), req.card_code, False, reason='redeem_rate_limited_account', ip=ip, user_agent=user_agent)
        raise HTTPException(status_code=429, detail='请求过于频繁，请稍后再试')

    failed_recent = db.count_recent_failed_redeems(seconds=900, account_id=int(sess['account_id']))
    if failed_recent >= 8:
        db.add_recharge_audit(acct_type, int(sess['account_id']), req.card_code, False, reason='redeem_temp_locked', ip=ip, user_agent=user_agent)
        raise HTTPException(status_code=429, detail='兑换尝试过多，请15分钟后再试')

    ok, amount, msg = db.redeem_recharge_card(sess['account_id'], req.card_code, account_type=acct_type)
    db.add_recharge_audit(acct_type, int(sess['account_id']), req.card_code, ok, reason=msg, ip=ip, user_agent=user_agent)
    if not ok:
        recent_failed = db.count_recent_failed_redeems(seconds=300)
        if recent_failed >= 30:
            print(f"[SECURITY_ALERT] 充值兑换失败激增：最近5分钟失败 {recent_failed} 次，ip={ip}, account={acct_key}")
        raise HTTPException(status_code=400, detail='卡密无效或不可用')

    REDEEM_RATE_BY_ACCOUNT.pop(acct_key, None)
    return {'ok': True, 'amount': amount, 'message': msg}


@app.get('/admin/security/overview')
def admin_security_overview(minutes: int = 60, sess=Depends(get_current_session)):
    if not bool(sess.get('is_admin')):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    return {'ok': True, 'data': db.get_security_overview(minutes=minutes)}


@app.get('/admin/security/top-ips')
def admin_security_top_ips(minutes: int = 60, limit: int = 10, sess=Depends(get_current_session)):
    if not bool(sess.get('is_admin')):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    return {'ok': True, 'items': db.get_top_attack_ips(minutes=minutes, limit=limit)}


@app.get('/admin/security/events')
def admin_security_events(minutes: int = 60, limit: int = 100, sess=Depends(get_current_session)):
    if not bool(sess.get('is_admin')):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    return {'ok': True, 'items': db.get_recent_security_events(minutes=minutes, limit=limit)}


@app.get('/transactions/my')
def my_transactions(limit: int = 50, sess=Depends(get_current_session)):
    if sess['account_type'] == 'supplier':
        rows = db.get_supplier_transactions(sess['account_id'], limit=limit)
        return {'items': [dict(r) for r in rows]}
    if sess['account_type'] == 'user':
        rows = db.get_user_transactions(sess['account_id'], limit=limit)
        return {'items': [dict(r) for r in rows]}
    raise HTTPException(status_code=403, detail='当前角色不支持')


@app.post('/billing/precharge')
def billing_precharge(req: BillingPrechargeRequest, sess=Depends(get_current_session)):
    if sess['account_type'] != 'user':
        raise HTTPException(status_code=403, detail='仅普通用户支持扣费')

    amount = float(req.amount or 0)
    if amount <= 0:
        raise HTTPException(status_code=400, detail='扣费金额必须大于0')

    request_id = (req.request_id or '').strip()
    idem_key = f"{sess['account_id']}:{request_id}" if request_id else ''
    if idem_key and idem_key in IDEMPOTENT_PRECHARGE:
        cached = IDEMPOTENT_PRECHARGE[idem_key]
        latest = db.get_user_by_id(sess['account_id'])
        return {
            'ok': True,
            'billing_id': int(cached.get('billing_id') or 0),
            'balance': float((latest['balance'] if latest else 0) or 0),
            'idempotent': True,
        }

    user = db.get_user_by_id(sess['account_id'])
    if not user:
        raise HTTPException(status_code=404, detail='用户不存在')

    balance = float(user['balance'] or 0)
    if balance < amount:
        raise HTTPException(status_code=400, detail='余额不足')

    db.update_user_balance(sess['account_id'], -amount)
    db.add_transaction(sess['account_id'], 'preconsume', -amount, f"{(req.scene or '图片生成').strip() or '图片生成'} 预扣费")

    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO billing_precharges (user_id, scene, amount, status, reason) VALUES (?, ?, ?, 'pending', ?)",
        (sess['account_id'], (req.scene or '').strip(), amount, f"rid:{request_id}" if request_id else '')
    )
    billing_id = cursor.lastrowid
    conn.commit()
    conn.close()

    if idem_key:
        IDEMPOTENT_PRECHARGE[idem_key] = {'billing_id': int(billing_id), 'created_at': datetime.utcnow()}

    latest = db.get_user_by_id(sess['account_id'])
    return {'ok': True, 'billing_id': billing_id, 'balance': float(latest['balance'] or 0)}


@app.post('/billing/finalize')
def billing_finalize(req: BillingFinalizeRequest, sess=Depends(get_current_session)):
    if sess['account_type'] != 'user':
        raise HTTPException(status_code=403, detail='仅普通用户支持扣费')

    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute(
        'SELECT * FROM billing_precharges WHERE id = ? AND user_id = ?',
        (int(req.billing_id), sess['account_id'])
    )
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail='预扣记录不存在')

    if row['status'] in ('settled', 'refunded'):
        conn.close()
        latest = db.get_user_by_id(sess['account_id'])
        return {
            'ok': True,
            'billing_id': int(req.billing_id),
            'status': row['status'],
            'balance': float((latest['balance'] if latest else 0) or 0),
        }

    if bool(req.success):
        cursor.execute(
            "UPDATE billing_precharges SET status='settled', reason=?, settled_at=CURRENT_TIMESTAMP WHERE id=?",
            ((req.reason or '').strip(), int(req.billing_id))
        )
        conn.commit()
        conn.close()
        latest = db.get_user_by_id(sess['account_id'])
        return {
            'ok': True,
            'billing_id': int(req.billing_id),
            'status': 'settled',
            'balance': float((latest['balance'] if latest else 0) or 0),
        }

    refund_amount = float(row['amount'] or 0)
    reason = (req.reason or '生成失败').strip()
    db.update_user_balance(sess['account_id'], refund_amount)
    db.add_transaction(sess['account_id'], 'refund', refund_amount, f"{(row['scene'] or '图片生成')} 返还预扣费用：{reason}")

    cursor.execute(
        "UPDATE billing_precharges SET status='refunded', reason=?, settled_at=CURRENT_TIMESTAMP WHERE id=?",
        (reason, int(req.billing_id))
    )
    conn.commit()
    conn.close()

    latest = db.get_user_by_id(sess['account_id'])
    return {
        'ok': True,
        'billing_id': int(req.billing_id),
        'status': 'refunded',
        'balance': float((latest['balance'] if latest else 0) or 0),
    }


@app.get('/admin/cards')
def admin_cards(amount: Optional[float] = None, keyword: str = '', sess=Depends(get_current_session)):
    if not sess.get('is_admin'):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    rows = db.search_recharge_cards(keyword=keyword, amount=amount)
    return {'items': [dict(r) for r in rows]}


@app.post('/admin/cards/generate')
def admin_generate_cards(req: GenerateCardsRequest, sess=Depends(get_current_session)):
    if not sess.get('is_admin'):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    created = db.batch_create_recharge_cards(req.amount, req.count)
    return {'created': created}


@app.get('/admin/users')
def admin_users(sess=Depends(get_current_session)):
    if not sess.get('is_admin'):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    rows = db.get_all_users()
    return {'items': [dict(r) for r in rows]}


@app.post('/admin/users/{user_id}/topup')
def admin_user_topup(user_id: int, req: AdminUserTopupRequest, sess=Depends(get_current_session)):
    if not sess.get('is_admin'):
        raise HTTPException(status_code=403, detail='仅管理员可访问')

    user = db.get_user_by_id(int(user_id))
    if not user:
        raise HTTPException(status_code=404, detail='用户不存在')

    amount = float(req.amount or 0)
    if amount <= 0:
        raise HTTPException(status_code=400, detail='充值点数必须大于0')

    desc = (req.description or '').strip() or '管理员手动充值'
    db.update_user_balance(int(user_id), amount)
    db.add_transaction(int(user_id), 'recharge', amount, desc)

    latest = db.get_user_by_id(int(user_id))
    return {
        'ok': True,
        'user_id': int(user_id),
        'amount': amount,
        'balance': float((latest['balance'] if latest else 0) or 0),
        'message': '充值成功',
    }


@app.post('/admin/users/{user_id}/toggle-active')
def admin_toggle_user_active(user_id: int, sess=Depends(get_current_session)):
    if not sess.get('is_admin'):
        raise HTTPException(status_code=403, detail='仅管理员可访问')

    user = db.get_user_by_id(int(user_id))
    if not user:
        raise HTTPException(status_code=404, detail='用户不存在')

    db.toggle_user_active(int(user_id))
    latest = db.get_user_by_id(int(user_id))
    is_active = int((latest['is_active'] if latest else 0) or 0)
    return {
        'ok': True,
        'user_id': int(user_id),
        'is_active': is_active,
        'status_text': '正常' if is_active else '已冻结'
    }


@app.get('/admin/transactions')
def admin_transactions(limit: Optional[int] = None, sess=Depends(get_current_session)):
    if not sess.get('is_admin'):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    rows = db.get_all_transactions(limit=limit)
    return {'items': [dict(r) for r in rows]}


@app.get('/admin/settings')
def admin_settings(sess=Depends(get_current_session)):
    if not sess.get('is_admin'):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    conn = db.get_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT key, value FROM settings ORDER BY key ASC')
    rows = cursor.fetchall()
    conn.close()
    return {'items': [dict(r) for r in rows]}


@app.get('/admin/settings/{key}')
def admin_get_setting(key: str, sess=Depends(get_current_session)):
    if not sess.get('is_admin'):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    val = db.get_setting(key, None)
    if val is None:
        raise HTTPException(status_code=404, detail='配置不存在')
    return {'key': key, 'value': str(val)}


@app.post('/admin/settings')
def admin_set_setting(req: AdminSettingUpsertRequest, sess=Depends(get_current_session)):
    if not sess.get('is_admin'):
        raise HTTPException(status_code=403, detail='仅管理员可访问')
    key = (req.key or '').strip()
    if not key:
        raise HTTPException(status_code=400, detail='key 不能为空')
    db.set_setting(key, str(req.value or ''))
    return {'ok': True, 'key': key, 'value': str(req.value or '')}

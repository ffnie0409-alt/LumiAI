import re
import requests


def _normalize_version(version):
    text = str(version or '').strip().lower().lstrip('v')
    parts = re.findall(r'\d+', text)
    if not parts:
        return (0, 0, 0)
    nums = [int(x) for x in parts[:3]]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def is_newer_version(remote_version, local_version):
    return _normalize_version(remote_version) > _normalize_version(local_version)


def check_for_update(current_version, manifest_url, timeout=(3, 8)):
    """
    manifest_url should return JSON like:
    {
      "version": "1.2.0",
      "download_url": "https://...",
      "notes": "更新说明...",
      "force": false
    }
    """
    if not manifest_url:
        return {'ok': False, 'reason': 'empty_manifest_url'}

    try:
        resp = requests.get(manifest_url, timeout=timeout)
        if resp.status_code >= 400:
            return {'ok': False, 'reason': f'http_{resp.status_code}'}
        data = resp.json() if resp.text else {}
        remote_version = str(data.get('version') or '').strip()
        if not remote_version:
            return {'ok': False, 'reason': 'missing_version'}

        has_update = is_newer_version(remote_version, current_version)
        return {
            'ok': True,
            'has_update': has_update,
            'current_version': str(current_version or ''),
            'remote_version': remote_version,
            'download_url': str(data.get('download_url') or '').strip(),
            'notes': str(data.get('notes') or '').strip(),
            'force': bool(data.get('force', False)),
        }
    except Exception as ex:
        return {'ok': False, 'reason': str(ex)}

import httpx
import config

TIMEOUT = 10.0

# 内存里缓存的 token，进程重启后清空、重新登录即可
_token = None


def _login() -> str:
    """调用项目1 登录接口，拿到新 token。失败抛异常，由上层兜底。"""
    resp = httpx.post(
        f"{config.JAVA_BASE_URL}/user/login",
        json={"username": config.JAVA_USERNAME, "password": config.JAVA_PASSWORD},
        timeout=TIMEOUT,
    )
    data = resp.json()
    # 项目1 统一返回：code=1 成功，token 在 data 字段
    if data.get("code") != 1:
        raise RuntimeError(f"项目1 登录失败: {data.get('msg')}")
    return data["data"]


def get_token() -> str:
    """取缓存 token；没有就先登录一次。"""
    global _token
    if not _token:
        _token = _login()
    return _token


def refresh_token() -> str:
    """强制重新登录（token 过期 / 401 时调用），覆盖缓存。"""
    global _token
    _token = _login()
    return _token

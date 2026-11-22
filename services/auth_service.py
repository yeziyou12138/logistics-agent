import httpx
import config

TIMEOUT = 10.0


def login(username: str, password: str) -> str:
    """登录代理：把用户凭据转发给项目1 /user/login，原样返回 {code,data,msg}。

    改造说明：旧版本在这里维护一个"服务账号"的全局 token 缓存，
    所有 Agent 用户共享同一身份，无法做数据权限隔离。
    现在 Agent 不持有任何长期身份：用户登录后拿到自己的 JWT，
    之后每次 /chat 请求经 Authorization 头透传，工具调用以该用户身份执行。
    """
    resp = httpx.post(
        f"{config.JAVA_BASE_URL}/user/login",
        json={"username": username, "password": password},
        timeout=TIMEOUT,
    )
    return resp.text

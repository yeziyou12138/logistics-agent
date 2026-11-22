import json
import redis
import config

# decode_responses=True：取出来直接是字符串，不用再 decode
# protocol=2：本机 Redis 5.0 不兼容 redis-py 8 默认的新协议，显式用 RESP2
client = redis.Redis(**config.REDIS_CONFIG, decode_responses=True, protocol=2)

KEY_PREFIX = "agent:memory:"
MAX_MESSAGES = 20  # 只保留最近 20 条，防止上下文过长


def get_history(session_id: str) -> list:
    """读取某会话的历史消息，没有就返回空列表。"""
    history = client.get(KEY_PREFIX + session_id)
    return [] if history is None else json.loads(history)


def save_message(session_id: str, role: str, content: str) -> None:
    """把一条消息追加到历史里，并截断到最近 MAX_MESSAGES 条。"""
    history = get_history(session_id)
    history.append({"role": role, "content": content})
    history = history[-MAX_MESSAGES:]
    client.set(KEY_PREFIX + session_id, json.dumps(history, ensure_ascii=False))

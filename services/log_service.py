import json
from datetime import datetime
from pathlib import Path

# 日志目录与文件：项目根目录 / logs / agent.jsonl（JSON Lines，每行一条）
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE = LOG_DIR / "agent.jsonl"

# observation 摘要截断长度，避免日志文件越滚越大
MAX_OBSERVATION_LEN = 500

# 工具兜底/失败返回的前缀，用来判断这一步是否失败
_FAILURE_PREFIXES = ("调用失败", "业务服务暂时不可用", "未知工具")


def _truncate(text: str) -> str:
    """把过长的返回摘要截断到 MAX_OBSERVATION_LEN，保留前面关键内容。"""
    if text is None:
        return ""
    if len(text) <= MAX_OBSERVATION_LEN:
        return text
    return text[:MAX_OBSERVATION_LEN] + "..."


def is_failure(observation: str) -> bool:
    """根据工具返回文本判断这一步是否失败（兜底文案 / 错误说明 / 未知工具）。"""
    return any(observation.startswith(prefix) for prefix in _FAILURE_PREFIXES)


def log_event(event: dict) -> None:
    """往日志文件追加一条 JSON 事件。"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    event["timestamp"] = datetime.now().isoformat()
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")



def log_tool_call(session_id: str, tool_name: str, arguments: dict,
                  observation: str, duration_ms: float, success: bool,
                  error: str = None) -> None:
    """记录一次工具调用事件。"""
    event = {
        "session_id": session_id,
        "event": "tool_call",
        "tool_name": tool_name,
        "arguments": arguments,
        "observation": _truncate(observation),
        "duration_ms": round(duration_ms, 2),
        "success": success,
        "error": error,
    }
    log_event(event)

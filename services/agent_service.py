import time
from services import llm_service, http_client, memory_service, log_service
from schemas import ToolStep

MAX_STEPS = 5  # 最多循环 5 轮，防止模型反复调工具卡死


def run(session_id: str, user_message: str, user_token: str):
    """
    ReAct 主循环。
    返回: (reply: str, steps: list[ToolStep])
    """
    messages = memory_service.get_history(session_id)
    messages.append({"role": "user", "content": user_message})

    steps = []
    reply = ""

    for _ in range(MAX_STEPS):
        result = llm_service.call_llm(messages)

        if not result["tool_calls"]:
            reply = result["content"] or ""
            break

        for call in result["tool_calls"]:
            name = call["name"]
            args = call["arguments"]

            start = time.perf_counter()
            observation = http_client.execute_tool(name, args, user_token)
            duration_ms = (time.perf_counter() - start) * 1000
            success = not log_service.is_failure(observation)
            log_service.log_tool_call(session_id, name, args, observation, duration_ms, success)

            steps.append(ToolStep(tool_name=name, arguments=args, observation=observation))
            messages.append({"role": "user", "content": f"[工具 {name} 返回] {observation}"})

    if not reply:
        reply = "抱歉，处理这个问题时超出了最大工具调用步数，请换个问法或稍后再试。"

    memory_service.save_message(session_id, "user", user_message)
    memory_service.save_message(session_id, "assistant", reply)

    return reply, steps


def run_stream(session_id: str, user_message: str, user_token: str):
    """
    流式版 ReAct 主循环，逐段 yield 事件 dict：
    {"type": "tool", "step": {...}} / {"type": "token", "content": ...} / {"type": "done", "reply", "steps"}
    """
    messages = memory_service.get_history(session_id)
    messages.append({"role": "user", "content": user_message})

    steps = []
    reply = ""

    for _ in range(MAX_STEPS):
        round_content = []
        tool_calls = []

        # 边收模型流：token 片段向上推，done 事件拿到本轮完整文字和工具调用
        for ev in llm_service.call_llm_stream(messages):
            if ev["type"] == "token":
                round_content.append(ev["content"])
                yield {"type": "token", "content": ev["content"]}
            elif ev["type"] == "done":
                round_content = [ev["content"]]
                tool_calls = ev["tool_calls"]

        # 本轮没有工具调用：模型已经给出最终回答
        if not tool_calls:
            reply = "".join(round_content)
            break

        # 逐个执行工具，每执行完推一个 tool 事件
        for call in tool_calls:
            name = call["name"]
            args = call["arguments"]

            start = time.perf_counter()
            observation = http_client.execute_tool(name, args, user_token)
            duration_ms = (time.perf_counter() - start) * 1000
            success = not log_service.is_failure(observation)
            log_service.log_tool_call(session_id, name, args, observation, duration_ms, success)

            step = ToolStep(tool_name=name, arguments=args, observation=observation)
            steps.append(step)
            messages.append({"role": "user", "content": f"[工具 {name} 返回] {observation}"})
            yield {"type": "tool", "step": step.model_dump()}

    if not reply:
        reply = "抱歉，处理这个问题时超出了最大工具调用步数，请换个问法或稍后再试。"

    memory_service.save_message(session_id, "user", user_message)
    memory_service.save_message(session_id, "assistant", reply)

    yield {"type": "done", "reply": reply, "steps": [s.model_dump() for s in steps]}

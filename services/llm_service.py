import json
from openai import OpenAI
import config
from tools.tool_definitions import TOOLS

# 初始化客户端：地址和密钥都从 config 读
client = OpenAI(api_key=config.API_KEY, base_url=config.BASE_URL)

# 系统提示词：给 Agent 定行为规矩，避免模型反复调工具、重复检索
SYSTEM_PROMPT = """你是一个供应链物流决策助手，可以调用工具获取实时业务数据和企业规则。

工具分工：
- get_order / get_stock / get_product / get_logistics：查询单笔订单、库存、商品、物流等实时业务数据；
- assess_risk_orders：一次性盘点全部在途订单的物流与库存风险，返回风险清单；遇到“哪些订单可能延期 / 有交付风险 / 帮我排查问题订单”这类批量盘点问题时，优先调用它，不要逐单反复查询；
- search_knowledge：仅当用户询问售后、退换货、配送时效、库存规则、发票、促销等规则/政策/条款类问题时，才检索知识库。

行为要求：
1. 业务数据以工具返回为准，不要编造订单号、库存、价格、物流单号；
2. 已经拿到足够回答问题的数据后，直接用自然语言总结回答，不要再调用工具；
3. 工具结果拿到后不要重复调用：风险清单只盘点一次，规则最多检索一次（物流异常、库存/缺货处置合并成一次查询，不要拆成多次）；
4. 回答简洁，关键信息（单号、数量、状态、时间）列清楚；
5. 盘点出风险订单后，若要给出处置建议（物流异常/缺货/延期怎么处理、配送时效规定等），先调用一次 search_knowledge 检索企业规则；清单和规则都齐了就立即停止调工具，直接汇总回答，不要编造政策条款。"""


def call_llm(messages: list) -> dict:
    """
    把消息列表发给大模型，解析后返回：
    {"content": 文字回答(可能为 None), "tool_calls": [{"name": 工具名, "arguments": 参数字典}]}
    """
    # system 消息只发给模型，不写入会话历史
    payload = [{"role": "system", "content": SYSTEM_PROMPT}] + messages
    resp = client.chat.completions.create(
        model=config.CHAT_MODEL,
        messages=payload,
        tools=TOOLS,
        tool_choice="auto",
    )

    msg = resp.choices[0].message

    tool_calls = []
    if msg.tool_calls:
        for tc in msg.tool_calls:
            tool_calls.append({
                "name": tc.function.name,
                "arguments": json.loads(tc.function.arguments),
            })

    return {
        "content": msg.content,
        "tool_calls": tool_calls,
    }


def call_llm_stream(messages: list):
    """
    流式调用大模型，逐段 yield 事件：
    {"type": "token", "content": 文字片段}
    {"type": "done", "content": 完整文字, "tool_calls": [{"name", "arguments"}]}
    """
    payload = [{"role": "system", "content": SYSTEM_PROMPT}] + messages
    stream = client.chat.completions.create(
        model=config.CHAT_MODEL,
        messages=payload,
        tools=TOOLS,
        tool_choice="auto",
        stream=True,
    )

    content_parts = []
    # tool_calls 分片累积：index -> {"name": "工具名片段累加", "arguments": [参数片段...]}
    tool_acc = {}

    for chunk in stream:
        if not chunk.choices:
            continue  # 末尾统计等空块没有 choices，跳过
        delta = chunk.choices[0].delta

        # 文字片段：边收边往外推
        if delta.content:
            content_parts.append(delta.content)
            yield {"type": "token", "content": delta.content}

        # 工具调用分片：按 index 把名字、参数片段累加起来
        if delta.tool_calls:
            for tc in delta.tool_calls:
                idx = tc.index
                slot = tool_acc.setdefault(idx, {"name": "", "arguments": []})
                if tc.function and tc.function.name:
                    slot["name"] += tc.function.name
                if tc.function and tc.function.arguments:
                    slot["arguments"].append(tc.function.arguments)

    # 轮末把分片拼回完整工具调用：参数片段 join 成字符串再解析 JSON
    tool_calls = []
    for idx in sorted(tool_acc):
        slot = tool_acc[idx]
        args_str = "".join(slot["arguments"])
        tool_calls.append({
            "name": slot["name"],
            "arguments": json.loads(args_str) if args_str else {},
        })

    yield {"type": "done", "content": "".join(content_parts), "tool_calls": tool_calls}

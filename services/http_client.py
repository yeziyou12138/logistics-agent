import json
import time

import httpx

import config

TIMEOUT = 10.0
MAX_RETRY = 1

# 可重试的异常：连接失败、读/连超时；5xx 状态码重试下一步再补
_RETRYABLE_EXC = (httpx.ConnectError, httpx.TimeoutException)


def _java_get(path: str, params: dict = None, token: str = "") -> str:
    """带用户自己的 token 调项目1 的 GET 接口；token 失效(401)时提示重新登录，而不是以服务账号顶替。"""
    resp = httpx.get(
        f"{config.JAVA_BASE_URL}{path}",
        params=params,
        headers={"Authorization": token},
        timeout=TIMEOUT,
    )
    if resp.status_code == 401:
        return '{"code":0,"msg":"登录状态已失效，请重新登录"}'
    return resp.text


def _parse_data(resp_text: str):
    """解析项目1/2 统一返回 {code, data, msg}；解析失败返回 (None, None)。"""
    try:
        obj = json.loads(resp_text)
        return obj.get("code"), obj.get("data")
    except Exception:
        return None, None


def _get_order(args: dict, token: str) -> str:
    order_no = args.get("orderNo")
    status = args.get("status")
    if order_no:
        return _java_get(f"/order/{order_no}", None, token)
    if status:
        return _java_get("/order/list", {"status": status}, token)
    return _java_get("/order/list", None, token)


def _get_stock(args: dict, token: str) -> str:
    product_id = args.get("productId")
    return _java_get(f"/stock/{product_id}", None, token)


def _get_product(args: dict, token: str) -> str:
    keyword = args.get("keyword")
    return _java_get("/product/list", {"name": keyword}, token)


def _get_logistics(args: dict, token: str) -> str:
    order_no = args.get("orderNo")
    return _java_get(f"/logistics/{order_no}", None, token)


def _search_knowledge(args: dict, token: str = "") -> str:
    # 项目2 知识库是企业公开规则，不属于个人数据，无需用户 token
    query = args.get("query")
    resp = httpx.post(
        f"{config.RAG_BASE_URL}/knowledge-bases/{config.RAG_KB_ID}/search",
        json={"question": query, "top_k": 5},
        timeout=TIMEOUT,
    )
    return resp.text


def _assess_risk_orders(args: dict, token: str) -> str:
    """聚合在途订单的物流 + 库存，标出交付风险，返回给模型的清单文本。"""
    # 1. 拉订单列表（项目1 按 token 只返回当前用户自己的订单）；列表接口本身不可用时交给上层兜底
    code, orders = _parse_data(_java_get("/order/list", None, token))
    if code != 1 or not orders:
        return "暂无可盘点的在途订单，或业务服务暂不可用。"

    IN_TRANSIT = {1, 2, 3}  # 待付款 / 已付款 / 已发货；排除 4已完成、5已取消
    risk_rows = []
    normal_count = 0

    for o in orders:
        status = o.get("status")
        if status not in IN_TRANSIT:
            continue

        order_no = o.get("orderNo")
        product_id = o.get("productId")
        quantity = o.get("quantity")

        # 2. 逐单查物流、库存；单条失败不拖垮整批
        try:
            _, logistics = _parse_data(_java_get(f"/logistics/{order_no}", None, token))
            _, stock = _parse_data(_java_get(f"/stock/{product_id}", None, token))
        except Exception:
            risk_rows.append(
                f"- 订单 {order_no}（商品ID {product_id}，数量 {quantity}）：核查失败，请稍后重试。"
            )
            continue

        tags = []    # 风险标签
        reasons = []  # 对应原因

        if logistics and (logistics.get("exception") == 1 or logistics.get("status") == 4):
            tags.append("物流异常")
            reasons.append("物流状态异常或被标记异常")

        sq = stock.get("quantity") if stock else None
        wt = stock.get("warnThreshold") if stock else None

        if sq is not None and wt is not None and sq <= wt:
            tags.append("库存预警")
            reasons.append(f"库存余量 {sq} 不高于预警阈值 {wt}")

        if sq is not None and quantity is not None and sq < quantity:
            tags.append("库存不足")
            reasons.append(f"库存余量 {sq} 小于本单数量 {quantity}")

        # 物流 / 库存的可读描述（有无风险都带上，方便模型组织回答）
        if logistics:
            log_desc = (f"物流 {logistics.get('trackingNo')}，状态 {logistics.get('status')}，"
                        f"异常标记 {logistics.get('exception')}")
        else:
            log_desc = "暂无物流单（尚未发货）"
        if stock:
            stock_desc = f"库存余量 {stock.get('quantity')}，预警阈值 {stock.get('warnThreshold')}"
        else:
            stock_desc = "库存数据缺失"

        if tags:
            risk_rows.append(
                f"- 订单 {order_no}（商品ID {product_id}，数量 {quantity}，订单状态 {status}）\n"
                f"  风险：{'｜'.join(tags)}\n"
                f"  原因：{'；'.join(reasons)}\n"
                f"  {log_desc}；{stock_desc}"
            )
        else:
            normal_count += 1

    # 3. 组装最终清单
    total = len(risk_rows) + normal_count
    lines = [f"【在途订单风险盘点】共盘点 {total} 笔在途订单，风险 {len(risk_rows)} 笔，正常 {normal_count} 笔。"]
    if risk_rows:
        lines.append("\n风险订单：")
        lines.extend(risk_rows)
    else:
        lines.append("\n当前在途订单未发现物流异常或库存风险。")
    return "\n".join(lines)


def _is_retryable(exc: Exception) -> bool:
    """判断这个异常值不值得重试。"""
    return isinstance(exc, _RETRYABLE_EXC)


def _invoke(func, arguments: dict, token: str) -> str:
    """带一次重试地调用工具，返回给模型的字符串结果。"""
    for attempt in range(MAX_RETRY + 1):  # 第一次 + 重试 1 次
        try:
            return func(arguments, token)
        except Exception as e:
            retryable = _is_retryable(e)
            if retryable and attempt < MAX_RETRY:
                # 瞬时故障：还没到最后一次，短暂等待后重试
                time.sleep(0.2)
                continue
            if retryable:
                # 可重试，但最后一次仍然失败
                return "业务服务暂时不可用，请稍后再试"
            # 不可重试的错误：直接返回错误说明，不重试
            return f"调用失败: {type(e).__name__}({e})"
    return "业务服务暂时不可用，请稍后再试"


_DISPATCH = {
    "get_order": _get_order,
    "get_stock": _get_stock,
    "get_product": _get_product,
    "get_logistics": _get_logistics,
    "assess_risk_orders": _assess_risk_orders,
    "search_knowledge": _search_knowledge,
}


def execute_tool(tool_name: str, arguments: dict, token: str) -> str:
    func = _DISPATCH.get(tool_name)
    if func is None:
        return f"未知工具: {tool_name}"
    return _invoke(func, arguments, token)

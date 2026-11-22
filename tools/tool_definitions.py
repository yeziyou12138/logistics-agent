# 给大模型看的工具清单：每个工具含名字、用途、参数 schema
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "查询订单：传订单号查订单详情；不传订单号时可按订单状态查询订单列表（1待付款、2已付款、3已发货、4已完成、5已取消）",
            "parameters": {
                "type": "object",
                "properties": {
                    "orderNo": {"type": "string", "description": "订单号，如 SO1792478344269；可选，不传则按状态查列表"},
                    "status": {"type": "integer", "description": "订单状态，可选：1待付款、2已付款、3已发货、4已完成、5已取消"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_stock",
            "description": "按商品 ID 查询当前库存数量和库存预警阈值",
            "parameters": {
                "type": "object",
                "properties": {
                    "productId": {"type": "integer", "description": "商品 ID"}
                },
                "required": ["productId"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product",
            "description": "按商品名称关键字搜索商品，返回匹配的商品列表（含商品 ID、名称、价格）",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "商品名称搜索关键字"}
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_logistics",
            "description": "按订单号查询物流状态和是否异常",
            "parameters": {
                "type": "object",
                "properties": {
                    "orderNo": {"type": "string", "description": "订单号，如 SO1792478344269"}
                },
                "required": ["orderNo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "assess_risk_orders",
            "description": "盘点当前在途订单的交付风险：后端一次性汇总每笔订单的物流状态和库存余量，标出物流异常、库存预警、库存不足的订单，返回风险清单。用于回答“哪些订单可能延期/有交付风险”这类问题。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": "检索企业内部规则知识库（售后、退换货、配送时效、库存规则、发票、促销等规则/政策/条款）；仅当用户问规则、政策、条款类问题时使用，查询实时业务数据不要用这个工具",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "要检索的规则问题"}
                },
                "required": ["query"],
            },
        },
    },
]

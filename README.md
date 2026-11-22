# AI 物流决策 Agent（项目3）

基于大模型 Function Calling 的 ReAct 智能体：接收自然语言问题，自主判断该查业务数据还是检索企业规则，调用下游工具拿到结果后汇总回答；支持流式输出、多轮记忆、工具调用链路日志，并配套一个简单聊天网页。

本项目是三系统联动中的**编排层**，上游对接业务系统（项目1）和 RAG 知识库（项目2）。

---

## 一、三系统联动架构

```
                        浏览器（聊天网页）
                            │  HTTP / SSE
                            ▼
┌───────────────────────────────────────────────────┐
│  项目3  LogisticsAgent  :8010   （Agent 编排层）      │
│                                                     │
│  main.py            路由：网页 / 非流式 / 流式 SSE   │
│  agent_service.py  ReAct 主循环（最多 5 轮）        │
│  llm_service.py     大模型调用（非流式 + 流式）       │
│  http_client.py     下游工具调用、失败兜底与有限重试   │
│  memory_service.py   多轮对话记忆 → agent-redis:6379 │
│  log_service.py     工具调用链路日志 → logs/agent.jsonl│
└───────────────┬───────────────────────┬─────────────┘
                │ 工具调用                  │ 规则检索
                ▼                          ▼
┌───────────────────────────┐   ┌───────────────────────────┐
│ 项目1  SupplyChain  :8080  │   │ 项目2  RAG-KnowledgeBase :8000 │
│ Spring Boot + MyBatis-Plus │   │ FastAPI + pgvector         │
│ MySQL 容器 3307→3306       │   │ PostgreSQL 容器 5433→5432  │
│ 订单 / 库存 / 商品 / 物流接口 │   │ 文档切块 / 向量化 / TopK 检索 │
└───────────────────────────┘   └───────────────────────────┘
```

**compose 编排的 7 个服务（同一 Docker 内网，服务名即 hostname）：**

| 服务 | 容器名 | 宿主端口→容器端口 | 作用 |
|---|---|---|---|
| `mysql` | supply-mysql | 3307→3306 | 项目1 业务库，首次启动自动执行 schema.sql + seed.sql |
| `supply-redis` | supply-redis | 6380→6379 | 项目2 会话/缓存 |
| `rag-pg` | rag-postgres | 5433→5432 | 项目2 pgvector 库，首次启动自动建表 |
| `agent-redis` | agent-redis | 不映射宿主端口（仅内网） | 项目3 多轮记忆，避免与本机 6379 冲突 |
| `supply-app` | supply-app | 8080→8080 | 项目1 Spring Boot |
| `rag-app` | rag-app | 8000→8000 | 项目2 FastAPI 知识库 |
| `agent-app` | agent-app | 8010→8010 | 项目3 Agent 编排层 |

**数据流（以"哪些订单有交付风险"为例）：**

1. 网页把问题 POST 到项目3 `/chat/stream`；
2. Agent 循环调大模型，模型决定调用 `assess_risk_orders`；
3. 后端经 `http_client` 调项目1 批量拉在途订单，逐单核对物流与库存，返回风险清单；
4. 若需要给处置建议，再调项目2 `search_knowledge` 检索企业规则；
5. 模型结合清单与规则逐段生成回答，经 SSE 逐帧推回网页；每步工具调用单独以 `tool` 事件展示。

---

## 一·五、数据权限隔离（用户 token 透传）

Agent 不持有服务账号，全链路如下：

1. 前端 `POST /login` → Agent 转发项目1 `/user/login` → 返回**用户自己的 JWT**（Agent 不落盘任何身份）。
2. 每次 `POST /chat` / `/chat/stream` 带 `Authorization: <用户JWT>`，`agent_service` 把 token 透传给 `http_client.execute_tool`。
3. `http_client` 用该用户 token 调项目1：`JwtInterceptor` 验签 → `OrderController.listOrders` 按 token 里的 userId 过滤 → `getOrder` / `LogisticsController.getLogistics` 校验归属——**用户 A 查不到用户 B 的订单与物流单**。
4. token 过期（401）→ 工具返回"登录状态已失效，请重新登录"给模型，不再以服务账号顶替。
5. `search_knowledge` 无需 token：RAG 语料是企业公开规则，不属于个人数据。

会话记忆按 session_id 存 Redis；前端在换用户登录时重新生成 session_id，避免两人串用同一份对话记忆。

---

## 二、目录结构

```
LogisticsAgent/
├── main.py                  # FastAPI 路由：/health、网页 /、/chat、/chat/stream
├── config.py                # 从环境变量读取配置
├── schemas.py               # 请求/响应/步骤的 Pydantic 模型
├── requirements.txt         # Python 依赖
├── Dockerfile              # 项目3 镜像构建
├── docker-compose.yml       # 三系统 + 中间件一键编排（已实测）
├── .env.example             # 环境变量模板（真实 .env 不入库）
├── static/
│   └── index.html           # 聊天网页（fetch 读 SSE 流，渲染文字与工具卡片）
├── tools/
│   └── tool_definitions.py  # 大模型工具清单（名称 / 描述 / 参数 schema）
├── services/
│   ├── agent_service.py     # ReAct 主循环：run（非流式）/ run_stream（流式）
│   ├── llm_service.py       # 大模型调用：call_llm / call_llm_stream
│   ├── http_client.py       # 下游接口调用、鉴权刷新、失败兜底与重试
│   ├── memory_service.py    # Redis 多轮记忆（最近 20 条）
│   ├── log_service.py       # 链路 JSONL 日志
│   └── auth_service.py      # 项目1 JWT 登录与 token 刷新
└── logs/
    └── agent.jsonl          # 运行期自动生成的工具调用日志
```

---

## 三、环境要求

| 依赖 | 版本 / 地址 | 说明 |
|---|---|---|
| Docker / Compose | Docker Desktop + Compose v2 | 容器一键启动三系统 + 中间件（推荐方式） |
| Python | 3.13 | 仅本机裸跑时需要，建议用项目内 `.venv` |
| 大模型 | DashScope（OpenAI 兼容接口） | 在 `.env` 配置 `DASHSCOPE_API_KEY`、`CHAT_MODEL` |
| 项目1 | 容器内 `http://supply-app:8080` | 订单/库存/商品/物流业务接口 |
| 项目2 | 容器内 `http://rag-app:8000` | 企业规则知识库检索 |

> 容器内服务之间用 compose 服务名互通（`supply-app` / `rag-app` / `agent-redis`）；宿主浏览器访问走 `localhost:8010`。

---

## 四、启动步骤

### 方式 A：容器一键启动（已实测通过，推荐）

**前置：** 释放宿主端口 8000 / 8010 / 8080 / 3307 / 5433 / 6380——停掉本机直接运行的项目1/2/3 进程和旧的独立容器；`agent-redis` 不映射宿主端口，不占用本机 6379。

```powershell
cd C:\Users\1\IdeaProjects\LogisticsAgent

# 校验 compose 配置语法（不构建、不启动）
docker compose config --quiet

# 一键构建并启动全部 7 个服务（首次会拉基础镜像、装依赖，耗时较长）
docker compose up -d --build

# 查看服务状态，确认 supply-mysql / rag-postgres 为 healthy
docker compose ps
```

**启动后必做两步：**

1. **注册项目1 种子用户**：种子 SQL 不含密码哈希，需调注册接口建 `zhangsan / 123456`（自增 id=1，对应种子订单的 `user_id`）：

   ```powershell
   Invoke-RestMethod -Uri http://localhost:8080/user/register `
     -Method Post -ContentType "application/json" `
     -Body '{"username":"zhangsan","password":"123456"}'
   ```

2. **重新上传知识库文档**：compose 使用全新具名卷，不带旧卷里的知识库分片；首次启动后在项目2 重新上传规则文档并重建知识库，`search_knowledge` 才能检索到条款（未上传时检索返回空结果，Agent 会如实说明，不会编造）。

启动后访问：**http://localhost:8010/**

### 方式 B：本机裸跑（开发调试用）

- **项目1**：IDEA 启动 `SupplyChainApplication`，监听 8080；
- **项目2**：进入 `RAG-KnowledgeBase`，用其虚拟环境运行 `python main.py`，监听 8000；
- **项目3**：

```powershell
cd C:\Users\1\IdeaProjects\LogisticsAgent

# 首次：创建虚拟环境并安装依赖（pip 超时可换清华镜像）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 配置环境变量：复制 .env.example 为 .env，填入 DASHSCOPE_API_KEY 等

# 启动
.\.venv\Scripts\python.exe main.py
```

---

## 五、接口清单

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 健康检查，返回 `{"status":"ok"}` |
| GET | `/` | 聊天网页 |
| POST | `/chat` | 非流式对话，一次性返回完整回答与步骤 |
| POST | `/chat/stream` | 流式对话（SSE），逐帧推送事件 |

### 请求体（`/chat` 与 `/chat/stream` 相同）

```json
{ "session_id": "web-xxxx", "message": "哪些在途订单有交付风险？" }
```

### 流式事件类型（`/chat/stream`，SSE 帧格式 `data: <json>\n\n`）

| 事件 `type` | 携带字段 | 含义 |
|---|---|---|
| `token` | `content` | 模型吐出的一段文字，前端逐段追加 |
| `tool` | `step`（`tool_name` / `arguments` / `observation`） | 一步工具调用已执行完 |
| `done` | `reply` / `steps` | 整次问答结束，附完整回答与全部步骤 |

### 非流式响应

```json
{
  "reply": "完整回答……",
  "steps": [
    { "tool_name": "assess_risk_orders", "arguments": {}, "observation": "……" }
  ]
}
```

---

## 六、内置工具

| 工具名 | 作用 | 下游 |
|---|---|---|
| `get_order` | 按订单号查详情，或按状态查订单列表 | 项目1 |
| `get_stock` | 按商品 ID 查库存数量与预警阈值 | 项目1 |
| `get_product` | 按名称关键字搜索商品 | 项目1 |
| `get_logistics` | 按订单号查物流状态与是否异常 | 项目1 |
| `assess_risk_orders` | 一次性盘点全部在途订单的物流/库存风险，返回风险清单 | 项目1 |
| `search_knowledge` | 检索企业售后、时效、库存规则等政策条款 | 项目2 |

---

## 七、关键设计

- **ReAct 循环**：模型每轮决定是否调工具；工具结果塞回消息历史后进入下一轮；最多 5 轮，超限走兜底文案，避免反复调工具卡死。
- **流式工具分片拼接**：流式下工具名与参数 JSON 会分片到达，先按 `index` 攒齐，轮末 `join` 拼完整再解析；文字片段边收边推。
- **失败兜底**：下游连接失败 / 超时有限重试一次，仍失败返回友好提示，Agent 不崩溃；失败结果计入链路日志。
- **链路可观测**：每次工具调用记录会话、工具名、参数、返回、耗时、成功与否，写入 `logs/agent.jsonl`，用于排查"为什么调这个工具 / 哪一步出错"。
- **多轮记忆**：会话历史存 Redis，每轮携带最近消息；系统提示词不写入历史。

---

## 八、已知限制与待办

- compose 全新具名卷不带旧知识库分片，首次启动后需在项目2 重新上传规则文档；在此之前 `search_knowledge` 检索为空。
- 重试目前只覆盖连接错误与超时异常，5xx 服务端状态码尚未纳入；单次连接失败等待约 9 秒，偏长。
- 工具已返回结果后模型仍可能重复调用多轮，提示词已收紧去重，未根治。

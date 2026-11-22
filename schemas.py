from pydantic import BaseModel
from typing import List


# 对话请求：前端传会话 ID 和用户问题
class ChatRequest(BaseModel):
    session_id: str
    message: str


# 单步工具调用记录：演示时展示 Agent 调了哪个工具、传了什么、拿到什么
class ToolStep(BaseModel):
    tool_name: str
    arguments: dict
    observation: str


# 对话响应：最终回答 + 本轮走过的工具步骤
class ChatResponse(BaseModel):
    reply: str
    steps: List[ToolStep]


# 登录请求：凭据由 Agent 转发给项目1，成功后返回用户自己的 JWT
class LoginRequest(BaseModel):
    username: str
    password: str

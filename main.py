import json
import os

import uvicorn
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

from schemas import ChatRequest, ChatResponse, LoginRequest
from services import agent_service, auth_service

app = FastAPI(title="AI 物流决策 Agent")

# 前端页面文件目录
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index():
    with open(os.path.join(STATIC_DIR, "index.html"), encoding="utf-8") as f:
        return HTMLResponse(f.read())


@app.post("/login")
def login(req: LoginRequest):
    """登录代理：把凭据转发给项目1，返回用户自己的 JWT。Agent 自身不存任何身份。"""
    return JSONResponse(content=json.loads(auth_service.login(req.username, req.password)))


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest, authorization: str = Header(default="")):
    if not authorization:
        raise HTTPException(status_code=401, detail="未登录：请先通过 /login 获取 token")
    reply, steps = agent_service.run(req.session_id, req.message, authorization)
    return ChatResponse(reply=reply, steps=steps)


@app.post("/chat/stream")
def chat_stream(req: ChatRequest, authorization: str = Header(default="")):
    # SSE：把 run_stream 产出的每个事件包成一帧 `data: <json>\n\n` 逐条推送
    if not authorization:
        raise HTTPException(status_code=401, detail="未登录：请先通过 /login 获取 token")

    def event_gen():
        for ev in agent_service.run_stream(req.session_id, req.message, authorization):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8010)

import json
import os
import uvicorn
from fastapi import FastAPI
from fastapi.responses import StreamingResponse, HTMLResponse
from schemas import ChatRequest, ChatResponse
from services import agent_service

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


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    reply, steps = agent_service.run(req.session_id, req.message)
    return ChatResponse(reply=reply, steps=steps)


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    # SSE：把 run_stream 产出的每个事件包成一帧 `data: <json>\n\n` 逐条推送
    def event_gen():
        for ev in agent_service.run_stream(req.session_id, req.message):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8010)

import os
from dotenv import load_dotenv

load_dotenv()

# 大模型
API_KEY = os.getenv("DASHSCOPE_API_KEY")
BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
CHAT_MODEL = os.getenv("CHAT_MODEL")

# 项目1 Java 业务系统
JAVA_BASE_URL = os.getenv("JAVA_BASE_URL", "http://localhost:8080")
JAVA_USERNAME = os.getenv("JAVA_USERNAME", "zhangsan")
JAVA_PASSWORD = os.getenv("JAVA_PASSWORD", "123456")

# 项目2 RAG 知识库
RAG_BASE_URL = os.getenv("RAG_BASE_URL", "http://localhost:8000")
RAG_KB_ID = int(os.getenv("RAG_KB_ID", "27"))

# Redis 记忆
REDIS_CONFIG = {
    "host": os.getenv("REDIS_HOST", "localhost"),
    "port": int(os.getenv("REDIS_PORT", "6379")),
    "db": int(os.getenv("REDIS_DB", "0")),
}

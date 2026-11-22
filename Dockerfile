# ===== 项目3 LogisticsAgent 镜像（compose 已联调验证）=====
# 运行时基础镜像：Python 3.13 slim（与本地 .venv 3.13.5 对齐）
FROM python:3.13-slim

WORKDIR /app

# 先复制依赖清单安装，利用 Docker 层缓存：改代码不用重装依赖
COPY requirements.txt .
# 官方源超时可换清华镜像；生产环境建议用私有源
RUN pip install --no-cache-dir -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 复制项目源码
COPY . .

# 声明对外端口（真正映射在 docker-compose.yml）
EXPOSE 8010

# 启动命令：等价于本地 python main.py
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8010"]

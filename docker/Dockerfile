FROM python:3.11-slim

# 系统依赖（wkhtmltopdf用于PDF导出）
RUN apt-get update && apt-get install -y --no-install-recommends \
    wkhtmltopdf \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 应用代码
COPY . .

# 数据目录
RUN mkdir -p data/backups data/exports

EXPOSE 8000

# 默认启动Web服务
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim
WORKDIR /lab
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY tests tests
COPY sql sql
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

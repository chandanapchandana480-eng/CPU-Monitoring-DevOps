FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY cpu_monitor.py ./
COPY tests/ ./tests/

EXPOSE 8000
USER 10001:10001
CMD ["python", "cpu_monitor.py"]

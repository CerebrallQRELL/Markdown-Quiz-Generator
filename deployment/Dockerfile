FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends docker-cli openssl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY quiz_backend/ /app/quiz_backend/
COPY deployment/bootstrap_server.py /app/bootstrap_server.py
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "/app/bootstrap_server.py"]

FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
COPY serve_showcase.py .
USER 65534:65534
ENTRYPOINT ["python", "serve_showcase.py", "--bind", "0.0.0.0", "--port", "8472", "--gallery", "/gallery", "--control", "/control/index.html", "--control-key-file", "/secrets/control-key"]

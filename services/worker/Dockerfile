FROM python:3.15-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 API_URL=http://api:8000 SCENARIO=healthy
RUN useradd --create-home --shell /usr/sbin/nologin appuser
WORKDIR /app
COPY services/worker/app ./services/worker/app
RUN chown -R appuser:appuser /app
USER appuser
CMD ["sh", "-c", "python -m services.worker.app.runner --api \"$API_URL\" --scenario \"$SCENARIO\" --service demo --version v2 --stable v1"]

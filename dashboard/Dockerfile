FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
RUN groupadd --system appgroup && useradd --system --gid appgroup appuser
COPY dashboard/requirements.txt /app/dashboard/requirements.txt
RUN pip install --no-cache-dir -r /app/dashboard/requirements.txt
COPY dashboard/ /app/dashboard/
COPY services/api/app/ /app/services/api/app/
COPY services/worker/app/ /app/services/worker/app/
COPY .streamlit/ /app/.streamlit/
RUN chown -R appuser:appgroup /app
USER appuser
EXPOSE 8501
CMD ["streamlit", "run", "dashboard/app.py", "--server.port", "8501", "--server.address", "0.0.0.0", "--server.headless", "true"]

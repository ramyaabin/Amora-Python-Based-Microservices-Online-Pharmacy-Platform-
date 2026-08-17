FROM python:3.12-slim

WORKDIR /app

COPY services/notification_service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY shared /app/shared
COPY services/notification_service/app /app/app

ENV PYTHONPATH=/app
EXPOSE 8006

# The healthcheck API and the RabbitMQ consumer worker run as two
# processes in this single container for local-dev simplicity.
# In docker-compose we actually run them as two separate services/containers
# (see docker-compose.yml: notification_service + notification_worker)
# using this same image with different commands.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8006"]

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend
COPY frontend ./frontend
COPY .env.example ./.env.example

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.api:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]

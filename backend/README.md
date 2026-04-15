# Backend

FastAPI backend for the order intake MVP.

## What Is Implemented

- email intake endpoint
- `.eml` file upload endpoint
- web-form intake endpoint
- single SQLite processing queue
- background worker for queue processing
- order list and queue list endpoints
- operator dashboard page
- manager dashboard page
- OpenAI-based email parsing via `base URL`
- AI validation of extracted order data
- client clarification questions for incomplete orders
- stored message history for each order
- clarification send endpoint back to the source channel
- request and business-event logging
- `request_id` and `order_id` correlation in logs
- JSON log format support
- dedicated audit log for operator actions and CRM sync
- automated unittest suite for realistic orders and edge cases
- Docker deployment files in the project root

## Project Structure

- `main.py` - service entry point
- `app/api.py` - FastAPI application
- `app/routers` - HTTP routes
- `app/database` - SQLite setup and repository
- `app/services` - intake and parsing logic
- `app/models.py` - request and domain models

## AI Parsing

- prompts are isolated in `app/services/prompts.py`
- email extraction uses `OpenAI` with `OPENAI_BASE_URL`
- parsed data is validated before queue processing
- if required data is missing, the service generates clarification questions for the client

## Run

```bash
cd backend
pip install -r ..\requirements.txt
python main.py
```

## Telegram Bot

From the project root:

```powershell
.\run_bot.ps1
```

Supported commands:

- `/start`
- `/help`
- `/new`
- `/recent`
- `/status <id>`
- `/demo`
- `/cancel`

## Test

```powershell
cd ..
.\run_tests.ps1
```

## Main Routes

- `GET /health`
- `GET /`
- `GET /operator`
- `GET /operator/audit`
- `GET /manager`
- `POST /api/v1/intake/email`
- `POST /api/v1/intake/email-file`
- `POST /api/v1/intake/web-form`
- `GET /api/v1/orders`
- `GET /api/v1/orders/stats`
- `GET /api/v1/audit-logs`
  Supports: `order_id`, `actor_type`, `action`, `status`, `request_id`
- `GET /api/v1/orders/{order_id}/messages`
- `POST /api/v1/orders/{order_id}/send-clarification`
- `GET /api/v1/queue`

`GET /api/v1/orders` supports `search`, `status`, `source_channel`, `page`, `page_size`.

## Docker Deploy

From the project root:

```bash
docker compose up -d --build
```

The container exposes the backend on port `8000` and persists SQLite/log files in a Docker volume.

## Environment

Copy `../.env.example` to `../.env` and fill in:

```env
APP_HOST=127.0.0.1
APP_PORT=8000
DATABASE_PATH=backend/orders.db
OPENAI_API_KEY=your_openai_api_key
OPENAI_BASE_URL=https://api.proxyapi.ru/openai/v1
OPENAI_CHAT_MODEL=gpt-4.1-mini
WORKER_POLL_INTERVAL=2
CRM_PROVIDER=none
LOG_LEVEL=INFO
LOG_FORMAT=json
LOG_FILE_PATH=logs/backend.log
AUDIT_LOG_FILE_PATH=logs/audit.log
```

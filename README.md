# AI Order Intake MVP

Проект перестроен в удобную доменную структуру:

- `user` - пользовательские сценарии и роли
- `frontend` - будущий клиентский и операторский интерфейс
- `backend` - основной Python backend для приёма заказов
- `database` - схема SQLite и описание хранения

## Основной путь работы

Текущая рабочая реализация находится в `backend/`.

## Запуск backend

Самый простой вариант из корня проекта:

```powershell
.\setup_backend.ps1
.\run_backend.ps1
```

Для автотестов из корня:

```powershell
.\run_tests.ps1
```

## Запуск Telegram-бота

Из корня проекта:

```powershell
.\run_bot.ps1
```

Команды бота:

- `/start`
- `/help`
- `/new`
- `/recent`
- `/status <id>`
- `/demo`
- `/cancel`

Либо вручную из корня:

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
cd backend
python main.py
```

Либо вручную из `backend`:

```bash
cd backend
pip install -r ..\requirements.txt
python main.py
```

Перед запуском скопируйте `.env.example` в `.env` и заполните настройки OpenAI и SQLite.

## Что уже есть

- приём заказов из email
- загрузка `.eml` файла
- приём заказов из веб-формы
- Telegram-бот для пошагового создания заказа через `/new`
- демо-магазин на `/` и `/demo-shop` с корзиной и отправкой заказа
- генерация тестовых заказов через `POST /api/v1/demo-orders/seed`
- единая очередь обработки в SQLite
- фоновый worker обработки очереди
- список заказов и очередь через API
- HTML-форма в `frontend/order_form.html`
- операторская страница в `frontend/operator_dashboard.html`
- менеджерский dashboard в `frontend/manager_dashboard.html`
- AI-промпты для извлечения и уточнения данных
- валидация заказа и уточняющие вопросы клиенту
- история диалога по каждому заказу
- endpoint отправки уточнения обратно в канал
- прикладное логирование в консоль и файл `logs/backend.log`
- `request_id` / `order_id` correlation в логах
- JSON-логи для интеграции с ELK/Grafana
- отдельный audit-log в `logs/audit.log` для действий оператора и CRM sync
- просмотр `audit_logs` через API и в операторской панели
- фильтры аудита по `actor_type`, `action`, `status` и поиск по `request_id`
- отдельная страница аудита с пагинацией: `/operator/audit`
- dashboard менеджера с KPI, аналитикой, фильтрами и поиском: `/manager`
- автотесты `unittest` для HTTP flow и edge cases
- Dockerfile и `docker-compose.yml` для локального развёртывания

## Новые возможности менеджера

- фильтры заказов по `status` и `source_channel`
- текстовый поиск по `id`, клиенту, email, телефону и адресу
- пагинация списка заказов
- KPI по общему числу заказов, обработке и уточнениям
- аналитика по статусам и каналам через `GET /api/v1/orders/stats`

## Тестирование

- запуск тестов: `.\run_tests.ps1`
- покрыты сценарии с реалистичным web-order и email-order
- покрыт edge case: невалидное расширение для `.eml`
- покрыт edge case: пустое название товара
- покрыт edge case: отрицательное количество
- покрыт edge case: email с неизвестной charset

## Развёртывание

Подготовлен локальный deployment через Docker:

```bash
docker compose up -d --build
```

После старта сервис доступен на `http://127.0.0.1:8000`, демо-магазин открыт на `/`, health-check: `GET /health`.

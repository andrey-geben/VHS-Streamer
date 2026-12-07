# VHS-Streamer: интеграция с Viewer и Security

## Ключ доступа

В `config.yaml`:

```yaml
integration:
  api_key: "<длинный случайный ключ>"
```

Viewer передаёт его в заголовке `X-VHS-Key`. Если ключ не задан — интеграционные
маршруты отвечают `403` (безопасный по умолчанию режим).

## Эндпоинты

```http
GET /api/integration/events?since_ts=&until_ts=&camera_id=&limit=
GET /api/integration/snapshot/<camera_id>
```

- `limit` — не больше 500;
- ответ событий: `{"api_version": 1, "count": N, "events": [...]}`;
- снапшот — `image/jpeg`, кадр берётся из локального потока `__raw_<camera>`.

## Ротация ключа

1. Сгенерировать новый ключ: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
2. Записать в `integration.api_key`, перезапустить Streamer.
3. Обновить ключ в Viewer (**Настройки → Внутренний API и ключи**).
4. Старый ключ после этого отвечает `403`.

## Цепочка данных

```
Streamer -> Viewer (/api/integration/events, snapshot) -> Security (/api/integrations/viewer/events)
```

Security хранит события только от Viewer: аналитика, номера, снапшоты формируются в Viewer,
журнал и оперативные карточки — в Security.

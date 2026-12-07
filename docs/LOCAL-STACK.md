# Локальный стенд: Streamer (ARM) → Viewer → Security

Дата: 2026-12-07. Стенд поднят для проверки связки с боевым Streamer на AIE100.

Используются последние версии с диска D (исходники только для чтения, поэтому
развёрнуты копии в рабочей области):

- `VHS-Viewer-D` — Viewer 1.3.0 (с диска `D:\Проекты\VHS-Viewer`);
- `VHS-Security-D` — Security 1.2.2 (с диска `D:\Проекты\VHS-Security`).


## Компоненты и адреса

| Компонент | Адрес | Логин | Пароль |
|---|---|---|---|
| VHS-Streamer (ARM, AIE100) | `http://192.168.1.106:8100` | `admin` | `VhsServer!2026` |
| VHS-Viewer (локально) | `http://127.0.0.1:8200` | `admin` | `VhsViewerAdmin!2026` |
| VHS-Security (локально) | `http://127.0.0.1:8300` | `admin` | `VhsSecurity!2026` |

HLS Streamer: `http://192.168.1.106:8888/1_s1/index.m3u8`, WebRTC: `:8889/1_s1/`.

## Схема данных

```
Камера «Офис» (192.168.1.64)
        ↓ RTSP
Streamer AIE100  ──/api/integration/streams (X-VHS-Key)──▶  Viewer :8200
                                                                │
                                          /api/integration/state (X-VHS-Key)
                                                                ▼
                                                     Security :8300
                                          карта, зоны, мозаика, тревоги
```

Security не обращается к Streamer напрямую — только к Viewer.

## Ключи

- Streamer → Viewer: `integration.api_key` в `/opt/vhs-streamer/config.yaml`
  (43 символа), вводится в Viewer при настройке как `X-VHS-Key`.
- Viewer → Security: `integration.ingest_key` в `VHS-Viewer/viewer_config.yaml`;
  он же должен лежать в `VHS-Security/.env` как `VHS_SECURITY_INGEST_TOKEN`.

Ключи в документе не публикуются — только места хранения.

## Запуск

```powershell
# Viewer
cd VHS-Viewer
.\.venv\Scripts\python.exe viewer.py        # http://127.0.0.1:8200

# Security
cd VHS-Security
.\.venv\Scripts\python.exe app.py           # http://127.0.0.1:8300
```

Streamer на ARM запускается на устройстве (сейчас вручную; systemd выключен).

## Синхронизация Security с Viewer

Автоматически при открытии страниц не выполняется — нужно вызвать синхронизацию:

1. Войти в Security.
2. Взять `csrf-token` из `meta` на главной.
3. `POST /api/sync` с заголовком `X-CSRF-Token` и телом `{}`.

После синхронизации камеры попадают в БД, но на карте появляются только
с `placed=1`. Первую камеру поставили в центр (`x=50, y=50`).

## Известные особенности

- Viewer при первом запуске требует мастер `/setup` (адрес Streamer + ключ).
- Viewer хранит выбранные потоки в `viewer_config.yaml` (`streams`).
- Security хранит камеры в `data/vhs_security.db` (`cameras`).
- Аналитика Viewer (YOLO/ALPR) выключена: тяжёлые зависимости не ставились,
  в конфиге `analytics.enabled: true`, но камеры помечены `enabled=false`.
- Streamer на Python 3.6: WebAuthn недоступен, используется заглушка.

## Проверки, которые уже прошли

```
Streamer /api/integration/streams  → 200, камера «Офис», путь /1_s1
Viewer    /api/integration/state   → 200, камера «Офис» + WHEP URL
Security  POST /api/sync           → 200, cameras: 1
Security  /api/state               → floor.cameras: 1
```

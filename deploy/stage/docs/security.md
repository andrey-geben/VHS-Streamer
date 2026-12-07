# Защита VHS-Streamer в «грязном» интернете

## Что уже включено

| Уровень | Что сделано |
|---|---|
| Пароли | `security.users` в `config.yaml`, у `admin` и `viewer` свои пароли |
| Сессии | cookie `HttpOnly`, `SameSite=Lax`, случайный `secret_key` (64 hex) |
| Брутфорс | 10 неудачных входов с одного IP → блокировка на 15 минут (HTTP 429) |
| CSRF | POST с чужого `Origin`/`Referer` → 403; API защищён токенами |
| Заголовки | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `COOP` |
| Внутренние порты | RTSP 8554, HLS 8888, WebRTC 8889, API 9997, ONVIF 8081 — только `127.0.0.1` |
| Наружу | только веб-порт 8100 (и 443 при HTTPS через прокси) |
| Сопряжение ТВ | код принимается только с частных адресов; коды одноразовые, с TTL |
| Аудит | `logs/security.log`: успешные и неудачные входы, блокировки CSRF |

## Что сделать при публикации в интернет

1. **Домен и HTTPS.** Прямо 8100 в интернет не выставляйте. Поставьте Caddy:

```
tv.example.ru {
    reverse_proxy 127.0.0.1:8100
    encode gzip
}
```

Caddy сам получит сертификат Let's Encrypt.

2. **Firewall.** Разрешить снаружи только 80/443. Всё остальное — закрыто:

```powershell
New-NetFirewallRule -DisplayName "VHS web" -Direction Inbound -Protocol TCP -LocalPort 443 -Action Allow
New-NetFirewallRule -DisplayName "VHS http" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
```

3. **Cookie Secure.** За прокси включите в `app.py`:

```python
app.config["SESSION_COOKIE_SECURE"] = True
```

4. **Смените пароли** в `config.yaml` (не оставляйте те, что были при настройке) и перезапустите сервис.

5. **Обновления.** Держите `VHS-Streamer` и `MediaMTX` актуальными: `git pull`, перезапуск.

6. **Резервные копии.** `config.yaml`, `vhs.db`/`tv.db`, архив записей — на внешний носитель.

7. **Не публикуйте** `config.yaml`, `logs/`, `recordings/` через веб-сервер.

## Ограничения

- Пароли в `config.yaml` хранятся открытым текстом. Для эксплуатации в интернете это приемлемо только если файл недоступен снаружи и диск зашифрован.
- TOTP/2FA пока нет — следующим шагом можно добавить.

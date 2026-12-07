# -*- coding: utf-8 -*-
"""Сборка руководства пользователя VHS-Streamer (DOCX)."""
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ACCENT = RGBColor(0x1F, 0x6F, 0x8B)
MUTED = RGBColor(0x55, 0x66, 0x70)
CODE_BG = "F2F5F7"


def shade(cell, color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tc_pr.append(shd)


def add_page_number(paragraph):
    run = paragraph.add_run()
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    run._r.addnext(fld)


def code(doc, text):
    for line in text.strip("\n").split("\n"):
        p = doc.add_paragraph(style="CodeBlock")
        p.add_run(line if line else " ")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def bullets(doc, items):
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def steps(doc, items):
    for index, item in enumerate(items, start=1):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.left_indent = Cm(0.8)
        paragraph.paragraph_format.first_line_indent = Cm(-0.8)
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.add_run("%d.\t%s" % (index, item))




SHOTS = Path(__file__).resolve().parent / "screenshots"


def figure(doc, name, caption, width_cm=16.0):
    path = SHOTS / name
    if not path.exists():
        return
    doc.add_picture(str(path), width=Cm(width_cm))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    note = doc.add_paragraph()
    note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = note.add_run(caption)
    run.italic = True
    run.font.size = Pt(8.5)
    run.font.color.rgb = MUTED
    note.paragraph_format.space_after = Pt(10)


def table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for index, header in enumerate(headers):
        cell = t.rows[0].cells[index]
        cell.text = ""
        run = cell.paragraphs[0].add_run(header)
        run.bold = True
        run.font.size = Pt(9.5)
        shade(cell, "DCE9EF")
    for row in rows:
        cells = t.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = ""
            run = cells[index].paragraphs[0].add_run(str(value))
            run.font.size = Pt(9.5)
    for row in t.rows:
        tr_pr = row._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)
    if widths:
        for row in t.rows:
            for index, width in enumerate(widths):
                row.cells[index].width = Cm(width)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


doc = Document()

# ---------- базовые стили ----------
normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(10.5)
normal.paragraph_format.space_after = Pt(4)
normal.paragraph_format.line_spacing = 1.15

for name, size in (("Heading 1", 17), ("Heading 2", 13.5), ("Heading 3", 11.5)):
    style = doc.styles[name]
    style.font.name = "Calibri"
    style.font.size = Pt(size)
    style.font.color.rgb = ACCENT
    style.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 10)
    style.paragraph_format.space_after = Pt(5)

code_style = doc.styles.add_style("CodeBlock", 1)
code_style.font.name = "Courier New"
code_style.font.size = Pt(8.5)
code_style.paragraph_format.space_after = Pt(1)
code_style.paragraph_format.line_spacing = 1.0
code_style.paragraph_format.left_indent = Cm(0.4)
code_style.paragraph_format.paragraph_format = None if False else code_style.paragraph_format

section = doc.sections[0]
section.top_margin = Cm(2.2)
section.bottom_margin = Cm(2.0)
section.left_margin = Cm(2.4)
section.right_margin = Cm(2.0)

# ---------- титул ----------
title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
title.paragraph_format.space_before = Pt(120)
run = title.add_run("VHS-Streamer")
run.font.size = Pt(40)
run.font.bold = True
run.font.color.rgb = ACCENT

sub = doc.add_paragraph()
sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = sub.add_run("Руководство пользователя")
run.font.size = Pt(20)
run.font.color.rgb = MUTED

sub2 = doc.add_paragraph()
sub2.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = sub2.add_run("Установка, настройка, эксплуатация\nПолная редакция и редакция для ARM (AIE100 / NVIDIA Jetson)")
run.font.size = Pt(12)
run.font.color.rgb = MUTED

doc.add_paragraph()
meta = doc.add_paragraph()
meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = meta.add_run("Редакция документа: 1.0 · 2026\n© 2026 Andrew Geben")
run.font.size = Pt(10)
run.font.color.rgb = MUTED

doc.add_page_break()

# ---------- содержание ----------
doc.add_heading("Содержание", level=1)
contents = [
    "1. Общее описание и редакции",
    "2. Требования",
    "3. Установка полной редакции (Windows)",
    "4. Установка полной редакции (Linux)",
    "5. Установка редакции ARM (AIE100 / Jetson)",
    "6. Первый вход и безопасность",
    "7. Добавление камер и дублей потоков",
    "8. Сеть и порты",
    "9. ТВ-портал и приставки VHS-TV",
    "10. PTZ: пресеты, круиз, возврат домой",
    "11. Страница приветствия",
    "12. Диагностика и обновления",
    "13. Интеграция с VHS-Viewer и VHS-Security",
    "14. Резервное копирование",
    "15. Типовые неисправности",
    "Приложение А. Ключи config.yaml",
    "Приложение Б. Чек-лист ввода в эксплуатацию",
]
for line in contents:
    p = doc.add_paragraph(line)
    p.paragraph_format.space_after = Pt(2)

doc.add_page_break()

# ---------- 1 ----------
doc.add_heading("1. Общее описание и редакции", level=1)
doc.add_paragraph(
    "VHS-Streamer — сервер видеонаблюдения: принимает потоки с IP-камер, "
    "перекодирует их в дубли, раздаёт по RTSP/HLS/WebRTC, ведёт запись, "
    "управляет PTZ и выдаёт профили телевизионным приставкам VHS-TV."
)
doc.add_paragraph(
    "Продукт поставляется в двух редакциях. Они используют один код, но "
    "различаются платформой и набором поддерживаемых источников видео."
)
table(
    doc,
    ["Возможность", "Полная редакция", "Редакция ARM (AIE100 / Jetson)"],
    [
        ["Платформа", "Windows 10/11 x64, Linux x86_64", "ARM64 (aarch64), Ubuntu из JetPack"],
        ["IP-камеры (RTSP/ONVIF)", "Да", "Да"],
        ["Поиск ONVIF / SADP / SSDP", "Да", "Да"],
        ["Дубли потоков, HLS, WebRTC", "Да", "Да"],
        ["ТВ-портал и VHS-TV", "Да", "Да"],
        ["PTZ, круиз, автовозврат", "Да", "Да"],
        ["Аналоговые камеры (USB, карты захвата, DirectShow/V4L2)", "Да", "Нет"],
        ["Сборка .exe без Python", "Да", "Нет (только из исходников)"],
    ],
    widths=[6.2, 5.0, 5.4],
)
doc.add_paragraph(
    "Ключевое отличие редакции ARM: в ней отсутствует поддержка аналоговых "
    "источников. Подключаются только сетевые камеры — RTSP-поток или камера, "
    "найденная по ONVIF/SADP. Это осознанное ограничение: у AIE100 нет "
    "видеовхода, а USB-камеры на безвентиляторном edge-устройстве не "
    "предусмотрены сценарием эксплуатации."
)

doc.add_heading("1.1. Как устроена система", level=2)
bullets(doc, [
    "Камера отдаёт RTSP-поток; сервер забирает его один раз (loopback-поток MediaMTX).",
    "Из исходного потока формируются дубли с нужным кодеком, разрешением и звуком.",
    "Клиенты (браузер, ТВ, NVR) получают дубли, а не камеру напрямую.",
    "Веб-интерфейс и API работают на порту 8100; RTSP — 8554; HLS — 8888; WebRTC — 8889.",
])

# ---------- 2 ----------
doc.add_heading("2. Требования", level=1)
doc.add_heading("2.1. Полная редакция", level=2)
bullets(doc, [
    "Windows 10/11 x64 или Linux (Ubuntu 22.04+);",
    "Python 3.12+ — при установке из исходников;",
    "FFmpeg и MediaMTX — скачиваются автоматически при первом запуске;",
    "PowerShell — для панели мониторинга GPU на Windows;",
    "для аппаратного транскодирования — драйверы Intel/NVIDIA/AMD;",
    "свободный порт 8100 и доступ в локальную сеть до камер.",
])
doc.add_heading("2.2. Редакция ARM (AIE100)", level=2)
bullets(doc, [
    "Axiomtek AIE100 (Orin Nano / Orin NX / Xavier NX / TX2 NX) или аналог на NVIDIA Jetson;",
    "Ubuntu из состава JetPack; для TX2 NX — JetPack 4.6, Ubuntu 18.04, Python 3.6;",
    "Python 3.6+ (установщик сам создаёт совместимое окружение для старых версий);",
    "системные пакеты ffmpeg, python3-opencv, библиотеки OpenCV — ставит установщик;",
    "MediaMTX для arm64 скачивается автоматически.",
])
doc.add_paragraph(
    "Проверка платформы перед установкой ARM:"
)
code(doc, """
uname -m                    # должно быть aarch64
cat /etc/nv_tegra_release   # версия L4T / JetPack
python3 --version           # 3.6 на TX2 NX, 3.10+ на Orin
""")

# ---------- 3 ----------
doc.add_heading("3. Установка полной редакции (Windows)", level=1)
steps(doc, [
    "Скопируйте проект на компьютер: git clone https://github.com/andrey-geben/VHS-Streamer.git",
    "Откройте папку проекта и запустите install.bat.",
    "Дождитесь завершения: скрипт создаст .venv, поставит зависимости и скопирует config.example.yaml в config.yaml.",
    "Откройте config.yaml и задайте server.secret_key, пользователей и security.api_token.",
    "Запустите start.bat.",
    "Откройте http://localhost:8100 — при первом входе откроется мастер /setup: задайте логин, пароль и ключ интеграции.",
])
doc.add_paragraph("Установка из исходников вручную (если install.bat не подходит):")
code(doc, """
python -m venv .venv
.\\.venv\\Scripts\\python -m pip install -r requirements.txt
copy config.example.yaml config.yaml
.\\.venv\\Scripts\\python app.py
""")
doc.add_heading("3.1. Развёртывание готовой сборки .exe", level=2)
bullets(doc, [
    "Распакуйте архив с VHS-Streamer.exe в отдельную папку.",
    "Запустите start.bat — он поднимет сервер и откроет браузер.",
    "Папки bin/, logs/, config.yaml и базы данных создаются рядом с .exe.",
    "Для автозапуска используйте NSSM или Планировщик заданий Windows.",
])

# ---------- 4 ----------
doc.add_heading("4. Установка полной редакции (Linux)", level=1)
code(doc, """
git clone https://github.com/andrey-geben/VHS-Streamer.git
cd VHS-Streamer
chmod +x install.sh start.sh
./install.sh
./start.sh
""")
bullets(doc, [
    "Установщик создаёт .venv, ставит зависимости и готовит bin/ с MediaMTX.",
    "Сервер слушает 0.0.0.0:8100; при необходимости включите systemd-службу.",
    "Для автозапуска: создайте unit vhs-streamer с WorkingDirectory=<папка проекта> и ExecStart=<папка>/.venv/bin/python app.py.",
])

# ---------- 5 ----------
doc.add_heading("5. Установка редакции ARM (AIE100 / Jetson)", level=1)
doc.add_paragraph(
    "На ARM Windows-сборка не запускается. Установка выполняется из исходников "
    "установщиком install_jetson.sh, который учитывает версию Python и "
    "особенности JetPack."
)
steps(doc, [
    "Скопируйте папку проекта на устройство (scp, флешка или git clone).",
    "Перейдите в папку проекта и сделайте установщик исполняемым: chmod +x install_jetson.sh.",
    "Запустите ./install_jetson.sh — без автозапуска; или ./install_jetson.sh --service — с systemd-службой.",
    "Установщик проверит aarch64 и Python, при необходимости создаст runtime/py36 и понизит синтаксис.",
    "Он поставит ffmpeg и python3-opencv, создаст .venv с доступом к системному OpenCV.",
    "Скачает MediaMTX для arm64 в bin/ и подготовит config.yaml.",
    "Запустите ./start.sh или sudo systemctl start vhs-streamer.",
])
code(doc, """
# проверка после установки
systemctl status vhs-streamer --no-pager
curl -I http://127.0.0.1:8100/
curl -I http://127.0.0.1:8888/1_s1/index.m3u8
""")
doc.add_heading("5.1. Особенности ARM-редакции", level=2)
bullets(doc, [
    "Аналоговые камеры не поддерживаются: в интерфейсе нет поиска USB-устройств и карт захвата.",
    "Источники — только RTSP-адрес или камера, найденная по ONVIF/SADP.",
    "Для TX2 NX (Python 3.6) установщик создаёт отдельное окружение; обновление — удалить runtime/py36 и запустить установщик снова.",
    "Транскодирование на Jetson идёт программно; для нескольких камер выбирайте разрешение дубля 960×540 и 12 кадров/с.",
    "Порты открываются только при установке с флагом --open-ports; проверяйте ufw.",
])

# ---------- 6 ----------
doc.add_heading("6. Первый вход и безопасность", level=1)
steps(doc, [
    "Откройте http://<IP-сервера>:8100 и пройдите мастер /setup: логин, пароль, ключ интеграции.",
    "Войдите под администратором.",
    "Откройте /settings/password и смените пароль, если он был выдан временно.",
    "Включите двухфакторную аутентификацию: /settings/2fa — TOTP (приложение-аутентификатор).",
    "При необходимости добавьте аппаратный ключ: /settings/webauthn.",
    "Проверьте, что logs/security.log создаётся и доступен только администратору.",
])
table(
    doc,
    ["Роль", "Права"],
    [
        ["admin", "Настройки, камеры, TV-портал, безопасность, обновления, архив"],
        ["viewer", "Мозаика оператора, PTZ (если разрешено), просмотр"],
    ],
    widths=[3.5, 12.5],
)
doc.add_paragraph(
    "Не-администратор с главной страницы автоматически попадает в мозаику "
    "оператора /operator: настройки и служебные страницы ему недоступны."
)
figure(doc, "04-password.png", "Рис. 1. Смена пароля и управление двухфакторной аутентификацией")

# ---------- 7 ----------
doc.add_heading("7. Добавление камер и дублей потоков", level=1)
figure(doc, "02-mosaic-admin.png", "Рис. 2. Мозаика администратора: камеры, архив, системные панели")

doc.add_heading("7.1. Поиск камер", level=2)
steps(doc, [
    "Откройте /settings → «Найти камеры (ONVIF + SADP)».",
    "При необходимости включите дополнительные методы: SSDP/UPnP, Dahua broadcast, ISAPI-проба.",
    "Выберите камеру из списка — форма новой камеры заполнится IP, портом и RTSP-адресом.",
    "Укажите логин и пароль камеры, сохраните.",
])
figure(doc, "09-settings.png", "Рис. 3. Настройки: камеры, потоки, архив, безопасность")

doc.add_heading("7.2. Добавление вручную", level=2)
steps(doc, [
    "Откройте /settings → «Добавить камеру».",
    "Введите название, RTSP-адрес вида rtsp://user:pass@IP:554/Streaming/Channels/101.",
    "Сохраните и проверьте превью.",
])
doc.add_paragraph("В полной редакции доступны аналоговые источники:")
bullets(doc, [
    "USB-камера или карта захвата — кнопка «Найти локальные устройства» (DirectShow на Windows, V4L2 на Linux);",
    "после выбора устройства форма заполняется автоматически;",
    "в редакции ARM этот раздел отсутствует.",
])
doc.add_heading("7.3. Дубли потоков", level=2)
steps(doc, [
    "Откройте /settings → «Потоки» → «Добавить поток».",
    "Выберите камеру-источник.",
    "Задайте путь (например 1_s1), разрешение, кадры/с, звук.",
    "Сохраните — MediaMTX получит новый путь, а ТВ и браузер увидят дубль.",
])
doc.add_paragraph(
    "Не включайте копирование (copy) вместе с перекодированием: для ТВ нужен "
    "H.264-дубль. Если поток пропал, проверьте /streams/diagnostics."
)

# ---------- 8 ----------
doc.add_heading("8. Сеть и порты", level=1)
table(
    doc,
    ["Порт", "Протокол", "Назначение", "Доступ"],
    [
        ["8100", "HTTP", "Веб-интерфейс и API", "LAN"],
        ["8443", "HTTPS", "Веб-интерфейс по HTTPS (самоподписанный)", "LAN"],
        ["8081", "HTTP", "ONVIF-прокси для NVR", "LAN"],
        ["8554", "RTSP", "Раздача дублей", "LAN"],
        ["8888", "HTTP", "HLS для ТВ и браузера", "LAN"],
        ["8889", "HTTP/WHEP + UDP 8189", "WebRTC для мозаики оператора", "LAN"],
        ["9997", "HTTP", "API MediaMTX", "только 127.0.0.1"],
    ],
    widths=[2.6, 4.0, 7.5, 4.0],
)
doc.add_paragraph(
    "Режим развёртывания задаётся в config.yaml: server.mode = lan (только "
    "локальная сеть) или internet (доступ извне, обязателен HTTPS и сильные пароли)."
)

# ---------- 9 ----------
doc.add_heading("9. ТВ-портал и приставки VHS-TV", level=1)
doc.add_heading("9.1. Подготовка структуры", level=2)
figure(doc, "03-tv-admin.png", "Рис. 4. ТВ-портал: справочник уровней и групп")
steps(doc, [
    "Откройте /tv → «Справочник: уровни и группы».",
    "Задайте число этажей и секций и нажмите «Сгенерировать уровни».",
    "Проверьте, что группы появились в разделе «Группы ТВ (уровень 2)».",
])
doc.add_heading("9.2. Видимость камер", level=2)
table(
    doc,
    ["Уровень", "Кому видно", "Пример"],
    [
        ["1 — объект", "всем приставкам", "вход, общий холл, парковка"],
        ["2 — уровень", "приставкам своего этажа/крыла", "лифтовой холл 4 этажа"],
        ["3 — группа", "только своей группе", "глазок у двери секции B"],
    ],
    widths=[3.4, 6.0, 6.6],
)
doc.add_paragraph(
    "Область видимости задаётся в карточке камеры или массово в блоке "
    "«Массовое назначение видимости». Для переноса мышью используйте блок "
    "«Группировка перетаскиванием»: камеру перетаскивают в группу; если она "
    "ограничена уровнем 3, сервер попросит подтверждение."
)
figure(doc, "08-tv-cameras.png", "Рис. 5. Карточка камеры: уровень, группа, домашний пресет и круиз")

doc.add_heading("9.3. Код доступа для телевизора", level=2)
steps(doc, [
    "Откройте /tv → «Коды доступа».",
    "Укажите уровень, группу, лимит приставок и срок действия.",
    "Нажмите «Создать код» и передайте код жителю.",
    "На телевизоре установите VHS-TV, введите код — привязка произойдёт один раз.",
])
doc.add_paragraph(
    "Отозванные коды и отозванные приставки удаляются автоматически; "
    "просроченные неиспользованные коды и приставки без связи 90 дней — тоже."
)
doc.add_heading("9.4. Установка приложения VHS-TV", level=2)
steps(doc, [
    "Скачайте APK из релиза GitHub или с сервера: http://<IP>:8100/tv/download.",
    "На телевизоре разрешите установку из неизвестного источника.",
    "Установите APK и запустите приложение.",
    "Введите код доступа; сервер и профиль определятся автоматически.",
])
doc.add_paragraph(
    "Приложение проверяет обновление до входа в мозаику и умеет обновлять "
    "себя с сервера с проверкой SHA-256. APK подписан постоянным ключом: "
    "если ранее была установлена debug-сборка, её нужно один раз удалить."
)

# ---------- 10 ----------
doc.add_heading("10. PTZ: пресеты, круиз, возврат домой", level=1)
steps(doc, [
    "Откройте /operator и нажмите на плитку камеры — откроется окно с WebRTC и панелью PTZ.",
    "Стрелки работают по удержанию: камера едет, пока кнопка нажата.",
    "Наведите камеру в нужную точку и нажмите «Сохранить пресет», задайте номер и название.",
    "Укажите домашний пресет в /tv → карточка камеры → «Домашний пресет».",
    "Пресеты для круиза перечислите через запятую и задайте паузу между ними.",
    "Кнопка «Круиз» запускает обход, «Стоп» останавливает и возвращает камеру домой.",
])
doc.add_paragraph(
    "Автовозврат: если движения нет 10 секунд, сервер сам отправляет камеру "
    "в домашний пресет. Настройки — ptz_auto_home в config.yaml "
    "(enabled, idle_seconds, preset)."
)

# ---------- 11 ----------
figure(doc, "07-operator-ptz.png", "Рис. 6. Модальное окно WebRTC с панелью PTZ: стрелки, зум, пресеты, круиз")

doc.add_heading("11. Страница приветствия", level=1)
steps(doc, [
    "Откройте /welcome под администратором.",
    "Внизу страницы заполните название объекта, подпись, описание и список возможностей.",
    "Сохраните — данные попадут в config.yaml, блок welcome.",
    "Жители видят страницу без входа; кнопка входа доступна отдельно.",
])
doc.add_paragraph(
    "У полей настроек есть кнопки «?» — они открывают подсказку с описанием "
    "конкретного параметра."
)

# ---------- 12 ----------
figure(doc, "01-welcome.png", "Рис. 7. Страница приветствия для жителей")

doc.add_heading("12. Диагностика и обновления", level=1)
bullets(doc, [
    "Состояние потоков: /streams/diagnostics — пути MediaMTX, читатели, байты, источники камер.",
    "ZIP-отчёт для поддержки: /settings → «Диагностика».",
    "Обновление сервера: /system/updates; при ручном обновлении сохраните config.yaml и базы.",
    "Логи: logs/vhs-streamer.log (сервер), logs/security.log (доступ и безопасность).",
    "Проверка HLS вручную: http://<IP>:8888/<path>/index.m3u8 должен отдавать 200.",
])

# ---------- 13 ----------
figure(doc, "05-diagnostics.png", "Рис. 8. Диагностика потоков: пути MediaMTX, читатели, источники")

doc.add_heading("13. Интеграция с VHS-Viewer и VHS-Security", level=1)
doc.add_paragraph(
    "Streamer — источник видео и первичных событий. Аналитика, номера и "
    "снапшоты формируются в VHS-Viewer; оперативный журнал — в VHS-Security."
)
steps(doc, [
    "В config.yaml задайте integration.api_key — длинную случайную строку.",
    "Передайте ключ в Viewer (заголовок X-VHS-Key).",
    "Убедитесь, что Viewer получает события: GET /api/integration/events.",
    "Для кадров используйте GET /api/integration/snapshot/<camera_id>.",
    "Viewer отправляет данные в Security: POST /api/integrations/viewer/events.",
])
table(
    doc,
    ["Эндпоинт", "Назначение"],
    [
        ["GET /api/integration/events", "События: since_ts, until_ts, camera_id, limit (до 500)"],
        ["GET /api/integration/snapshot/<id>", "Кадр JPEG с камеры"],
    ],
    widths=[7.5, 8.5],
)
doc.add_paragraph(
    "Если ключ не задан, интеграционные маршруты отвечают 403 (безопасный "
    "режим по умолчанию). Ротация: новый ключ в конфиг → перезапуск → "
    "обновление ключа в Viewer."
)

# ---------- 14 ----------
doc.add_heading("14. Резервное копирование", level=1)
doc.add_paragraph("Достаточно сохранить файлы данных, не трогая код:")
table(
    doc,
    ["Файл / папка", "Что содержит"],
    [
        ["config.yaml", "Камеры, потоки, пользователи, интеграция, welcome"],
        ["tv.db", "Коды доступа, приставки, группы, справочник"],
        ["twofa.db", "Секреты TOTP"],
        ["webauthn.db", "Аппаратные ключи"],
        ["logs/", "Журналы сервера и безопасности"],
    ],
    widths=[4.5, 11.5],
)
doc.add_paragraph(
    "Порядок восстановления: остановить сервер, вернуть файлы, запустить. "
    "Миграции базы выполняются автоматически при старте."
)

# ---------- 15 ----------
doc.add_heading("15. Типовые неисправности", level=1)
table(
    doc,
    ["Симптом", "Причина", "Решение"],
    [
        ["Телевизор показывает «нет потока»", "дубль не создан или path не готов",
         "проверить /streams/diagnostics и /settings → Потоки"],
        ["Видео замирает на ТВ", "плеер ушёл от края эфира",
         "приложение 0.1.12+ само перезапускает поток; проверить HLS 8888"],
        ["PTZ не двигается", "нет ONVIF-профиля или прав", "проверить порт ONVIF (часто 8899) и пользователя"],
        ["Камера в мозаике, но не видна ТВ", "уровень/группа не совпадают",
         "проверить область видимости в /tv"],
        ["Ошибка 403 в интеграции", "не задан или неверен X-VHS-Key", "задать integration.api_key и ключ в Viewer"],
        ["Порт 8888 недоступен", "MediaMTX слушает только localhost", "hlsAddress: :8888 и перезапуск"],
        ["После обновления старая вёрстка", "кэш браузера/service worker", "Ctrl+Shift+R или очистить данные сайта"],
    ],
    widths=[5.5, 5.5, 6.0],
)

# ---------- Приложение А ----------
doc.add_page_break()
doc.add_heading("Приложение А. Ключи config.yaml", level=1)
code(doc, """
server:
  host: 0.0.0.0
  port: 8100
  secret_key: "<длинная случайная строка>"
  mode: lan                 # lan | internet

security:
  users:
    - {username: admin, password: "<пароль>", role: admin}
    - {username: viewer, password: "<пароль>", role: viewer, ptz: true}
  api_token: "<токен>"

cameras:
  - id: "1"
    name: "4 этаж"
    source: "rtsp://user:pass@192.168.1.87/Streaming/Channels/101"
    floor: 4
    scope: 2                # 1 объект | 2 уровень | 3 группа
    level3: ""              # группа для scope: 3
    shared: false
    ptz: {enabled: true, ip: 192.168.1.87, port: 8899, user: user, password: pass}
    ptz_home_preset: "1"
    ptz_auto_home: {enabled: true, idle_seconds: 10, preset: "1"}
    ptz_cruise: {enabled: true, presets: ["1"], dwell_seconds: 20}

streams:
  - id: "1"
    camera_id: "1"
    path: "1_s1"
    codec: libx264
    scale: "960:540"
    fps: 12
    audio: true
    copy: false
    enabled: true

hierarchy:
  level2: [{value: "4", label: "4 этаж"}]
  level3: [{value: "B", label: "Секция B", level2: "4"}]

integration:
  api_key: "<ключ для Viewer>"

welcome:
  object_name: "ТСЖ «На садовой», ул. Садовая, 52"
  object_note: "Нижний Тагил · 1 подъезд · 14 этажей · 97 квартир"
""")

doc.add_heading("Приложение Б. Чек-лист ввода в эксплуатацию", level=1)
checklist = [
    "Пароль администратора изменён, 2FA включена.",
    "server.secret_key и security.api_token заменены на случайные.",
    "Все камеры добавлены, дубли созданы, HLS отдаёт 200.",
    "Справочник уровней сгенерирован, камеры распределены по видимости.",
    "Коды доступа выданы, приставки подключены и обновлены до актуальной версии.",
    "PTZ: домашний пресет сохранён, круиз проверен, автовозврат срабатывает.",
    "Страница приветствия заполнена.",
    "integration.api_key передан в Viewer, события и снапшоты приходят.",
    "Настроено резервное копирование config.yaml и баз данных.",
    "Проверены журналы logs/ и свободное место на диске.",
]
for item in checklist:
    doc.add_paragraph("☐  " + item)


doc.add_page_break()
doc.add_heading("Приложение В. Рекомендации по оборудованию", level=1)
doc.add_paragraph(
    "Ниже — ориентировочные требования к серверу для типовых сценариев. "
    "Расчёт предполагает: дубли потоков 960×540 при 12 кадрах/с, включённое "
    "детектирование движения (OpenCV), веб-интерфейс и раздачу HLS/WebRTC. "
    "Запас 20–30% уже учтён; точные цифры уточняются замером на конкретных камерах."
)
doc.add_heading("В.1. Сводная таблица", level=2)
table(
    doc,
    ["Сценарий", "Камер", "CPU (ядра)", "RAM", "Системный диск", "Сеть", "Интерфейсы захвата"],
    [
        ["8 аналоговых + 4 IP", "12", "4", "8 ГБ", "SSD 120 ГБ", "1 Гбит/с", "карта захвата 8 каналов"],
        ["16 аналоговых + 4 IP", "20", "6", "16 ГБ", "SSD 256 ГБ", "1 Гбит/с", "2 × 8 каналов"],
        ["32 аналоговых + 4 IP", "36", "8", "32 ГБ", "SSD 512 ГБ", "2 × 1 Гбит/с", "2 × 16 каналов"],
        ["10 IP", "10", "4–6", "8 ГБ", "SSD 120 ГБ", "1 Гбит/с", "не требуются"],
        ["15 IP", "15", "6–8", "16 ГБ", "SSD 256 ГБ", "1 Гбит/с", "не требуются"],
    ],
    widths=[4.6, 2.0, 2.6, 2.2, 3.2, 2.6, 4.0],
)
doc.add_paragraph(
    "Требования указаны для полной редакции (Windows/Linux x86_64). "
    "Для редакции ARM (AIE100 / Jetson) аналоговые сценарии не применяются."
)

doc.add_heading("В.2. Формула нагрузки на IP-камеру", level=2)
doc.add_paragraph(
    "Каждая IP-камера добавляет нагрузку на перекодирование дубля, "
    "детектирование движения и сетевой обмен. Практические значения:"
)
table(
    doc,
    ["Режим", "CPU на камеру", "Прирост к 8-ядерному серверу", "RAM на камеру"],
    [
        ["Дубль с перекодированием (H.264, 960×540@12)", "0,20–0,25 ядра", "3–4 %", "0,35–0,45 ГБ"],
        ["Дубль без перекодирования (copy)", "0,03–0,05 ядра", "≈1 %", "0,10–0,15 ГБ"],
        ["Аналоговый канал (карта захвата)", "0,08–0,12 ядра", "1–1,5 %", "0,10–0,15 ГБ"],
    ],
    widths=[7.6, 3.2, 4.4, 3.2],
)
doc.add_paragraph(
    "Базовый сервер без камер занимает около 2 ядер и 4 ГБ RAM "
    "(веб-интерфейс, MediaMTX, БД событий). Итог: "
    "CPU ≈ 2 + 0,25 × N(IP с перекодированием) + 0,1 × N(аналог), "
    "RAM ≈ 4 + 0,4 × N(IP) + 0,15 × N(аналог) ГБ."
)

doc.add_heading("В.3. Архив и диски", level=2)
doc.add_paragraph(
    "Архив пишется на отдельный носитель, системный SSD под него не используется. "
    "Оценка объёма: 1 Мбит/с ≈ 10,8 ГБ в сутки на камеру. "
    "Формула: объём = битрейт (Мбит/с) × 10,8 × N камер × срок хранения (дней)."
)
table(
    doc,
    ["Сценарий", "2 Мбит/с, 30 дней", "4 Мбит/с, 30 дней"],
    [
        ["12 камер", "≈ 7,8 ТБ", "≈ 15,6 ТБ"],
        ["20 камер", "≈ 13 ТБ", "≈ 26 ТБ"],
        ["36 камер", "≈ 23,3 ТБ", "≈ 46,7 ТБ"],
    ],
    widths=[5.0, 5.5, 5.5],
)
doc.add_paragraph(
    "Рекомендуется диск с запасом 30% и включённой циклической записью: "
    "при заполнении старое перезаписывается автоматически."
)

doc.add_heading("В.4. Редакция ARM (AIE100 / Jetson)", level=2)
doc.add_paragraph(
    "Аналоговые камеры не поддерживаются, сценарии 1–3 к ARM не относятся. "
    "Ориентировочная ёмкость по IP-камерам при дубле 960×540@12:"
)
table(
    doc,
    ["Платформа", "IP-камер (с перекодированием)", "RAM", "Примечание"],
    [
        ["AIE100-T2NX (TX2 NX, JetPack 4.6)", "до 4", "8 ГБ", "программное кодирование, Python 3.6"],
        ["AIE100-ONA/ONX (Orin Nano/NX)", "до 6–8", "8–16 ГБ", "запас по CPU меньше, чем на x86"],
    ],
    widths=[6.0, 5.0, 2.6, 5.0],
)
doc.add_paragraph(
    "Для ARM-редакции предпочтительны камеры с уже готовым H.264-потоком "
    "нужного разрешения: тогда дубль можно отдавать копией (copy) без "
    "перекодирования, и ёмкость сервера вырастает в 2–3 раза."
)

# ---------- колонтитулы ----------
footer = section.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = footer.add_run("VHS-Streamer · Руководство пользователя · 2026 · стр. ")
run.font.size = Pt(8)
run.font.color.rgb = MUTED
add_page_number(footer)

output = r"C:\Users\user\Documents\deepseek-harness\default-workspace\VHS-Streamer\docs\VHS-Streamer-User-Guide.docx"
doc.save(output)
print("saved:", output)

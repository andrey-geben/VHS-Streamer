"""
Управление MediaMTX: запуск процесса, добавление/удаление потоков
через HTTP API, чтение статуса, генерация FFmpeg-команд.
"""
import platform
import subprocess
import threading
import time
import logging
from pathlib import Path

import requests

import bootstrap
from typing import List, Optional, Set, Union

logger = logging.getLogger(__name__)

IS_WINDOWS = platform.system() == "Windows"
IS_LINUX = platform.system() == "Linux"

MEDIAMTX_API = "http://127.0.0.1:9997"
RTSP_PORT = 8554

FFMPEG_BIN_NAME = "ffmpeg.exe" if IS_WINDOWS else "ffmpeg"
FFMPEG_PATH = str(bootstrap.get_path(FFMPEG_BIN_NAME)).replace("\\", "/")


# ----------------------------------------------------------------------
# Генераторы команд
# ----------------------------------------------------------------------
def _quote(s: str) -> str:
    s = str(s)
    if " " in s and not (s.startswith('"') and s.endswith('"')):
        return f'"{s}"'
    return s


def build_ip_passthrough_no_audio_cmd(camera, path_name: str) -> str:
    """
    FFmpeg-команда для IP-камеры с выключенным аудио.
    Видео копируется без перекодирования (-c:v copy),
    аудио отключается (-an). Нагрузка на CPU — почти нулевая.

    path_name — имя пути MediaMTX (например "__raw_cam1").
    Подставляется в URL явно: на Windows cmd.exe не разворачивает
    $MTX_PATH, и FFmpeg публиковал бы в буквальный "$MTX_PATH",
    получая 404 от MediaMTX.
    """
    input_args = f"-rtsp_transport tcp -i {_quote(camera.source)}"
    rtsp_out = (
        f"-f rtsp -rtsp_transport tcp "
        f"-pkt_size 800 "
        f"-muxdelay 0 -muxpreload 0 "
        f"rtsp://127.0.0.1:{RTSP_PORT}/{path_name}"
    )
    return (
        f'"{FFMPEG_PATH}" -nostdin -loglevel warning '
        f"{input_args} "
        f"-c:v copy -an "
        f"{rtsp_out}"
    )


def build_raw_publisher_cmd(camera, path_name: str) -> str:
    """
    FFmpeg-команда для чтения физической камеры и публикации в raw-путь.

    path_name — имя пути MediaMTX (например "__raw_analog_1").
    Подставляется в URL явно (Windows cmd.exe не разворачивает $MTX_PATH).
    """
    # --- Вход ---
    if camera.type == "analog":
        if IS_LINUX:
            try:
                idx = int(camera.source)
                input_args = f"-f v4l2 -i /dev/video{idx}"
            except (TypeError, ValueError):
                input_args = f"-f v4l2 -i {camera.source}"
        else:
            name = camera.source
            try:
                int(name)
                logger.warning(
                    "[%s] На Windows для аналоговой камеры нужно указывать "
                    "ИМЯ устройства dshow, а не индекс. Сейчас: %r.",
                    camera.id, name,
                )
            except (TypeError, ValueError):
                pass
            input_args = f"-f dshow -i video={_quote(name)}"
    else:
        input_args = f"-rtsp_transport tcp -i {_quote(camera.source)}"

    # --- Кодек ---
    try:
        from transcode import get_loopback_codec
        codec = get_loopback_codec()
    except Exception:
        codec = "libx264"

    logger.info("[%s] Loopback-кодек: %s", camera.id, codec)

    if codec == "h264_nvenc":
        encode = (
            "-c:v h264_nvenc -preset p4 -tune ll "
            "-profile:v main -pix_fmt yuv420p "
            "-b:v 1500k -maxrate 1500k -bufsize 3000k "
            "-g 25 -bf 0"
        )
    elif codec == "h264_qsv":
        encode = (
            "-c:v h264_qsv -preset veryfast -look_ahead 0 "
            "-profile:v baseline -level 3.1 "
            "-pix_fmt nv12 "
            "-b:v 1500k -maxrate 1500k -bufsize 3000k "
            "-g 25 -bf 0"
        )
    elif codec == "h264_amf":
        encode = (
            "-c:v h264_amf -quality speed -usage lowlatency "
            "-profile:v main -pix_fmt yuv420p "
            "-b:v 1500k -maxrate 1500k "
            "-g 25"
        )
    else:
        encode = (
            "-c:v libx264 -preset veryfast "
            "-profile:v main -pix_fmt yuv420p "
            "-b:v 1500k -maxrate 1500k -bufsize 3000k "
            "-g 25 -bf 0 -sc_threshold 0"
        )

    rtsp_out = (
        f"-f rtsp -rtsp_transport tcp "
        f"-pkt_size 800 "
        f"-muxdelay 0 -muxpreload 0 "
        f"-bsf:v h264_mp4toannexb "
        f"rtsp://127.0.0.1:{RTSP_PORT}/{path_name}"
    )

    return (
        f'"{FFMPEG_PATH}" -nostdin -loglevel warning '
        f"{input_args} "
        f"{encode} -an "
        f"{rtsp_out}"
    )


def build_transcode_cmd(stream_cfg: dict) -> str:
    """
    FFmpeg-команда для транскодирования из raw-потока в пользовательский.
    Аудио: если stream_cfg['audio'] = True — копируется без перекодирования.

    Выходной путь берётся из stream_cfg["path"] (например "/cam1_s1"
    → "cam1_s1"). На Windows cmd.exe не разворачивает $MTX_PATH,
    поэтому подставляем явно. На Linux это тоже работает.
    """
    codec = stream_cfg.get("codec", "libx264")
    bitrate = stream_cfg.get("bitrate", "1000k")
    scale = stream_cfg.get("scale")
    fps = stream_cfg.get("fps")
    audio = bool(stream_cfg.get("audio", False))

    input_args = (
        f"-rtsp_transport tcp "
        f"-i rtsp://127.0.0.1:{RTSP_PORT}/{stream_cfg['_raw_path']}"
    )

    vf = []
    if scale:
        vf.append(f"scale={scale}")
    if fps:
        vf.append(f"fps={fps}")
    vf_arg = f"-vf \"{','.join(vf)}\" " if vf else ""

    if codec == "libx264":
        encode = (
            f"-c:v libx264 -preset ultrafast -tune zerolatency "
            f"-profile:v baseline -pix_fmt yuv420p "
            f"-b:v {bitrate} -maxrate {bitrate} -bufsize 2M "
            f"-g 25 -bf 0"
        )
    elif codec == "h264_qsv":
        encode = (
            f"-c:v h264_qsv -preset veryfast -look_ahead 0 "
            f"-profile:v baseline -level 3.1 -pix_fmt nv12 "
            f"-b:v {bitrate} -maxrate {bitrate} -bufsize 2M "
            f"-g 25 -bf 0"
        )
    elif codec == "h264_nvenc":
        encode = (
            f"-c:v h264_nvenc -preset p1 -tune ll "
            f"-profile:v baseline -pix_fmt yuv420p "
            f"-b:v {bitrate} -maxrate {bitrate} -bufsize 2M "
            f"-g 25 -bf 0"
        )
    elif codec == "h264_amf":
        encode = (
            f"-c:v h264_amf -quality speed -usage lowlatency "
            f"-profile:v main -pix_fmt yuv420p "
            f"-b:v {bitrate} -maxrate {bitrate} "
            f"-g 25"
        )
    else:
        encode = (
            f"-c:v {codec} -pix_fmt yuv420p "
            f"-b:v {bitrate} -g 25"
        )

    # Аудио: копируем без перекодирования, если включено
    audio_args = "-c:a aac -ar 44100 -ac 1" if audio else "-an"

    # Выходной путь — из stream_cfg["path"] (например "/cam1_s1"
    # → "cam1_s1"). На Windows cmd.exe не разворачивает $MTX_PATH,
    # поэтому подставляем явно.
    out_path = (stream_cfg.get("path") or "").lstrip("/")
    if not out_path:
        logger.warning(
            "build_transcode_cmd: stream_cfg без 'path', "
            "использую fallback $MTX_PATH (на Windows не сработает)"
        )
        out_path = "$MTX_PATH"

    rtsp_out = (
        f"-f rtsp -rtsp_transport tcp -pkt_size 800 "
        f"-muxdelay 0 -muxpreload 0 "
        f"-bsf:v h264_mp4toannexb "
        f"rtsp://127.0.0.1:{RTSP_PORT}/{out_path}"
    )

    return (
        f'"{FFMPEG_PATH}" -nostdin -loglevel warning '
        f"{input_args} "
        f"{vf_arg}{encode} {audio_args} "
        f"{rtsp_out}"
    )


# ----------------------------------------------------------------------
# Менеджер
# ----------------------------------------------------------------------
class MediaMTXManager:
    def __init__(self, binary_path: Path, config_path: Path):
        self.binary = Path(binary_path)
        self.config = Path(config_path)
        self.process: Optional[subprocess.Popen] = None
        self._stdout_thread: Optional[threading.Thread] = None

    def start(self, timeout: float = 15.0):
        if self.process and self.process.poll() is None:
            logger.warning("MediaMTX уже запущен (PID=%s)", self.process.pid)
            return

        if not self.binary.exists():
            raise FileNotFoundError(f"MediaMTX не найден: {self.binary}")

        logger.info("Запускаю MediaMTX: %s", self.binary)
        self.process = subprocess.Popen(
            [str(self.binary), str(self.config)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )

        self._stdout_thread = threading.Thread(
            target=self._read_stdout,
            name="mediamtx-stdout",
            daemon=True,
        )
        self._stdout_thread.start()

        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(
                    f"MediaMTX упал при старте (код {self.process.returncode})"
                )
            try:
                r = requests.get(
                    f"{MEDIAMTX_API}/v3/config/global/get", timeout=1
                )
                if r.status_code == 200:
                    logger.info("MediaMTX готов (PID=%s)", self.process.pid)
                    return
            except requests.ConnectionError:
                pass
            time.sleep(0.3)

        raise RuntimeError(f"MediaMTX не поднял API за {timeout} секунд")

    def _read_stdout(self):
        try:
            for line in self.process.stdout:
                line = line.rstrip()
                if not line:
                    continue
                low = line.lower()
                if any(k in low for k in
                       ("error", "fail", "fatal", "panic", "cannot",
                        "unable", "invalid")):
                    logger.error("[mediamtx] %s", line)
                elif "warn" in low:
                    logger.warning("[mediamtx] %s", line)
                else:
                    logger.debug("[mediamtx] %s", line)
        except Exception as e:
            logger.debug("Поток чтения stdout MediaMTX остановлен: %s", e)


    def is_alive(self) -> bool:
        """Жив ли процесс MediaMTX."""
        return bool(self.process) and self.process.poll() is None

    def is_api_ready(self, timeout: float = 2.0) -> bool:
        """Отвечает ли HTTP API MediaMTX на 9997."""
        try:
            r = requests.get(
                f"{MEDIAMTX_API}/v3/config/global/get",
                timeout=timeout,
            )
            return r.status_code == 200
        except requests.RequestException:
            return False

    def restart(self) -> bool:
        """Перезапуск после падения. True — удалось поднять."""
        try:
            self.stop()
        except Exception:
            pass
        try:
            self.start()
            return True
        except Exception as e:
            logger.error("MediaMTX не перезапустился: %s", e)
            return False

    def stop(self):
        if not self.process:
            return
        logger.info("Останавливаю MediaMTX")
        # У MediaMTX есть дочерние ffmpeg (runOnInit-публикаторы).
        # Гасим всё дерево, иначе они остаются висеть после остановки.
        try:
            from proc_tree import kill_tree
            kill_tree(self.process.pid)
        except Exception:
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
        self.process = None

    def add_path(self, name: str, config: dict):
        self.remove_path(name, silent=True)
        r = requests.post(
            f"{MEDIAMTX_API}/v3/config/paths/add/{name}",
            json=config, timeout=5,
        )
        if r.status_code >= 400:
            logger.error("Ошибка добавления пути %s: %s", name, r.text)
            r.raise_for_status()
        logger.info("MediaMTX: путь добавлен — %s", name)

    def remove_path(self, name: str, silent: bool = False):
        r = requests.delete(
            f"{MEDIAMTX_API}/v3/config/paths/delete/{name}", timeout=5,
        )
        if r.status_code >= 400:
            if not silent:
                logger.warning("Не удалось удалить путь %s: %s", name, r.text)
            return
        logger.info("MediaMTX: путь удалён — %s", name)

    def list_paths(self) -> List[dict]:
        try:
            r = requests.get(
                f"{MEDIAMTX_API}/v3/config/paths/list", timeout=5
            )
            r.raise_for_status()
            return r.json().get("items", []) or []
        except Exception as e:
            logger.warning("Не удалось получить список путей: %s", e)
            return []

    def get_path_status(self, name: str) -> Optional[dict]:
        try:
            r = requests.get(
                f"{MEDIAMTX_API}/v3/paths/get/{name}", timeout=5
            )
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        except Exception:
            return None


# ----------------------------------------------------------------------
# Конфиги путей
# ----------------------------------------------------------------------
def build_raw_path_config(camera, path_name: Optional[str] = None) -> dict:
    """
    Конфиг raw-пути для MediaMTX.

    - IP-камера с включённым аудио: source = rtsp://... — MediaMTX сам
      читает поток (видео + аудио, если есть).
    - IP-камера с выключенным аудио: runOnInit с FFmpeg — видео копируется
      (-c:v copy), аудио убирается (-an). Нагрузка на CPU — минимальна.
    - Аналоговая камера: runOnInit с FFmpeg (видео кодируется, аудио нет).

    path_name — имя пути в MediaMTX. Если не передан, генерируется
    "__raw_<camera.id>" (обратная совместимость с вызовами из app.py
    и streams_api.py, где path_name ещё не передавался).
    """
    if path_name is None:
        path_name = f"__raw_{camera.id}"

    if camera.type == "ip":
        audio = getattr(camera, "audio", True)
        if audio:
            return {
                "source": camera.source,
                "sourceOnDemand": True,
                "sourceOnDemandCloseAfter": "10s",
                "rtspTransport": "tcp",
            }
        else:
            cmd = build_ip_passthrough_no_audio_cmd(camera, path_name)
            return {
                "source": "publisher",
                "runOnInit": cmd,
                "runOnInitRestart": True,
            }

    # Аналоговая камера — публикация через FFmpeg
    cmd = build_raw_publisher_cmd(camera, path_name)
    return {
        "source": "publisher",
        "runOnInit": cmd,
        "runOnInitRestart": True,
    }


def build_stream_path_config(stream_cfg: dict, raw_path: str) -> dict:
    """
    Конфиг пользовательского потока.
    copy=true — source = rtsp://127.0.0.1:8554/<raw>
    copy=false — runOnInit с FFmpeg-транскодированием.
    """
    if stream_cfg.get("copy", True):
        return {
            "source": f"rtsp://127.0.0.1:{RTSP_PORT}/{raw_path}",
            "sourceOnDemand": True,
            "sourceOnDemandCloseAfter": "10s",
            "rtspTransport": "tcp",
        }
    cfg_for_cmd = dict(stream_cfg)
    cfg_for_cmd["_raw_path"] = raw_path
    cmd = build_transcode_cmd(cfg_for_cmd)
    return {
        "source": "publisher",
        "runOnInit": cmd,
        "runOnInitRestart": True,
    }

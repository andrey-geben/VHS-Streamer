# VHS-Streamer on AIE100-T2NX

Native Docker deployment for the current Streamer 1.1.x on Jetson TX2 NX.

## Files

- `Dockerfile` — Ubuntu 22.04 + Python 3.10 + OpenCV + FFmpeg.
- The current project sources are copied into `/app`.
- MediaMTX and FFmpeg are mounted from `/opt/vhs-streamer/bin` at runtime.

## Build

From the project root:

```bash
docker build -t vhs-streamer-current:1.1.2 -f deploy/aie100/Dockerfile .
```

On AIE100 the base image can be imported locally if Docker Hub is unavailable:

```bash
docker import ubuntu-base-22.04.5-base-arm64.tar.gz ubuntu:22.04
```

## Run

```bash
docker run -d \
  --name vhs-streamer \
  --restart unless-stopped \
  --network host \
  -e VHS_ANALOG_SUPPORT=0 \
  -v /home/admin/current-streamer-data/config.yaml:/app/config.yaml \
  -v /home/admin/current-streamer-data/mediamtx.yml:/app/mediamtx.yml \
  -v /home/admin/current-streamer-data/logs:/app/logs \
  -v /home/admin/current-streamer-data/archive:/app/archive \
  -v /opt/vhs-streamer/bin:/app/bin \
  vhs-streamer-current:1.1.2
```

Ports:

```text
8100 — Streamer web UI
8554 — RTSP
8889 — WebRTC
8081 — ONVIF proxy (if enabled)
```

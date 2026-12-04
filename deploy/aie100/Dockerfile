FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip python3-dev \
    python3-opencv python3-numpy python3-yaml python3-requests python3-psutil python3-pil \
    ffmpeg ca-certificates tzdata openssh-client \
    libgl1 libglib2.0-0 libgomp1 libsm6 libxext6 libxrender1 \
    build-essential \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app/
RUN pip3 install --no-cache-dir \
    'Flask==3.0.3' 'Werkzeug==3.0.3' 'Jinja2==3.1.4' \
    'PyYAML==6.0.2' 'requests==2.32.3' 'psutil==6.0.0'
EXPOSE 8100 8554 8889 8081
CMD ["python3", "app.py"]

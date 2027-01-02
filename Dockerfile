# -- Stage 1: Builder --
FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254 AS builder

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    gcc \
    python3-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY requirements.txt .

RUN pip install --no-cache-dir pip==26.3.1 setuptools==84.1.0 wheel==0.46.3 && \
    pip wheel --require-hashes --no-cache-dir --wheel-dir /build/wheels -r requirements.txt

# -- Stage 2: Final --
FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get dist-upgrade -y \
    && apt-get install -y --no-install-recommends \
    ca-certificates \
    openssl \
    libssl3 \
    iperf3 \
    git \
    curl \
    wget \
    sudo \
    procps \
    iputils-ping \
    net-tools \
    gnupg \
    docker.io \
    coreutils \
    && dpkg-query -W openssl libssl3 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /build/wheels /wheels
# Docker updates rebuild the image. Remove pip and its vendored packages (including bom.cdx.json) after installation.
RUN pip install --no-cache-dir pip==26.3.1 setuptools==84.1.0 wheel==0.46.3 && \
    pip install --no-cache-dir --no-index --no-deps /wheels/* && \
    python -m pip check && \
    python -m pip uninstall -y pip && \
    rm -rf /wheels /usr/local/lib/python3*/site-packages/pip /usr/local/lib/python3*/site-packages/pip-*.dist-info && \
    find /usr/local/lib/python3* -name "ensurepip" -type d -exec rm -rf {} +

RUN groupadd -g 1001 tgbot && \
    useradd -u 1001 -g 1001 -m -s /bin/bash tgbot && \
    echo "tgbot ALL=(ALL) NOPASSWD: /opt/tg-bot/scripts/update_os.sh, /usr/bin/systemctl, /bin/journalctl" >> /etc/sudoers

WORKDIR /opt/tg-bot
COPY . .
RUN mkdir -p /opt/tg-bot/config /opt/tg-bot/logs/bot /opt/tg-bot/logs/watchdog && \
    chown -R tgbot:tgbot /opt/tg-bot

USER tgbot
CMD ["python", "bot.py"]

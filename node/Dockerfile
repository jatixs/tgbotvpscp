FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git iperf3 iputils-ping procps iproute2 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir psutil==7.2.2 requests==2.34.2 PyYAML==6.0.3 \
    && groupadd -g 1001 tgbot && useradd -u 1001 -g 1001 -m tgbot
WORKDIR /opt/tg-bot
COPY scripts/runtime_guard.py scripts/
COPY network_validation.py README.md ./
COPY docs/CHANGELOG.md docs/
USER tgbot
CMD ["python", "scripts/runtime_guard.py", "node"]

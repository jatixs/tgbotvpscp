FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends iperf3 iputils-ping procps iproute2 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir psutil requests pyyaml \
    && groupadd -g 1001 tgbot && useradd -u 1001 -g 1001 -m tgbot
WORKDIR /opt/tg-bot
COPY node/*.py node/
COPY network_validation.py README.md ./
COPY docs/CHANGELOG.md docs/
USER tgbot
CMD ["python", "node/node.py"]

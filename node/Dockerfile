FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254
COPY node/requirements.txt /tmp/node-requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends git iperf3 iputils-ping procps iproute2 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir --require-hashes -r /tmp/node-requirements.txt \
    && python -m pip check \
    && python -m pip uninstall -y setuptools wheel pip \
    && rm -rf /tmp/node-requirements.txt /usr/local/lib/python3*/site-packages/pip /usr/local/lib/python3*/site-packages/pip-*.dist-info /usr/local/lib/python3*/site-packages/setuptools /usr/local/lib/python3*/site-packages/setuptools-*.dist-info /usr/local/lib/python3*/site-packages/wheel /usr/local/lib/python3*/site-packages/wheel-*.dist-info \
    && find /usr/local/lib/python3* -name "ensurepip" -type d -exec rm -rf {} + \
    && groupadd -g 1001 tgbot && useradd -u 1001 -g 1001 -m tgbot
WORKDIR /opt/tg-bot
COPY scripts/runtime_guard.py scripts/
COPY network_validation.py README.md ./
COPY docs/CHANGELOG.md docs/
USER tgbot
CMD ["python", "scripts/runtime_guard.py", "node"]

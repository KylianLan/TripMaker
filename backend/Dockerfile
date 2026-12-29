FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install runtime/build deps (for asyncmy/argon2) and curl to download pmtiles
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        ca-certificates \
        tar \
    && rm -rf /var/lib/apt/lists/*

# Install go-pmtiles binary (Linux x86_64)
ARG PMTILES_VERSION=1.31.2
RUN ARCH="$(dpkg --print-architecture)" && \
    if [ "$ARCH" = "amd64" ]; then PM_ARCH="x86_64"; elif [ "$ARCH" = "arm64" ]; then PM_ARCH="arm64"; else PM_ARCH="$ARCH"; fi && \
    curl -fsSL "https://github.com/protomaps/go-pmtiles/releases/download/v${PMTILES_VERSION}/go-pmtiles_${PMTILES_VERSION}_Linux_${PM_ARCH}.tar.gz" \
        -o /tmp/pmtiles.tar.gz && \
    tar -xzf /tmp/pmtiles.tar.gz -C /usr/local/bin pmtiles && \
    chmod +x /usr/local/bin/pmtiles && \
    rm -f /tmp/pmtiles.tar.gz

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && mkdir -p /app/storage/tiles /app/storage/mail/outbox

EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]

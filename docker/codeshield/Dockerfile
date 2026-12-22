FROM python:3.11-slim

ENV HOME=/tmp \
    PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1 \
    SEMGREP_SEND_METRICS=off

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && pip install codeshield \
    && python -c "from codeshield.cs import CodeShield"

WORKDIR /app
COPY scan.py /app/scan.py
USER 65534:65534

ENTRYPOINT ["python", "/app/scan.py"]

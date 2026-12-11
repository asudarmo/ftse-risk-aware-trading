# Run-from-file regime in a container. Build: docker build -t ftse-trading .
# The data folder is mounted, never baked in: docker run -v "$PWD/data:/app/data" ftse-trading
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends build-essential wget ca-certificates \
    && wget -q http://prdownloads.sourceforge.net/ta-lib/ta-lib-0.4.0-src.tar.gz \
    && tar xzf ta-lib-0.4.0-src.tar.gz && cd ta-lib && ./configure --prefix=/usr && make && make install \
    && cd .. && rm -rf ta-lib ta-lib-0.4.0-src.tar.gz \
    && apt-get purge -y build-essential wget && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev
COPY scripts ./scripts
COPY outputs/simulation_results.csv ./outputs/simulation_results.csv

# Secrets (FRED key, Telegram token) come from the environment at run time, never from the image.
ENTRYPOINT ["uv", "run", "--no-dev", "python", "scripts/daily_signals.py"]

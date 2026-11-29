# Serveur photo-to-cad (API, appli de capture, MCP distant). Utilisé tel quel par Cloudflare Containers
# (deploy/cloudflare) ou par tout hébergeur de conteneurs (Scaleway, Fly.io, un VPS…).
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY p2c ./p2c
RUN pip install --no-cache-dir ".[server]"
# capture/, boards/boards.json et web/ (s'il existe) ; le reste est exclu par .dockerignore
COPY . .
ENV PORT=8080 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["p2c-server", "--port", "8080"]

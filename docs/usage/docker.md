# Docker

Despliegue en contenedores para VPS, Raspberry Pi, NAS, Synology, Portainer, etc.

---

## 🐳 Inicio Rápido

```bash
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA

# Configura
cp .env.example .env
nano .env  # TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

# Levanta en background
docker compose up -d

# Ver logs
docker compose logs -f
```

---

## 📋 docker-compose.yml

```yaml
version: "3.8"

services:
  monitor:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: monitor-empleabilidad-minera
    restart: unless-stopped
    env_file:
      - .env
    volumes:
      - ./state:/app/state
    deploy:
      resources:
        limits:
          cpus: "0.5"
          memory: 512M
        reservations:
          cpus: "0.1"
          memory: 128M
    healthcheck:
      test: ["CMD", "python", "monitor.py", "--dry-run", "--no-gemini"]
      interval: 30m
      timeout: 2m
      retries: 3
      start_period: 1m
```

### Puntos clave

| Config | Por qué |
|--------|---------|
| `restart: unless-stopped` | Auto-reinicia en reboot, crash, OOM |
| `volumes: ./state:/app/state` | Persiste `seen.json` entre reinicios |
| `env_file: .env` | Carga secrets sin hardcodear |
| `healthcheck` | Docker sabe si el monitor está sano |
| `deploy.resources` | Evita que se coma toda la RAM/CPU |
| `user: monitor (non-root)` | Seguridad: no corre como root |

---

## 🔨 Dockerfile (Multi-stage)

```dockerfile
# Build stage
FROM python:3.12-slim AS builder
RUN apt-get update && apt-get install -y --no-install-recommends gcc && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt

# Runtime stage
FROM python:3.12-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates tzdata && rm -rf /var/lib/apt/lists/*
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN groupadd -r monitor && useradd -r -g monitor -d /app -s /bin/bash monitor
WORKDIR /app
COPY --chown=monitor:monitor . .
RUN mkdir -p /app/state && chown -R monitor:monitor /app/state
USER monitor
ENV PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 STATE_FILE=/app/state/seen.json TZ=America/Santiago
ENTRYPOINT ["python", "monitor.py"]
CMD []
```

**Tamaño final:** ~120 MB (vs ~400 MB single-stage)

---

## 🛠️ Comandos Diarios

```bash
# Ver logs en vivo
docker compose logs -f

# Ver últimas 100 líneas
docker compose logs --tail=100

# Ejecutar dry-run (simulación)
docker compose run --rm monitor python monitor.py --dry-run

# Test Telegram
docker compose run --rm monitor python monitor.py --test

# Detectar chat_id
docker compose run --rm monitor python monitor.py --chat-id

# Re-seed (marcar todo como visto sin alertar)
docker compose run --rm monitor python monitor.py --reseed

# Sin Gemini
docker compose run --rm monitor python monitor.py --no-gemini

# Parar
docker compose down

# Parar y borrar volúmenes (¡pierdes estado!)
docker compose down -v

# Rebuild (cambio en código/requirements)
docker compose build --no-cache && docker compose up -d

# Actualizar imagen base (seguridad)
docker compose pull && docker compose up -d
```

---

## 📊 Healthcheck

```bash
# Estado de salud
docker compose ps
# NAME                          STATUS
# monitor-empleabilidad-minera  Up 5 minutes (healthy)

# Detalle del healthcheck
docker inspect monitor-empleabilidad-minera --format='{{json .State.Health}}' | jq
```

**Healthcheck ejecuta:** `python monitor.py --dry-run --no-gemini` cada 30 min.
- ✅ `healthy`: Dry-run completó sin error (exit code 0)
- ❌ `unhealthy`: 3 fallos consecutivos → Docker puede reiniciar si configuras `restart: on-failure`

---

## 🔧 Configuración Avanzada

### Override para desarrollo

```yaml
# docker-compose.override.yml (gitignored)
services:
  monitor:
    volumes:
      - .:/app  # Hot-reload código
    command: python monitor.py --dry-run --no-gemini
    stdin_open: true
    tty: true
```

```bash
docker compose up  # Usa override automáticamente
```

### Variables de entorno en compose

```yaml
# docker-compose.yml
services:
  monitor:
    environment:
      - TZ=America/Santiago
      - PYTHONIOENCODING=utf-8
      # Override específico:
      - COMPUTRABAJO_MAX_DETAILS=4
    env_file:
      - .env
      - .env.local  # Opcional, gitignored
```

### Múltiples instancias (diferentes chats)

```yaml
# docker-compose.multi.yml
services:
  monitor-user1:
    extends:
      service: monitor
    container_name: monitor-user1
    environment:
      - TELEGRAM_CHAT_ID=111111111
    volumes:
      - ./state/user1:/app/state

  monitor-user2:
    extends:
      service: monitor
    container_name: monitor-user2
    environment:
      - TELEGRAM_CHAT_ID=222222222
    volumes:
      - ./state/user2:/app/state
```

```bash
docker compose -f docker-compose.yml -f docker-compose.multi.yml up -d
```

---

## 🖥️ Despliegue en Plataformas Comunes

### VPS (DigitalOcean, Hetzner, Vultr, etc.)

```bash
# 1. Instala Docker + Compose
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
newgrp docker

# 2. Clona y configura
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA
cp .env.example .env
nano .env

# 3. Systemd para auto-inicio
sudo tee /etc/systemd/system/monitor-empleabilidad.service > /dev/null <<'EOF'
[Unit]
Description=Monitor Empleabilidad Minera
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/home/tu_usuario/TRABAJO-PRACTICA
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose down
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable --now monitor-empleabilidad
```

### Raspberry Pi (ARM64/ARMv7)

```bash
# Docker ya soporta multi-arch; la imagen se builda nativo
# Si usas docker compose pull, asegúrate de que la base image tenga manifest ARM
# python:3.12-slim lo tiene

# Build local (más lento en Pi Zero, OK en Pi 4/5)
docker compose build

# O usa buildx para multi-arch desde tu PC:
docker buildx create --use
docker buildx build --platform linux/arm64,linux/amd64 -t tu_usuario/monitor-empleabilidad:latest --push .
```

### Synology / QNAP (Container Manager / Docker)

1. **Container Manager** → **Proyecto** → **Crear** → **Desde docker-compose.yml**
2. Pega el contenido de `docker-compose.yml`
3. **Variables de entorno** → Agrega `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, etc.
4. **Volúmenes** → `./state` → `/app/state` (crea carpeta `state` en la misma ruta del compose)
5. **Red** → `bridge` (default)
6. **Reinicio automático** → `unless-stopped`
7. **Aplicar**

### Portainer

1. **Stacks** → **Add stack**
2. Nombre: `monitor-empleabilidad`
3. **Web editor** → Pega `docker-compose.yml`
4. **Environment variables** → Agrega secrets
5. **Deploy the stack**

### Kubernetes (Helm / Kustomize)

```yaml
# k8s/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: monitor-empleabilidad
spec:
  replicas: 1
  selector:
    matchLabels:
      app: monitor-empleabilidad
  template:
    metadata:
      labels:
        app: monitor-empleabilidad
    spec:
      containers:
      - name: monitor
        image: tu_usuario/monitor-empleabilidad:latest
        envFrom:
        - secretRef:
            name: monitor-secrets  # TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, GEMINI_API_KEY
        - configMapRef:
            name: monitor-config   # Variables de límites, etc.
        volumeMounts:
        - name: state
          mountPath: /app/state
        resources:
          limits:
            cpu: "500m"
            memory: "512Mi"
          requests:
            cpu: "100m"
            memory: "128Mi"
        livenessProbe:
          exec:
            command: ["python", "monitor.py", "--dry-run", "--no-gemini"]
          initialDelaySeconds: 60
          periodSeconds: 1800
      volumes:
      - name: state
        persistentVolumeClaim:
          claimName: monitor-state-pvc
```

---

## 🔒 Seguridad

### Non-root user

```dockerfile
# En Dockerfile (ya incluido)
RUN groupadd -r monitor && useradd -r -g monitor -d /app -s /bin/bash monitor
USER monitor
```

### Read-only root filesystem

```yaml
# docker-compose.yml
services:
  monitor:
    read_only: true
    tmpfs:
      - /tmp
      - /app/state  # Solo este directorio escribible
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
```

### Secrets en Docker Swarm / Kubernetes

```bash
# Docker Swarm
echo "123:abc" | docker secret create telegram_bot_token -
echo "123456789" | docker secret create telegram_chat_id -

# En compose:
secrets:
  telegram_bot_token:
    external: true
  telegram_chat_id:
    external: true

services:
  monitor:
    secrets:
      - telegram_bot_token
      - telegram_chat_id
    environment:
      - TELEGRAM_BOT_TOKEN_FILE=/run/secrets/telegram_bot_token
      - TELEGRAM_CHAT_ID_FILE=/run/secrets/telegram_chat_id
```

---

## 📦 Publicar Imagen en GHCR / Docker Hub

```bash
# GitHub Container Registry (gratis, público/privado)
docker buildx create --use
docker buildx build --platform linux/amd64,linux/arm64 \
  -t ghcr.io/tu_usuario/monitor-empleabilidad-minera:latest \
  --push .

# Docker Hub
docker buildx build --platform linux/amd64,linux/arm64 \
  -t tu_usuario/monitor-empleabilidad-minera:latest \
  --push .
```

Luego en `docker-compose.yml`:
```yaml
services:
  monitor:
    image: ghcr.io/tu_usuario/monitor-empleabilidad-minera:latest
    # build: .  # Comenta esta línea
```

---

## 🐛 Troubleshooting Docker

| Problema | Solución |
|----------|----------|
| `permission denied` en `state/seen.json` | `sudo chown -R 1000:1000 ./state` (UID/GID del user `monitor`) |
| `ModuleNotFoundError` | `docker compose build --no-cache` (reinstala deps) |
| `Healthcheck failed` | `docker compose logs monitor` → ve el error real del dry-run |
| `Container exits immediately` | `docker compose run --rm monitor python monitor.py --test` para ver error |
| `Out of memory` | Aumenta `memory: 1G` en `deploy.resources.limits` |
| `Timezone incorrecto` | Asegura `TZ=America/Santiago` en env / Dockerfile |
| `SSL certificate error` | `apt-get install -y ca-certificates` (ya en Dockerfile) |
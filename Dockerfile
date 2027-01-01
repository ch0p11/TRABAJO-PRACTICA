# Monitor de Empleabilidad Minera - Docker Image
# Multi-stage build for smaller final image

# --- Build stage ---
FROM python:3.15-slim AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# --- Runtime stage ---
FROM python:3.15-slim AS runtime

# Install runtime dependencies (ca-certificates for HTTPS, tzdata for Chile timezone)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create non-root user for security
RUN groupadd -r monitor && useradd -r -g monitor -d /app -s /bin/bash monitor

# Set working directory
WORKDIR /app

# Copy application code
COPY --chown=monitor:monitor . .

# Create state directory with correct permissions
RUN mkdir -p /app/state && chown -R monitor:monitor /app/state

# Switch to non-root user
USER monitor

# Environment variables (override at runtime)
ENV PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    STATE_FILE=/app/state/seen.json \
    TZ=America/Santiago

# Default command (can be overridden)
ENTRYPOINT ["python", "monitor.py"]
CMD []
"""Interfaz de línea de comandos (CLI)."""

from __future__ import annotations

import argparse
import sys
from importlib.metadata import version

from monitor.orchestrator import MonitorOrchestrator


def build_parser() -> argparse.ArgumentParser:
    try:
        pkg_version = version("monitor-empleabilidad-minera")
    except Exception:
        pkg_version = "unknown"
    p = argparse.ArgumentParser(
        description="Monitor multi-fuente de trabajo aprendiz/trainee/junior en minería → Telegram"
    )
    p.add_argument(
        "--version", action="version", version=f"%(prog)s {pkg_version}"
    )
    p.add_argument("--dry-run", action="store_true", help="no envía alertas ni guarda estado")
    p.add_argument("--test", action="store_true", help="envía un mensaje de prueba a Telegram")
    p.add_argument(
        "--chat-id", action="store_true", help="detecta el chat_id a partir de mensajes al bot"
    )
    p.add_argument(
        "--wait", type=int, default=120, help="segundos de espera para --chat-id (def. 120)"
    )
    p.add_argument(
        "--reseed", action="store_true", help="marca lo publicado como visto sin alertar"
    )
    p.add_argument(
        "--no-gemini", action="store_true", help="no usar Gemini aunque haya GEMINI_API_KEY"
    )
    p.add_argument(
        "--no-start", action="store_true", help="no enviar el mensaje de bienvenida del primer run"
    )
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except Exception:
        pass
    args = build_parser().parse_args(argv)
    orchestrator = MonitorOrchestrator(args)

    # Modos auxiliares
    exit_code = orchestrator.run_aux_modes()
    if exit_code is not None:
        return exit_code

    # Ejecución normal
    try:
        return orchestrator.run()
    except KeyboardInterrupt:
        log("Interrumpido")
        return 130


def log(msg: str) -> None:
    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    print(f"[{stamp}] {msg}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())

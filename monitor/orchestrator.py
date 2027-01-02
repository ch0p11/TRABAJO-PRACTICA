"""Orquestador principal del monitor."""

from __future__ import annotations

import argparse
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from monitor.classifier import ClassifierEngine
from monitor.config import config
from monitor.state import (
    CATCHUP_SOURCES,
    alert_fingerprint_keys,
    load_state,
    save_state,
    state_key,
)
from monitor.telegram import (
    TelegramError,
    detect_chat_id,
    send_telegram_message,
    startup_message,
    test_telegram,
)
from sources import SOURCE_NAMES, SOURCES, SourceError, build_http_session
from sources.base import log


class MonitorOrchestrator:
    """Orquesta la ejecución completa del monitor."""

    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.token = os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN") or ""
        self.chat_id = os.getenv("TELEGRAM_CHAT_ID") or ""
        self.gemini_key = os.getenv("GEMINI_API_KEY") or ""
        self.gemini_model = os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
        self.state_path = Path(os.getenv("STATE_FILE", str(config.state_file)))

        self.dry_run = bool(args.dry_run)
        self.no_gemini = bool(args.no_gemini)
        self.no_start = bool(args.no_start)
        self.reseed = bool(args.reseed)

        self.classifier = ClassifierEngine()

        # Estado
        self.state, self.existed = load_state(self.state_path)
        self.migrated = bool(self.state.pop("_migrated", False))
        self.seen: dict[str, str] = self.state["seen"]
        self.initialized: set[str] = set(self.state.get("initialized_sources") or [])
        self.alert_fps: dict[str, str] = self.state.setdefault("alert_fingerprints", {})

        self.global_first_run = len(self.seen) == 0
        self.first_run = self.global_first_run
        self.cutoff = datetime.now(timezone.utc) - timedelta(days=config.first_run_alert_days)

        # IDs ya vistos por fuente
        self.known_by_source: dict[str, set[str]] = {sid: set() for sid in SOURCE_NAMES}
        for key in self.seen:
            if ":" in key:
                sid, iid = key.split(":", 1)
                if sid in self.known_by_source:
                    self.known_by_source[sid].add(iid)

        self.sent = 0
        self.skipped_old_first_run = 0
        self.seeded_items = 0
        self.duplicates_skipped = 0
        self.total_new = 0
        self.ok_sources = 0
        self.failed_sources: list[str] = []
        self.changed = self.migrated
        self.dry_run_alert_keys: set[str] = set()

    def run_aux_modes(self) -> int | None:
        """Ejecuta modos auxiliares (--chat-id, --test). Retorna código de
        salida o None para continuar."""
        if self.args.chat_id:
            return self._run_chat_id()
        if self.args.test:
            return self._run_test()
        return None
        if self.args.test:
            return self._run_test()
        return None

    def _run_chat_id(self) -> int:
        if not self.token:
            log("Falta TELEGRAM_BOT_TOKEN")
            return 2
        log(
            "Esperando un mensaje para el bot "
            "(envía /start o cualquier texto al bot en Telegram)..."
        )
        deadline = time.time() + (self.args.wait or 120)
        while True:
            info = detect_chat_id(self.token)
            if info:
                print(f"TELEGRAM_CHAT_ID={info['id']}")
                print(
                    f"Chat: {info['name']} ({info['type']}) "
                    f"{('@' + info['username']) if info['username'] else ''}"
                )
                return 0
            if time.time() >= deadline:
                log("No llegó ningún mensaje al bot. Escríbele primero y vuelve a intentar.")
                return 1
            time.sleep(3)

    def _run_test(self) -> int:
        if not self.token:
            log("Falta TELEGRAM_BOT_TOKEN; no se puede enviar la prueba")
            return 2
        if not self.chat_id:
            info = detect_chat_id(self.token)
            if info:
                self.chat_id = info["id"]
                log(f"TELEGRAM_CHAT_ID detectado automáticamente: {self.chat_id} ({info['name']})")
        if not self.chat_id:
            log("Falta TELEGRAM_CHAT_ID y no hay mensajes recientes al bot para detectarlo.")
            log("Envíale /start al bot en Telegram y vuelve a ejecutar, o define TELEGRAM_CHAT_ID.")
            return 1
        if test_telegram(self.token, self.chat_id):
            log(f"Mensaje de prueba enviado a {self.chat_id}")
            return 0
        else:
            log("No se pudo enviar la prueba")
            return 1

    def run(self) -> int:
        """Ejecución principal del monitor."""
        if self.dry_run:
            log("MODO DRY-RUN: no se envía ni se guarda estado")
        if self.migrated:
            log("Estado migrado al formato multi-fuente v2")

        log(f"Revisando {len(SOURCES)} fuentes de oportunidades mineras...")

        for source in SOURCES:
            self._process_source(source)

        # Persistir las fuentes marcadas como inicializadas en esta corrida.
        self.state["initialized_sources"] = sorted(self.initialized)

        if self.ok_sources == 0:
            log("ERROR: ninguna fuente respondió; no se envió nada ni se modificó el estado")
            return 1

        if self.args.reseed:
            self.state["startup_notified"] = True
            self.changed = True
            if not self.dry_run:
                save_state(self.state_path, self.state)
            log(f"Re-seed: {self.seeded_items} avisos marcados como vistos (sin alertas)")
            return 0

        # Mensaje de bienvenida en el primer run con envío real
        if not self.dry_run and not self.no_start and self.token and self.chat_id:
            if self.first_run and not self.state.get("startup_notified"):
                if startup_message(
                    self.token, self.chat_id, len(SOURCES), config.first_run_alert_days
                ):
                    self.state["startup_notified"] = True
                    self.changed = True
                    log("Mensaje de bienvenida enviado a Telegram")

        if not self.dry_run and self.changed:
            save_state(self.state_path, self.state)
            log(f"Estado guardado en {self.state_path}")

        failed_txt = (
            f" | fuentes con error: {', '.join(self.failed_sources)}"
            if self.failed_sources
            else ""
        )
        log(
            f"Listo. Fuentes OK: {self.ok_sources}/{len(SOURCES)} "
            f"| Nuevos revisados: {self.total_new} "
            f"| alertas enviadas: {self.sent} "
            f"| sembrados en fuentes nuevas: {self.seeded_items} "
            f"| duplicados omitidos: {self.duplicates_skipped} "
            f"| antiguas omitidas en primer run: "
            f"{self.skipped_old_first_run}{failed_txt}"
        )
        return 0

    def _process_source(self, source: dict[str, Any]) -> None:
        sid = source["id"]
        name = source["name"]
        source_initialized = sid in self.initialized

        # Fuente nueva en un monitor que ya tiene estado: por defecto se siembra
        seeding = bool(self.reseed) or (
            (not source_initialized)
            and not self.global_first_run
            and sid not in CATCHUP_SOURCES
        )

        try:
            sess = build_http_session(retries=2, retry_403=bool(source.get("retry_403")))
            src_config = dict(config._data.get("sources", {}).get(sid, {}))
            src_config["enrich"] = not seeding
            items = source["fetch"](sess, set(self.known_by_source.get(sid, set())), src_config)
        except SourceError as exc:
            self.failed_sources.append(name)
            log(f"ERROR fuente {name}: {exc}")
            return
        except Exception as exc:
            self.failed_sources.append(name)
            log(f"ERROR inesperado en fuente {name} ({type(exc).__name__}): {str(exc)[:240]}")
            return

        self.ok_sources += 1
        note = ""
        if seeding and items:
            note = " [primera vez: se marcan como vistos sin alertar]"
        elif not items:
            note = " [sin novedades]"
        log(f"Fuente {name}: {len(items)} aviso(s) nuevo(s){note}")

        if not source_initialized:
            self.initialized.add(sid)
            self.changed = True

        if seeding:
            for item in items:
                key = state_key(sid, item["id"])
                self.seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                self.seeded_items += 1
                self.changed = True
            return

        items.sort(key=lambda x: x.get("date_gmt") or x.get("date_local") or "")
        for item in items:
            key = state_key(sid, item["id"])
            if key in self.seen:
                continue
            self.total_new += 1

            if self.global_first_run:
                from sources.base import parse_gmt
                dt = parse_gmt(item.get("date_gmt") or "")
                if dt is None or dt < self.cutoff:
                    self.seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                    self.changed = True
                    self.skipped_old_first_run += 1
                    continue

            decision = self.classifier.decide(item, use_gemini=not self.no_gemini)
            if not decision["prefilter"]:
                log(
                    f"· [{sid}:{item['id']}] sin coincidencia: "
                    f"{item['title']} ({decision['motivo']})"
                )
                self.seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                self.changed = True
                continue

            final = decision
            if not final["relevante"]:
                self.seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                self.changed = True
                continue

            if not final.get("resumen"):
                final["resumen"] = (item.get("excerpt") or item.get("content") or "")[:400]

            fp_keys = alert_fingerprint_keys(item)
            if any((fp in self.alert_fps) or (fp in self.dry_run_alert_keys) for fp in fp_keys):
                log(
                    f"· [{sid}:{item['id']}] duplicado de una alerta previa; "
                    f"se omite: {item['title']}"
                )
                self.duplicates_skipped += 1
                self.seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                self.changed = True
                continue

            from monitor.telegram import format_alert
            message = format_alert(item, final)

            if self.dry_run:
                print("\n--- ALERTA (dry-run) ---")
                print(message)
                print("--- fin alerta ---\n")
                self.sent += 1
                self.dry_run_alert_keys.update(fp_keys)
                continue

            if not self.token:
                log(
                    "Falta TELEGRAM_BOT_TOKEN; no se envía la alerta "
                    "(se reintentará en la próxima corrida)"
                )
                continue
            if not self.chat_id:
                info = detect_chat_id(self.token)
                if info:
                    self.chat_id = info["id"]
                    log(
                        f"TELEGRAM_CHAT_ID detectado automáticamente: "
                        f"{self.chat_id} ({info['name']})"
                    )
            if not self.chat_id:
                log(
                    "Falta TELEGRAM_CHAT_ID; no se envía la alerta "
                    "(se reintentará en la próxima corrida)"
                )
                continue
            try:
                send_telegram_message(self.token, self.chat_id, message)
                log(f"Alerta enviada a Telegram: [{name}] {item['title']}")
                self.sent += 1
                self.seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                self.changed = True
                now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                for fp in fp_keys:
                    self.alert_fps[fp] = now_iso
            except TelegramError as exc:
                log(f"No se pudo enviar la alerta de '{item['title']}': {exc} (se reintentará)")

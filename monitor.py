#!/usr/bin/env python3
"""
Compatibilidad hacia atrás: entry point legacy.
Redirige al nuevo paquete monitor.cli
"""

from monitor.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

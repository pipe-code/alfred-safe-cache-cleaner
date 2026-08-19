#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""
Fuente unica de verdad de los objetivos de limpieza.
La consumen scan.py (medir) y clean.py (borrar).

REGLA DE SEGURIDAD: aqui solo entran caches que la propia herramienta
reconstruye sola. Nada de perfiles, datos, licencias ni configuracion.
Deliberadamente FUERA de esta lista:
  ~/Library/Caches (en bloque)      - contiene estado de apps abiertas
  ~/Library/Developer/.../DeviceSupport - re-generarlo tarda muchisimo
  ~/.gradle/caches                  - re-descarga todas las dependencias
  CoreSimulator/Devices (activos)   - tienen datos de apps instaladas
  Chrome / Slack / Figma App Support - son perfiles, no cache
"""

import os

HOME = os.path.expanduser("~")

# kind: "dir"  -> borra el arbol completo
#       "glob" -> borra cada coincidencia
#       "cmd"  -> handler propio en clean.py
TARGETS = [
    {
        "id": "npm",
        "label": "npm cache (_cacache)",
        "kind": "dir",
        "path": os.path.join(HOME, ".npm/_cacache"),
        "note": "Paquetes descargados. npm lo reconstruye al instalar.",
    },
    {
        "id": "npx",
        "label": "npx temporales (_npx)",
        "kind": "dir",
        "path": os.path.join(HOME, ".npm/_npx"),
        "note": "Paquetes de un solo uso de npx. Basura pura.",
    },
    {
        "id": "npmlogs",
        "label": "npm debug logs",
        "kind": "dir",
        "path": os.path.join(HOME, ".npm/_logs"),
        "note": "Logs de errores de npm.",
    },
    {
        "id": "puppeteer",
        "label": "Puppeteer / Chrome headless",
        "kind": "dir",
        "path": os.path.join(HOME, ".cache/puppeteer"),
        "note": "Navegadores descargados. Se re-descargan solos.",
    },
    {
        "id": "playwright",
        "label": "Playwright browsers",
        "kind": "dir",
        "path": os.path.join(HOME, "Library/Caches/ms-playwright"),
        "note": "Navegadores de Playwright. Se re-descargan solos.",
    },
    {
        "id": "typescript",
        "label": "TypeScript cache",
        "kind": "dir",
        "path": os.path.join(HOME, "Library/Caches/typescript"),
        "note": "Definiciones de tipos en cache.",
    },
    {
        "id": "nodegyp",
        "label": "node-gyp headers",
        "kind": "dir",
        "path": os.path.join(HOME, "Library/Caches/node-gyp"),
        "note": "Cabeceras de Node para modulos nativos.",
    },
    {
        "id": "shipit",
        "label": "Instaladores .ShipIt",
        "kind": "glob",
        "path": os.path.join(HOME, "Library/Caches/*.ShipIt"),
        "note": "Actualizaciones de apps YA aplicadas (Figma, Notion, Discord...).",
    },
    {
        "id": "brewcache",
        "label": "Homebrew downloads",
        "kind": "dir",
        "path": os.path.join(HOME, "Library/Caches/Homebrew"),
        "note": "Tarballs y bottles ya instalados.",
    },
    {
        "id": "simdead",
        "label": "Simuladores iOS huerfanos",
        "kind": "cmd",
        "path": "simctl-unavailable",
        "note": "Solo runtimes que ya no existen. No toca simuladores activos.",
    },
]

BY_ID = {t["id"]: t for t in TARGETS}


def human(kb):
    """KB -> texto legible."""
    if kb is None:
        return "?"
    units = [("TB", 1024 ** 3), ("GB", 1024 ** 2), ("MB", 1024), ("KB", 1)]
    for name, factor in units:
        if kb >= factor:
            val = kb / float(factor)
            return ("%.1f %s" % (val, name)) if val < 100 else ("%d %s" % (round(val), name))
    return "0 KB"


def guard(path):
    """
    Valida que una ruta sea segura de borrar. Devuelve (ok, motivo).
    Defensa en profundidad: aunque TARGETS este bien, nada se borra
    si no pasa por aqui.
    """
    if not path:
        return False, "ruta vacia"
    p = os.path.realpath(os.path.expanduser(path))
    home = os.path.realpath(HOME)
    if p in ("/", home):
        return False, "es la raiz o el home completo"
    if not p.startswith(home + os.sep):
        return False, "esta fuera del home"
    # exige al menos 2 niveles bajo el home para no barrer ~/Library entero
    rel = os.path.relpath(p, home)
    if len(rel.split(os.sep)) < 2:
        return False, "demasiado cerca de la raiz del home"
    return True, ""

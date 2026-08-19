#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""
Script Filter de Alfred: mide cada cache y lista los objetivos.

`du` sobre un cache de 14 GB tarda ~7 s, demasiado para bloquear a Alfred.
Patron usado: la medicion corre en un proceso aparte y Alfred se auto-refresca
con `rerun` hasta que hay datos frescos. Resultado: abre instantaneo y los
numeros se actualizan solos en ~7 s.

NO se usa el campo "cache" del JSON de Alfred a proposito: anadiria una
segunda capa de staleness encima de esta y mostraria cifras viejas tras limpiar.

Enter  -> limpia el objetivo
Alt    -> simulacro (no borra nada, solo reporta)
"""

import json
import os
import subprocess
import sys
import time
import glob as globmod

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from targets import TARGETS, human, guard  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STALE = 90        # segundos tras los que una medicion se considera vieja
LOCK_MAX = 120    # si el lock supera esto, el medidor murio: se ignora
RERUN = 0.5       # cada cuanto Alfred se auto-refresca mientras mide


def cache_dir():
    d = os.environ.get("alfred_workflow_data") \
        or os.environ.get("alfred_workflow_cache") \
        or os.path.join(HERE, ".cache")
    try:
        os.makedirs(d)
    except OSError:
        pass
    return d


def sizes_path():
    return os.path.join(cache_dir(), "sizes.json")


def lock_path():
    return os.path.join(cache_dir(), "measuring.lock")


# ---------------------------------------------------------------- medicion

def du_kb(path):
    if not os.path.exists(path):
        return None
    try:
        out = subprocess.check_output(
            ["/usr/bin/du", "-sk", path], stderr=subprocess.DEVNULL
        )
        return int(out.split()[0])
    except Exception:
        return None


def sim_unavailable():
    """(kb_total, n) de simuladores cuyo runtime ya no existe."""
    try:
        out = subprocess.check_output(
            ["/usr/bin/xcrun", "simctl", "list", "devices", "-j"],
            stderr=subprocess.DEVNULL,
        )
        data = json.loads(out)
    except Exception:
        return None, 0
    root = os.path.expanduser("~/Library/Developer/CoreSimulator/Devices")
    total, count = 0, 0
    for runtime, devices in data.get("devices", {}).items():
        dead = "unavailable" in runtime.lower()
        for d in devices:
            if dead or not d.get("isAvailable", True):
                kb = du_kb(os.path.join(root, d.get("udid", "")))
                if kb:
                    total += kb
                count += 1
    return (total if count else None), count


def measure():
    sizes = {}
    for t in TARGETS:
        if t["kind"] == "dir":
            sizes[t["id"]] = {"kb": du_kb(t["path"]), "n": 1}
        elif t["kind"] == "glob":
            matches = globmod.glob(t["path"])
            total = 0
            for m in matches:
                kb = du_kb(m)
                if kb:
                    total += kb
            sizes[t["id"]] = {"kb": (total if matches else None), "n": len(matches)}
        elif t["kind"] == "cmd" and t["path"] == "simctl-unavailable":
            kb, n = sim_unavailable()
            sizes[t["id"]] = {"kb": kb, "n": n}
    return sizes


def measure_and_store():
    """Modo background: mide, escribe atomicamente y libera el lock."""
    lock = lock_path()
    try:
        with open(lock, "w") as fh:
            fh.write(str(os.getpid()))
        sizes = measure()
        tmp = sizes_path() + ".tmp"
        with open(tmp, "w") as fh:
            json.dump({"ts": time.time(), "sizes": sizes}, fh)
        os.replace(tmp, sizes_path())
    finally:
        try:
            os.unlink(lock)
        except OSError:
            pass


def measuring_now():
    lock = lock_path()
    if not os.path.exists(lock):
        return False
    try:
        if time.time() - os.path.getmtime(lock) > LOCK_MAX:
            os.unlink(lock)
            return False
    except OSError:
        return False
    return True


def spawn_measure():
    try:
        subprocess.Popen(
            ["/usr/bin/python3", os.path.join(HERE, "scan.py"), "--measure-only"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, cwd=HERE,
        )
    except Exception:
        pass


def load_cache():
    try:
        with open(sizes_path()) as fh:
            blob = json.load(fh)
        return blob.get("sizes"), blob.get("ts", 0)
    except Exception:
        return None, 0


# ------------------------------------------------------------------ items

def build_items(sizes, measuring, age):
    items = []
    total_kb = 0
    rows = []

    for t in TARGETS:
        if t["kind"] != "cmd":
            ok, why = guard(t["path"])
            if not ok:
                items.append({
                    "title": "%s - BLOQUEADO" % t["label"],
                    "subtitle": "Rechazado por el guard de seguridad: %s" % why,
                    "valid": False,
                })
                continue
        info = (sizes or {}).get(t["id"], {})
        kb = info.get("kb")
        n = info.get("n", 0)
        if kb:
            total_kb += kb
        rows.append((t, kb, n))

    tag = " · midiendo…" if measuring else ""

    if total_kb > 0:
        items.append({
            "uid": "all",
            "title": "Limpiar TODO lo seguro - libera %s%s" % (human(total_kb), tag),
            "subtitle": "Enter para limpiar %d caches - Alt para simulacro" % len(
                [r for r in rows if r[1]]
            ),
            "arg": "all",
            "valid": True,
            "mods": {"alt": {
                "subtitle": "SIMULACRO: muestra que se borraria, sin tocar nada",
                "arg": "all",
                "variables": {"mode": "dry"},
            }},
        })
    elif not measuring:
        items.append({
            "title": "Todo limpio",
            "subtitle": "Ningun cache regenerable ocupa espacio ahora mismo.",
            "valid": False,
        })

    for t, kb, n in rows:
        if not kb:
            items.append({
                "uid": t["id"],
                "title": "%s - vacio" % t["label"],
                "subtitle": "Nada que limpiar. %s" % t["note"],
                "valid": False,
            })
            continue
        extra = ""
        if t["kind"] == "glob":
            extra = " (%d carpetas)" % n
        elif t["kind"] == "cmd":
            extra = " (%d simuladores)" % n
        items.append({
            "uid": t["id"],
            "title": "%s - %s%s%s" % (t["label"], human(kb), extra, tag),
            "subtitle": t["note"],
            "arg": t["id"],
            "valid": True,
            "mods": {"alt": {
                "subtitle": "SIMULACRO: muestra que se borraria, sin tocar nada",
                "arg": t["id"],
                "variables": {"mode": "dry"},
            }},
        })

    return items


def main():
    if "--measure-only" in sys.argv:
        measure_and_store()
        return 0

    if "--fresh" in sys.argv:
        try:
            os.unlink(sizes_path())
        except OSError:
            pass

    sizes, ts = load_cache()
    age = time.time() - ts if ts else None
    fresh = sizes is not None and age is not None and age < STALE
    measuring = measuring_now()

    # dispara una medicion si los datos estan viejos y nadie mide ya
    if not fresh and not measuring:
        spawn_measure()
        measuring = True

    if sizes is None:
        # primera vez: aun no hay nada que mostrar
        out = {
            "items": [{
                "title": "Midiendo caches…",
                "subtitle": "Primer escaneo, tarda unos segundos.",
                "valid": False,
            }],
            "rerun": RERUN,
            "variables": {"mode": "clean"},
        }
    else:
        out = {
            "items": build_items(sizes, measuring, age),
            "variables": {"mode": "clean"},
        }
        if measuring:
            out["rerun"] = RERUN

    sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())

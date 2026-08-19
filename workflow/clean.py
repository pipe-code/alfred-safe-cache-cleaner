#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""
Ejecuta la limpieza. Recibe el id del objetivo (o "all") como argv[1].
La variable de entorno `mode` = "dry" hace un simulacro sin borrar nada.

Uso desde terminal (para probar):
    ./clean.py --list          lista objetivos y tamanos
    ./clean.py npm --dry       simulacro de un objetivo
    ./clean.py all --dry       simulacro completo
    ./clean.py npm             limpia de verdad
"""

import os
import shutil
import subprocess
import sys
import glob as globmod

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from targets import TARGETS, BY_ID, human, guard  # noqa: E402


def invalidate_cache():
    """
    Borra la medicion cacheada por scan.py para forzar un recalculo.
    Sin esto, el workflow seguiria mostrando los tamanos previos al borrado.
    """
    d = os.environ.get("alfred_workflow_data") \
        or os.environ.get("alfred_workflow_cache") \
        or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
    for name in ("sizes.json", "sizes.json.tmp"):
        try:
            os.unlink(os.path.join(d, name))
        except OSError:
            pass


def du_kb(path):
    if not os.path.exists(path):
        return 0
    try:
        out = subprocess.check_output(
            ["/usr/bin/du", "-sk", path], stderr=subprocess.DEVNULL
        )
        return int(out.split()[0])
    except Exception:
        return 0


def rm_path(path, dry):
    """Borra una ruta tras validarla. Devuelve (kb_liberados, mensaje)."""
    ok, why = guard(path)
    if not ok:
        return 0, "BLOQUEADO (%s): %s" % (why, path)
    if not os.path.exists(path):
        return 0, "no existe: %s" % path

    kb = du_kb(path)
    if dry:
        return kb, "[simulacro] borraria %s (%s)" % (path, human(kb))
    try:
        if os.path.islink(path) or os.path.isfile(path):
            os.unlink(path)
        else:
            shutil.rmtree(path)
        return kb, "borrado %s (%s)" % (path, human(kb))
    except Exception as e:
        return 0, "ERROR en %s: %s" % (path, e)


def orphan_simulators():
    """
    Enumera los simuladores cuyo runtime ya no existe.
    Devuelve [(nombre, udid, kb)]. Los simuladores con isAvailable=True
    NUNCA entran aqui, aunque pesen mucho: tienen datos de apps vivos.
    """
    import json
    try:
        out = subprocess.check_output(
            ["/usr/bin/xcrun", "simctl", "list", "devices", "-j"],
            stderr=subprocess.DEVNULL,
        )
        data = json.loads(out)
    except Exception:
        return []
    root = os.path.expanduser("~/Library/Developer/CoreSimulator/Devices")
    found = []
    for runtime, devices in data.get("devices", {}).items():
        dead_runtime = "unavailable" in runtime.lower()
        for d in devices:
            if dead_runtime or not d.get("isAvailable", True):
                udid = d.get("udid", "")
                found.append((d.get("name", "?"), udid, du_kb(os.path.join(root, udid))))
    return found


def clean_simulators(dry):
    """Borra solo simuladores de runtimes ya inexistentes."""
    orphans = orphan_simulators()
    if not orphans:
        return 0, ["sin simuladores huerfanos"]
    total = sum(kb for _, _, kb in orphans)

    if dry:
        lines = ["[simulacro] xcrun simctl delete unavailable -> %s en %d simuladores"
                 % (human(total), len(orphans))]
        for name, udid, kb in sorted(orphans, key=lambda x: -x[2])[:6]:
            lines.append("  - %s (%s) %s" % (name, udid[:8], human(kb)))
        if len(orphans) > 6:
            lines.append("  - ... y %d mas" % (len(orphans) - 6))
        return total, lines

    try:
        subprocess.check_output(
            ["/usr/bin/xcrun", "simctl", "delete", "unavailable"],
            stderr=subprocess.STDOUT,
        )
        return total, ["%d simuladores huerfanos eliminados (%s)"
                       % (len(orphans), human(total))]
    except subprocess.CalledProcessError as e:
        return 0, ["ERROR simctl: %s" % e.output.decode("utf-8", "replace").strip()]
    except Exception as e:
        return 0, ["ERROR simctl: %s" % e]


def run_target(t, dry):
    freed, lines = 0, []
    if t["kind"] == "dir":
        kb, msg = rm_path(t["path"], dry)
        freed += kb
        lines.append(msg)
    elif t["kind"] == "glob":
        matches = globmod.glob(t["path"])
        if not matches:
            lines.append("sin coincidencias: %s" % t["path"])
        for m in matches:
            kb, msg = rm_path(m, dry)
            freed += kb
            lines.append(msg)
    elif t["kind"] == "cmd" and t["path"] == "simctl-unavailable":
        kb, msgs = clean_simulators(dry)
        freed += kb
        lines.extend(msgs)
    return freed, lines


def main():
    argv = [a for a in sys.argv[1:] if a]
    dry = "--dry" in argv or os.environ.get("mode") == "dry"
    argv = [a for a in argv if not a.startswith("--")]

    if "--list" in sys.argv[1:]:
        for t in TARGETS:
            if t["kind"] == "dir":
                sz = human(du_kb(t["path"])) if os.path.exists(t["path"]) else "vacio"
            elif t["kind"] == "glob":
                ms = globmod.glob(t["path"])
                sz = human(sum(du_kb(m) for m in ms)) if ms else "vacio"
            else:
                orphans = orphan_simulators()
                sz = ("%s (%d)" % (human(sum(k for _, _, k in orphans)), len(orphans))
                      if orphans else "vacio")
            print("%-12s %-32s %s" % (t["id"], t["label"], sz))
        return 0

    which = argv[0] if argv else "all"
    chosen = TARGETS if which == "all" else [BY_ID[which]] if which in BY_ID else None
    if chosen is None:
        sys.stdout.write("Objetivo desconocido: %s" % which)
        return 1

    total, all_lines = 0, []
    for t in chosen:
        freed, lines = run_target(t, dry)
        total += freed
        all_lines.extend(lines)

    # Tras limpiar, invalida la medicion cacheada: si no, Alfred mostraria
    # los tamanos de antes del borrado la siguiente vez que abras el workflow.
    if not dry:
        invalidate_cache()

    prefix = "Simulacro" if dry else "Limpieza"
    summary = "%s: %s en %d objetivo(s)" % (
        prefix, human(total), len(chosen)
    )

    # a stderr el detalle (visible en el debugger de Alfred), a stdout el resumen
    sys.stderr.write("\n".join(all_lines) + "\n")
    sys.stdout.write(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())

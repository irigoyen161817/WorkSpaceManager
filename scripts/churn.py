#!/usr/bin/env python3
"""Code churn: con qué frecuencia cambia el código.

Calcula dos cosas:
  1. El tamaño del cambio (base..head): líneas añadidas y borradas y commits por fichero.
  2. El churn de una ventana de tiempo (por defecto 30 días) de los ficheros que toca el
     cambio: cuántas veces y cuántas líneas han cambiado en ese periodo. Un fichero que se
     reescribe una y otra vez es un indicio de deuda técnica, diseño limitado o retrabajo.

Uso: churn.py <base> <head> [salida.json] [--days 30] [--hot 3]
Escribe un resumen Markdown en la salida estándar y el detalle en JSON.
"""
import argparse
import collections
import json
import subprocess

EXCLUDE = (":(exclude)*.lock", ":(exclude)**/package-lock.json", ":(exclude)**/CHANGELOG.md")


def numstat(*rev_args):
    log = subprocess.run(
        ["git", "log", "--no-merges", "--numstat", "--format=@%H", *rev_args, "--", ".", *EXCLUDE],
        check=True, capture_output=True, text=True).stdout
    commits, added, deleted = 0, 0, 0
    lines, touches = collections.Counter(), collections.Counter()
    for row in log.splitlines():
        if row.startswith("@"):
            commits += 1
            continue
        parts = row.split("\t")
        if len(parts) == 3 and parts[0].isdigit():
            a, d, path = int(parts[0]), int(parts[1]), parts[2]
            added, deleted = added + a, deleted + d
            lines[path] += a + d
            touches[path] += 1
    return commits, added, deleted, lines, touches


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("out", nargs="?", default="churn.json")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--hot", type=int, default=3, help="commits en la ventana a partir de los que un fichero es un hotspot")
    args = ap.parse_args()

    commits, added, deleted, lines, touches = numstat(f"{args.base}..{args.head}")
    _, _, _, w_lines, w_touches = numstat(f"--since={args.days}.days", args.head)
    window = [{"file": f, "commits": w_touches[f], "lines": w_lines[f], "hot": w_touches[f] >= args.hot}
              for f in lines]
    window.sort(key=lambda x: (-x["commits"], -x["lines"]))

    data = {
        "range": f"{args.base}..{args.head}", "commits": commits, "files": len(lines),
        "added": added, "deleted": deleted, "churn": added + deleted,
        "ratio_deleted_added": round(deleted / added, 2) if added else 0,
        "top": [{"file": f, "lines": n, "commits": touches[f]} for f, n in lines.most_common(10)],
        "window_days": args.days, "hot_threshold": args.hot, "window": window,
        "hotspots": [w["file"] for w in window if w["hot"]],
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)

    print(f"### Code churn\n\nCambio: {commits} commits · {len(lines)} ficheros · +{added} / -{deleted} "
          f"(borrado/añadido {data['ratio_deleted_added']})\n")
    if window:
        print(f"Churn de los ficheros modificados en los últimos {args.days} días "
              f"(🔥 = {args.hot} o más commits en la ventana):\n")
        print("| Fichero | Commits en la ventana | Líneas cambiadas en la ventana |\n|---|---:|---:|")
        for w in window[:15]:
            print(f"| `{w['file']}`{' 🔥' if w['hot'] else ''} | {w['commits']} | {w['lines']} |")
        print(f"\nHotspots: {len(data['hotspots'])} de {len(window)} ficheros.")


if __name__ == "__main__":
    main()

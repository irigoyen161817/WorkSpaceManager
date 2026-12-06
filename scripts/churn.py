#!/usr/bin/env python3
"""Code churn de un rango de commits: líneas añadidas y borradas, y ficheros con más cambios.

Uso: churn.py <base> <head> [salida.json]
Escribe un resumen Markdown en la salida estándar y el detalle en JSON.
"""
import collections
import json
import subprocess
import sys

EXCLUDE = (":(exclude)*.lock", ":(exclude)**/package-lock.json")


def main():
    base, head = sys.argv[1], sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else "churn.json"
    log = subprocess.run(
        ["git", "log", "--no-merges", "--numstat", "--format=@%H", f"{base}..{head}", "--", ".", *EXCLUDE],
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

    data = {
        "range": f"{base}..{head}", "commits": commits, "files": len(lines),
        "added": added, "deleted": deleted, "churn": added + deleted,
        "ratio_deleted_added": round(deleted / added, 2) if added else 0,
        "top": [{"file": f, "lines": n, "commits": touches[f]} for f, n in lines.most_common(10)],
    }
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)

    print(f"### Code churn\n\nCommits: {commits} · ficheros: {len(lines)} · +{added} / -{deleted} "
          f"(churn {added + deleted}, borrado/añadido {data['ratio_deleted_added']})\n")
    if data["top"]:
        print("| Fichero | Líneas cambiadas | Commits |\n|---|---:|---:|")
        for t in data["top"]:
            print(f"| `{t['file']}` | {t['lines']} | {t['commits']} |")


if __name__ == "__main__":
    main()

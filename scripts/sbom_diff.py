#!/usr/bin/env python3
"""Compara dos SBOM CycloneDX (JSON) y lista los componentes añadidos, eliminados y actualizados.

Uso: sbom_diff.py base.cdx.json head.cdx.json [--fail-on-added]
Escribe una tabla Markdown en la salida estándar.
"""
import json
import sys


def components(path):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    result = {}
    for comp in doc.get("components", []):
        # Los componentes de tipo fichero llevan la ruta absoluta del árbol escaneado
        # y no son dependencias: solo se comparan los paquetes.
        if comp.get("type") == "file":
            continue
        key = (comp.get("type", ""), comp.get("group", ""), comp.get("name", ""))
        result[key] = comp.get("version", "")
    return result


def label(key):
    _, group, name = key
    return f"{group}/{name}" if group else name


def main():
    base, head = components(sys.argv[1]), components(sys.argv[2])
    added = sorted(k for k in head if k not in base)
    removed = sorted(k for k in base if k not in head)
    changed = sorted(k for k in head if k in base and head[k] != base[k])

    print("### Cambios en el SBOM\n")
    print(f"Componentes: {len(base)} → {len(head)} · añadidos {len(added)} · "
          f"eliminados {len(removed)} · cambian de versión {len(changed)}\n")
    if added or removed or changed:
        print("| Cambio | Componente | Versión |\n|---|---|---|")
        for k in added:
            print(f"| añadido | `{label(k)}` | {head[k]} |")
        for k in removed:
            print(f"| eliminado | `{label(k)}` | {base[k]} |")
        for k in changed:
            print(f"| versión | `{label(k)}` | {base[k]} → {head[k]} |")
    if "--fail-on-added" in sys.argv and added:
        sys.exit(1)


if __name__ == "__main__":
    main()

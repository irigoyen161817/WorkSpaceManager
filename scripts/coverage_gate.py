#!/usr/bin/env python3
"""Quality gate de cobertura: une los informes Cobertura de las pruebas unitarias y de
integración y calcula la cobertura de líneas del ensamblado del servicio. Falla si queda
por debajo del mínimo del catálogo o si baja respecto a la cobertura de master (línea base).

Uso: coverage_gate.py <ensamblado> <mínimo %> [--baseline base.json] [--out nueva.json] <cobertura.xml>...
"""
import argparse
import json
import os
import xml.etree.ElementTree as ET

# Margen para no fallar por redondeo cuando la cobertura es la misma.
TOLERANCE = 0.05


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("assembly")
    ap.add_argument("minimum", type=float)
    ap.add_argument("--baseline")
    ap.add_argument("--out")
    ap.add_argument("files", nargs="*")
    args = ap.parse_intermixed_args()

    lines = {}
    for path in args.files:
        for package in ET.parse(path).getroot().iter("package"):
            if package.get("name") != args.assembly:
                continue
            for cls in package.iter("class"):
                for line in cls.iter("line"):
                    key = (cls.get("filename"), line.get("number"))
                    lines[key] = lines.get(key, False) or int(line.get("hits", 0)) > 0
    if not lines:
        print(f"### Cobertura · {args.assembly}\n\nSin pruebas: no hay datos de cobertura.")
        raise SystemExit(1 if args.minimum > 0 else 0)

    covered = sum(lines.values())
    rate = round(100 * covered / len(lines), 2)
    baseline = None
    if args.baseline and os.path.exists(args.baseline):
        with open(args.baseline, encoding="utf-8") as fh:
            baseline = json.load(fh).get("rate")

    checks = [(rate >= args.minimum, f"no baja del mínimo del catálogo, {args.minimum:.0f} %")]
    if baseline is not None:
        checks.append((rate + TOLERANCE >= baseline, f"no baja de la cobertura de master, {baseline:.1f} %"))
    ok = all(c for c, _ in checks)

    print(f"### Cobertura · {args.assembly}\n")
    print(f"{rate:.1f} % de líneas ({covered}/{len(lines)})\n")
    for passed, label in checks:
        print(f"- {'✅' if passed else '❌'} {label}")
    if baseline is None:
        print("- Sin línea base de master: solo se aplica el mínimo")
    print(f"\n{'✅ supera la quality gate' if ok else '❌ no supera la quality gate'}")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump({"assembly": args.assembly, "rate": rate, "covered": covered, "lines": len(lines)}, fh)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Quality gate de cobertura: une los informes Cobertura de las pruebas unitarias y de
integración, calcula la cobertura de líneas del ensamblado del servicio y falla si queda
por debajo del mínimo.

Uso: coverage_gate.py <ensamblado> <mínimo %> <cobertura.xml>...
"""
import sys
import xml.etree.ElementTree as ET


def main():
    assembly, minimum, files = sys.argv[1], float(sys.argv[2]), sys.argv[3:]
    lines = {}
    for path in files:
        for package in ET.parse(path).getroot().iter("package"):
            if package.get("name") != assembly:
                continue
            for cls in package.iter("class"):
                for line in cls.iter("line"):
                    key = (cls.get("filename"), line.get("number"))
                    lines[key] = lines.get(key, False) or int(line.get("hits", 0)) > 0
    if not lines:
        print(f"### Cobertura · {assembly}\n\nSin pruebas: no hay datos de cobertura.")
        sys.exit(1 if minimum > 0 else 0)
    covered = sum(lines.values())
    rate = 100 * covered / len(lines)
    ok = rate >= minimum
    print(f"### Cobertura · {assembly}\n\n{rate:.1f} % de líneas ({covered}/{len(lines)}) · "
          f"mínimo {minimum:.0f} % · {'✅ supera la quality gate' if ok else '❌ no supera la quality gate'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

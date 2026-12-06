#!/usr/bin/env python3
"""Resumen en Markdown de los ficheros .trx de un directorio. Uso: test_summary.py <titulo> <dir>"""
import glob
import sys
import xml.etree.ElementTree as ET

NS = {"t": "http://microsoft.com/schemas/VisualStudio/TeamTest/2010"}
title, folder = sys.argv[1], sys.argv[2]
print(f"### {title}\n\n| Fichero | Total | Superadas | Fallidas |\n|---|---:|---:|---:|")
for f in sorted(glob.glob(f"{folder}/**/*.trx", recursive=True)):
    c = ET.parse(f).getroot().find(".//t:Counters", NS).attrib
    print(f"| {f.split('/')[-1]} | {c['total']} | {c['passed']} | {c['failed']} |")

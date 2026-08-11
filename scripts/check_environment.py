#!/usr/bin/env python3
from __future__ import annotations
import importlib
import json
import platform
import sys

MODULES=['numpy','pandas','matplotlib','scienceplots','pytest','gmpy2','umbral','cryptography','nacl','py_ecc']
rows={}
for name in MODULES:
    try:
        mod=importlib.import_module(name)
        rows[name]={'available':True,'version':getattr(mod,'__version__','unknown')}
    except Exception as exc:
        rows[name]={'available':False,'error':str(exc)}
report={'python':sys.version,'platform':platform.platform(),'modules':rows,'all_available':all(v['available'] for v in rows.values())}
print(json.dumps(report,indent=2))
raise SystemExit(0 if report['all_available'] else 1)

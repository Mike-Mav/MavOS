#!/usr/bin/env python3
"""Paquets mavos-* requis par une édition (Depends et Recommends, récursif).
live-build installe tout .deb local qu'on lui donne : on ne copie que ceux-ci."""
import re, sys
from pathlib import Path
pk = Path(__file__).resolve().parent.parent / "packages"
todo = [l.strip() for l in open(sys.argv[1]) if l.startswith("mavos-")]
seen = set()
while todo:
    p = todo.pop()
    if p in seen:
        continue
    seen.add(p)
    todo += re.findall(r"\bmavos-[a-z-]+", " ".join(re.findall(r"^(?:Depends|Recommends): (.+)", (pk / p / "DEBIAN/control").read_text(), re.M)))
print("\n".join(sorted(seen)))

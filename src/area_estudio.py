"""Contorno exterior del área de estudio (Tumbes y Piura) a partir de los 78 distritos del INEI.

Lo usan los mapas 2D y 3D del tablero para oscurecer lo que queda fuera de los dos departamentos. Se obtiene sin
librerías externas: las aristas que comparten dos distritos se cancelan y las que quedan (las que aparecen una sola
vez) se encadenan en anillos. Como los límites están simplificados por separado, entre distritos vecinos quedan
rendijas diminutas que también forman anillos; el contorno es el anillo de mayor área, y se comprueba que esa área
sea igual a la suma de las de los distritos (tests/test_datos.py).

Correr de nuevo solo si cambia dashboard/data/distritos_tumbes_piura.geojson.
Salida: dashboard/data/area_estudio.geojson
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config import DASH_DATA  # noqa: E402

DISTRITOS = DASH_DATA / "distritos_tumbes_piura.geojson"
SALIDA = DASH_DATA / "area_estudio.geojson"
DEC = 6


def area(anillo: list) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(anillo, anillo[1:]))) / 2


def poligonos(geo: dict) -> list:
    return geo["coordinates"] if geo["type"] == "MultiPolygon" else [geo["coordinates"]]


def contorno(g: dict) -> list[list[float]]:
    aristas = Counter()
    for f in g["features"]:
        for poli in poligonos(f["geometry"]):
            for anillo in poli:
                pts = [(round(x, DEC), round(y, DEC)) for x, y in anillo]
                for a, b in zip(pts, pts[1:]):
                    if a != b:
                        aristas[frozenset((a, b))] += 1
    borde = [tuple(e) for e, n in aristas.items() if n == 1 and len(e) == 2]
    vecinos = defaultdict(list)
    for a, b in borde:
        vecinos[a].append(b)
        vecinos[b].append(a)
    usadas, anillos = set(), []
    for a, b in borde:
        if frozenset((a, b)) in usadas:
            continue
        anillo, cur = [a], b
        usadas.add(frozenset((a, b)))
        while cur != a:
            anillo.append(cur)
            sig = [n for n in vecinos[cur] if frozenset((cur, n)) not in usadas]
            if not sig:
                break
            usadas.add(frozenset((cur, sig[0])))
            cur = sig[0]
        if cur == a:
            anillos.append(anillo + [a])
    return [list(p) for p in max(anillos, key=area)]


def main() -> None:
    g = json.loads(DISTRITOS.read_text(encoding="utf-8"))
    c = contorno(g)
    total = sum(area(p[0]) - sum(area(h) for h in p[1:]) for f in g["features"] for p in poligonos(f["geometry"]))
    if abs(area(c) - total) / total > 0.001:
        raise SystemExit(f"El contorno ({area(c):.4f}) no coincide con la suma de los distritos ({total:.4f})")
    SALIDA.write_text(json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature",
                      "properties": {"nombre": "Tumbes y Piura", "fuente": "INEI, 78 distritos (contorno exterior)"},
                      "geometry": {"type": "Polygon", "coordinates": [c]}}]}, separators=(",", ":")), encoding="utf-8")
    print(f"  {SALIDA.name}: {len(c)} vértices, área igual a la de los distritos ({area(c):.4f} grados²)")


if __name__ == "__main__":
    main()

"""Contornos de las edificaciones cerca de la zona inundable, para dibujarlas como bloques 3D en el tablero.

Fuente: Google Open Buildings v3 (confianza ≥ 0,75), la misma que cuenta las edificaciones expuestas (src/impacto.py),
pero aquí se guarda el contorno de cada una y no solo su centro. Se toman las que tienen el centro a ≤ 1 km del borde
de la zona inundable de 1 en 100 años (JRC), dentro de Tumbes y Piura, con la misma regla de anillos que impacto.py.

Altura: Open Buildings no trae altura en el Perú. Todas se dibujan de un piso; el tablero lo dice. Lo que muestran es
DÓNDE están las edificaciones y su tamaño, no cuántos pisos tienen.

Salidas (una por distrito, para que el tablero descargue solo lo que está en pantalla):
    dashboard/data/bloques/<ubigeo>.json   {"ubigeo","n","b":[[clase, prof_dm, area_m2, x0, y0, dx1, dy1, ...], ...]}
        clase 0 = dentro, 1 = 0–500 m, 2 = 500 m–1 km · prof_dm = profundidad JRC en decímetros (0 fuera)
        x, y en cienmilésimas de grado (~1,1 m); el primer vértice absoluto y los demás como diferencias.
    dashboard/data/bloques/indice.json      {ubigeo: {"n", "kb", "caja": [oeste, sur, este, norte]}}

Uso: python src/bloques_3d.py [--forzar]   (necesita data/exposicion/peligro_rp100.tif y distritos.geojson)
Como la exposición, se calcula una vez: sin --forzar no hace nada si ya existe bloques/indice.json.
"""
from __future__ import annotations

import json

import numpy as np

from config import DASH_DATA
from exposicion import CAJA, CARPETA as EXPO, VIDA, VIDA_CELDAS
from impacto import ANILLOS, clasificar_distancia, indices, metros, rasterizar_distritos

SALIDA = DASH_DATA / "bloques"
ESCALA = 100_000            # cienmilésimas de grado


def zona_rp100():
    """Profundidad JRC 1 en 100 años solo en Tumbes y Piura, distancia (m) al borde y distrito de cada píxel."""
    import rasterio
    from scipy import ndimage as ndi
    with rasterio.open(EXPO / "peligro_rp100.tif") as src:
        v, t = src.read(1).astype("float32"), src.transform
    dr, _ = rasterizar_distritos(t, v.shape)
    v[dr == 0] = 0
    mx, my = metros(t)
    dist = ndi.distance_transform_edt(~(v > 0), sampling=(my, mx)).astype("float32")
    return v, dist, dr, t


def edificaciones():
    """Contornos (WKB) de Open Buildings dentro de la caja de estudio."""
    import duckdb
    o, s, e, n = CAJA
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET enable_progress_bar=false;")
    archivos = [VIDA.format(c) for c in VIDA_CELDAS]
    # CAST(... AS BLOB): WKB tanto en DuckDB 1.x (sin extensión spatial) como en 2.x (tipo GEOMETRY nativo)
    return con.execute(f"""
        SELECT (bbox.xmin + bbox.xmax) / 2 AS lon, (bbox.ymin + bbox.ymax) / 2 AS lat, area_in_meters AS area_m2,
               CAST(geometry AS BLOB) AS wkb
        FROM read_parquet({archivos})
        WHERE bbox.xmax >= {o} AND bbox.xmin <= {e} AND bbox.ymax >= {s} AND bbox.ymin <= {n}
          AND bf_source = 'google' AND confidence >= 0.75""").df()


def anillo(geom) -> list[int]:
    """Anillo exterior simplificado (~0,5 m) en enteros: primer vértice absoluto y luego diferencias; sin repetir el cierre."""
    if geom.geom_type == "MultiPolygon":
        geom = max(geom.geoms, key=lambda g: g.area)
    g = geom.simplify(0.000005, preserve_topology=True)
    pts = np.round(np.asarray(g.exterior.coords)[:-1] * ESCALA).astype(np.int64)
    if len(pts) < 3:
        pts = np.round(np.asarray(geom.exterior.coords)[:-1] * ESCALA).astype(np.int64)
    d = np.vstack([pts[:1], np.diff(pts, axis=0)])
    return d.ravel().tolist()


def main(forzar: bool = False) -> None:
    import shapely
    if (SALIDA / "indice.json").exists() and not forzar:
        print("  bloques/ ya existe (usar --forzar para regenerar)")
        return
    v, dist, dr, t = zona_rp100()
    df = edificaciones()
    print(f"  Open Buildings en la caja: {len(df):,}")
    fil, col, ok = indices(df["lon"], df["lat"], t, v.shape)
    d = np.full(len(df), np.nan, dtype="float64"); d[ok] = dist[fil[ok], col[ok]]
    k = np.zeros(len(df), dtype=int); k[ok] = dr[fil[ok], col[ok]]
    prof = np.zeros(len(df), dtype="float32"); prof[ok] = v[fil[ok], col[ok]]
    clase = clasificar_distancia(d)
    sel = (clase != "fuera") & (k > 0)
    # orden fijo: DuckDB lee en paralelo y sin ordenar, el archivo cambiaría en git sin que cambien los datos
    df = df[sel].assign(clase=clase[sel], k=k[sel], prof=prof[sel]).sort_values(["lon", "lat"], kind="stable")
    print(f"  a ≤ 1 km de la zona de 1 en 100 años, en Tumbes y Piura: {len(df):,} "
          f"({', '.join(f'{a}: {int((df.clase == a).sum()):,}' for a in ANILLOS)})")
    geoms = shapely.from_wkb(df["wkb"].map(bytes).to_numpy())
    dist_geo = json.load(open(EXPO / "distritos.geojson", encoding="utf-8"))["features"]
    SALIDA.mkdir(parents=True, exist_ok=True)
    for viejo in SALIDA.glob("*.json"):
        viejo.unlink()
    cod = {a: i for i, a in enumerate(ANILLOS)}
    indice = {}
    for kk in sorted(df["k"].unique()):
        m = (df["k"] == kk).to_numpy()
        sub, gs = df[m], geoms[m]
        b = [[cod[c], int(round(p * 10)), int(round(a)), *anillo(g)]
             for c, p, a, g in zip(sub["clase"], sub["prof"], sub["area_m2"], gs)]
        ubigeo = dist_geo[kk - 1]["properties"]["ubigeo"]
        ruta = SALIDA / f"{ubigeo}.json"
        ruta.write_text(json.dumps({"ubigeo": ubigeo, "n": len(b), "b": b}, separators=(",", ":")), encoding="utf-8")
        x0, y0, x1, y1 = shapely.total_bounds(gs)
        indice[ubigeo] = {"n": len(b), "kb": ruta.stat().st_size // 1024,
                          "caja": [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]}
    (SALIDA / "indice.json").write_text(json.dumps(indice, separators=(",", ":")), encoding="utf-8")
    kb = sum(x["kb"] for x in indice.values())
    print(f"  bloques/: {len(indice)} distritos, {kb / 1024:.1f} MB en total, el mayor "
          f"{max(x['kb'] for x in indice.values())} KB")


if __name__ == "__main__":
    import sys
    main("--forzar" in sys.argv)

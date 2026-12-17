"""Paquete para QGIS: todas las capas del tablero en un solo GeoPackage, más el proyecto con estilos y la guía.

    dashboard/data/descargas/paquete_qgis_tumbes_piura.zip
        tumbes_piura.gpkg               capas (EPSG:4326), con los datos de la semana ya unidos a cada distrito
        tumbes_piura.qgz                proyecto de QGIS: estilos iguales al tablero, grupos y un diseño de impresión
                                        con Atlas por distrito (lo crea qgis/crear_proyecto.py, una vez, con QGIS)
        guia_primeros_pasos_qgis.pdf    guía para quien empieza (qgis/guia_primeros_pasos_qgis.pdf)
        LEEME.txt

Los nombres de capas y campos son fijos: el proyecto .qgz los busca por nombre. Si se cambian aquí, hay que volver
a correr qgis/crear_proyecto.py. Lo corre .github/workflows/paquete_qgis.yml después de «Base para el modelo» (lunes)
y de cada actualización de inundaciones, y publica el .zip en el release «paquete-qgis» reemplazando el anterior;
el .zip no se versiona (.gitignore). Necesita geopandas (requirements-inundaciones.txt; también viene con QGIS).

Uso: python src/paquete_qgis.py
"""
from __future__ import annotations

import json
import zipfile
from datetime import datetime, timedelta, timezone

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, shape

from config import DASH_DATA, DATA, RAIZ

QGIS = RAIZ / "qgis"
GPKG = QGIS / "tumbes_piura.gpkg"                       # copia de trabajo (no se versiona; ver .gitignore)
ZIP = DASH_DATA / "descargas" / "paquete_qgis_tumbes_piura.zip"
SRC = "EPSG:4326"

PROFUNDIDAD = {1: "hasta 0,5 m", 2: "0,5 a 1,5 m", 3: "1,5 a 3 m", 4: "más de 3 m"}
ANILLO = {"dentro": "Dentro de la zona inundable", "anillo_0_500m": "A 0–500 m", "anillo_500m_1km": "A 500 m–1 km"}
VIA = {"motorway": "Autopista", "trunk": "Troncal", "primary": "Primaria", "secondary": "Secundaria", "tertiary": "Terciaria"}

FUENTES = ("Fuentes: límites distritales y Censos Nacionales 2025, INEI · zona inundable: JRC CEMS-GloFAS (Comisión "
           "Europea, CC BY 4.0) · edificaciones: Google Open Buildings v3 (CC BY 4.0) · agua por radar: contiene datos "
           "modificados de Copernicus Sentinel · colegios: ESCALE (MINEDU) · salud: RENIPRESS (SUSALUD) · vías: "
           "© colaboradores de OpenStreetMap (ODbL) · probabilidad semanal: modelo del proyecto «Del censo a la alerta».")


def leer(nombre: str):
    ruta = DASH_DATA / nombre
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


def niveles(P: dict) -> dict:
    """Igual que el tablero (prioridad() de mapa2d.html): tercios si el mar está fuera del rango del entrenamiento."""
    F = (P.get("fases") or {}).get("umbrales") or {"atencion": 0.05, "alerta": 0.15}
    RE = P.get("rango_entrenamiento") or {}
    mar = next((d["senales"]["nino12"] for d in P["distritos"] if (d.get("senales") or {}).get("nino12") is not None), None)
    rel = bool(RE and mar is not None and mar > RE["nino12_max"])
    v = sorted(d["prob_h1"] for d in P["distritos"] if d.get("prob_h1") is not None)

    def q(t):                                            # igual que d3.quantileSorted
        i = (len(v) - 1) * t
        lo = int(i)
        return v[lo] + (v[lo + 1] - v[lo]) * (i - lo) if lo + 1 < len(v) else v[lo]
    c = (q(1 / 3), q(2 / 3))
    if rel:
        nom = ["Más alta", "Media", "Más baja"]
        f = lambda x: 1 if x >= c[1] else 2 if x >= c[0] else 3          # noqa: E731
        modo = (f"Tercios de probabilidad: el mar (Niño 1+2 = {mar:.1f} °C) está fuera del rango con que se entrenó "
                f"el modelo (hasta {RE['nino12_max']} °C). Vale el orden entre distritos, no el valor exacto.")
    else:
        nom = ["Alerta", "Atención", "Normal"]
        f = lambda x: 1 if x >= F["alerta"] else 2 if x >= F["atencion"] else 3   # noqa: E731
        modo = f"Fases del modelo: alerta ≥ {F['alerta']:.0%}, atención ≥ {F['atencion']:.0%}."
    return {"orden": f, "nombres": nom, "modo": modo}


def clase_prof(p: float) -> int:
    """Mismos cortes que la zona inundable de JRC (PROFUNDIDAD)."""
    return 1 if p <= 0.5 else 2 if p <= 1.5 else 3 if p <= 3 else 4


def edificaciones_profundidad() -> gpd.GeoDataFrame | None:
    """Cada edificación dentro de la zona de 1 en 100 años, con la profundidad del agua en ese punto.

    Sale de dashboard/data/bloques/<ubigeo>.json (src/bloques_3d.py): [clase, prof_dm, area_m2, x0, y0, dx1, dy1, ...]
    en cienmilésimas de grado; clase 0 = dentro. El punto es el centro de los vértices del contorno. La profundidad
    es la de la celda de JRC (~90 m) donde cae la edificación: un valor de la zona, no una medida de esa casa.
    """
    carpeta = DASH_DATA / "bloques"
    if not (carpeta / "indice.json").exists():
        return None
    filas = []
    for f in sorted(carpeta.glob("*.json")):
        if f.name == "indice.json":
            continue
        u = f.stem
        for b in json.loads(f.read_text(encoding="utf-8"))["b"]:
            if b[0] != 0 or b[1] <= 0:
                continue
            xs, ys, x, y = [], [], 0, 0
            for i in range(3, len(b) - 1, 2):
                x += b[i]
                y += b[i + 1]
                xs.append(x)
                ys.append(y)
            p = b[1] / 10
            c = clase_prof(p)
            filas.append((u, round(p, 1), c, PROFUNDIDAD[c], b[2], sum(xs) / len(xs) / 1e5, sum(ys) / len(ys) / 1e5))
    if not filas:
        return None
    df = pd.DataFrame(filas, columns=["ubigeo", "prof_m", "clase_prof", "profundidad", "area_m2", "lon", "lat"])
    return gpd.GeoDataFrame(df.drop(columns=["lon", "lat"]), geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs=SRC)


EDIF_PROF = {1: "edif_agua_hasta_0_5m", 2: "edif_agua_0_5_a_1_5m", 3: "edif_agua_1_5_a_3m", 4: "edif_agua_mas_3m"}


def distritos(edif: gpd.GeoDataFrame | None = None) -> gpd.GeoDataFrame:
    g = gpd.read_file(DASH_DATA / "distritos_tumbes_piura.geojson")[["ubigeo", "departamento", "provincia", "distrito", "geometry"]]
    IN, P, CEN, PR = leer("inundacion.json"), leer("prediccion_semanal.json"), leer("viviendas_censo.json"), leer("prioridades.json")
    filas = {}
    for clave in ("rp100", "rp10"):
        s = "_100" if clave == "rp100" else "_10"
        for d in IN["eventos"][clave]["distritos"]:
            if not d.get("ubigeo"):
                continue
            r = filas.setdefault(d["ubigeo"], {})
            r[f"km2_inundable{s}"] = d["km2"]
            r[f"personas_worldpop{s}"] = d["personas"]
            r[f"edificaciones{s}"] = d["edificaciones"]
            if clave == "rp100":
                r.update(colegios_dentro_100=d.get("colegios_dentro", 0), colegios_500m_100=d.get("colegios_anillo_0_500m", 0),
                         salud_dentro_100=d.get("salud_dentro", 0), salud_500m_100=d.get("salud_anillo_0_500m", 0))
        for d in ((CEN or {}).get("escenarios", {}).get(clave) or {}).get("distritos", []):
            r = filas.setdefault(d["ubigeo"], {})
            r[f"viviendas_censo{s}"] = d.get("viviendas")
            r[f"personas_censo{s}"] = d.get("personas")
            if clave == "rp100":
                r["viv_precarias_100"] = d.get("precarias")
                r["pct_ninos_mayores_100"] = d.get("pct_fragiles")
    for u, d in ((PR or {}).get("distritos") or {}).items():
        filas.setdefault(u, {})["pobreza_pct"] = d.get("pobreza_pct")
    if edif is not None:
        cuenta = edif.groupby(["ubigeo", "clase_prof"]).size()
        for (u, c), n in cuenta.items():
            filas.setdefault(u, {})[EDIF_PROF[c]] = int(n)
        for u, r in filas.items():
            r["edif_agua_mas_1_5m"] = r.get(EDIF_PROF[3], 0) + r.get(EDIF_PROF[4], 0)
    if P and P.get("distritos"):
        N = niveles(P)
        per = {u: (r.get("personas_censo_100") or 0) for u, r in filas.items()}
        orden = sorted((d for d in P["distritos"] if d["prob_h1"] * per.get(d["ubigeo"], 0) > 0),
                       key=lambda d: -d["prob_h1"] * per.get(d["ubigeo"], 0))
        puesto = {d["ubigeo"]: i + 1 for i, d in enumerate(orden)}
        sem = (P.get("semana_objetivo") or {}).get("h1") or P.get("semana_base")
        sem = "/".join(reversed(sem[:10].split("-"))) if sem else None          # 14/12/2026
        for d in P["distritos"]:
            o = N["orden"](d["prob_h1"])
            filas.setdefault(d["ubigeo"], {}).update(
                prob_semana=round(d["prob_h1"], 4), prob_pct=round(100 * d["prob_h1"]),
                nivel_orden=o, nivel=N["nombres"][o - 1], puesto_prioridad=puesto.get(d["ubigeo"]),
                semana=sem, como_leer_nivel=N["modo"])
    extra = pd.DataFrame.from_dict(filas, orient="index").rename_axis("ubigeo").reset_index()
    g = g.merge(extra, on="ubigeo", how="left")
    for c in g.columns:
        if c.startswith(("km2", "personas", "edificaciones", "viviendas", "colegios", "salud", "viv_", "edif_")):
            g[c] = g[c].fillna(0)
    return g


def zona(nombre: str, radar: bool) -> gpd.GeoDataFrame | None:
    ruta = DASH_DATA / nombre
    if not ruta.exists():
        return None
    g = gpd.read_file(ruta)
    if radar:
        return g.assign(tipo="agua vista por radar")[["tipo", "geometry"]]
    return g.assign(clase=g["c"].astype(int), profundidad=g["c"].astype(int).map(PROFUNDIDAD))[["clase", "profundidad", "geometry"]]


def locales(lista: str, total: str, campos: list[str]) -> gpd.GeoDataFrame:
    """Todos los colegios o establecimientos de salud, con su situación frente a la zona de 1 en 100 años."""
    IN = leer("inundacion.json")["eventos"]["rp100"]
    cerca = {(x["nombre"], round(x["lat"], 4), round(x["lon"], 4)): x for x in IN.get(lista, [])}
    filas = []
    for x in leer(total):
        c = cerca.get((x["nombre"], round(x["lat"], 4), round(x["lon"], 4)), {})
        filas.append({**{k: x.get(k) for k in campos}, "situacion": ANILLO.get(c.get("clase"), "Fuera (a más de 1 km)"),
                      "situacion_orden": {"dentro": 1, "anillo_0_500m": 2, "anillo_500m_1km": 3}.get(c.get("clase"), 4),
                      "dist_borde_m": c.get("dist_m"), "geometry": Point(x["lon"], x["lat"])})
    return gpd.GeoDataFrame(filas, crs=SRC)


def noticias() -> gpd.GeoDataFrame | None:
    E = leer("eventos_reportados.json")
    if not E:
        return None
    filas = [{"fecha": x["fecha"], "lugar": x["lugar"], "distrito": x["distrito"], "provincia": x["provincia"], "tipo": x["tipo"],
              "titulo": x.get("titulo"), "radar": (x.get("radar") or {}).get("veredicto"), "precision": x.get("precision"),
              "enlace": ((x.get("articulos") or [{}])[0]).get("url"), "geometry": Point(x["lon"], x["lat"])} for x in E["eventos"]]
    return gpd.GeoDataFrame(filas, crs=SRC)


def vias() -> gpd.GeoDataFrame | None:
    ruta = DATA / "exposicion" / "vias.geojson"
    if not ruta.exists():
        return None
    g = gpd.read_file(ruta)
    g["tipo"] = g["tipo"].map(VIA).fillna(g["tipo"])
    g["geometry"] = g.geometry.simplify(0.00005)                    # ~5 m: sin cambio visible, archivo más liviano
    return g[["tipo", "nombre", "ref", "puente", "geometry"]]


def departamentos() -> gpd.GeoDataFrame:
    g = json.loads((DASH_DATA / "departamentos.geojson").read_text(encoding="utf-8"))
    fs = [{"departamento": f["properties"]["NOMBDEP"].title(), "geometry": shape(f["geometry"])}
          for f in g["features"] if f["properties"]["NOMBDEP"] in ("TUMBES", "PIURA")]
    return gpd.GeoDataFrame(fs, crs=SRC)


def capas() -> dict[str, gpd.GeoDataFrame | None]:
    prov = gpd.read_file(DATA / "provincias.geojson")
    edif = edificaciones_profundidad()
    if edif is not None:
        nombres = gpd.read_file(DASH_DATA / "distritos_tumbes_piura.geojson")[["ubigeo", "distrito"]]
        edif = edif.merge(nombres, on="ubigeo", how="left")[["ubigeo", "distrito", "prof_m", "clase_prof", "profundidad",
                                                              "area_m2", "geometry"]]
    return {
        "distritos": distritos(edif),
        "edificaciones_profundidad": edif,
        "zona_inundable_100": zona("capa_rp100.geojson", False),
        "zona_inundable_10": zona("capa_rp10.geojson", False),
        "agua_radar_2017": zona("capa_2017.geojson", True),
        "agua_radar_2023": zona("capa_2023.geojson", True),
        "agua_radar_reciente": zona("capa_vivo.geojson", True),
        "colegios": locales("colegios_lista", "colegios_tumbes_piura.json", ["nombre", "nivel", "alumnos", "distrito"]),
        "salud": locales("salud_lista", "salud_tumbes_piura.json", ["nombre", "tipo", "distrito"]),
        "inundaciones_reportadas": noticias(),
        "vias": vias(),
        "provincias": prov[prov["departamento"].str.upper().isin(["TUMBES", "PIURA"])][["provincia", "departamento", "geometry"]],
        "departamentos": departamentos(),
        "area_estudio": gpd.read_file(DASH_DATA / "area_estudio.geojson")[["nombre", "geometry"]],
    }


def leeme(semana: str | None) -> str:
    hoy = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%d/%m/%Y")
    return f"""PAQUETE PARA QGIS · Inundaciones en Tumbes y Piura
Generado el {hoy}{f' · probabilidad para la semana del {semana}' if semana else ''}
Proyecto «Del censo a la alerta»: https://maykolramirez.github.io/FENOMENO-PREDI/

CÓMO ABRIRLO
1. Descomprima toda la carpeta (no abra los archivos desde dentro del .zip).
2. Haga doble clic en tumbes_piura.qgz. Se abre QGIS con el mapa armado.
   Los dos archivos (.qgz y .gpkg) deben quedar juntos en la misma carpeta.
3. Para empezar, lea guia_primeros_pasos_qgis.pdf.

QUÉ TRAE tumbes_piura.gpkg (coordenadas geográficas WGS 84, EPSG:4326;
para medir áreas o distancias use UTM 17S, EPSG:32717)
- distritos: los 78 distritos del INEI con la probabilidad de emergencia de la
  semana (prob_semana, nivel, puesto_prioridad), población y viviendas censadas en
  la zona inundable (Censos 2025), edificaciones, colegios y salud expuestos.
  Los campos edif_agua_* cuentan las edificaciones dentro de la zona de 1 en 100 años
  según la profundidad del agua donde están (hasta 0,5 m; 0,5 a 1,5 m; 1,5 a 3 m;
  más de 3 m; y edif_agua_mas_1_5m, la suma de las dos últimas).
- edificaciones_profundidad: cada una de esas edificaciones como punto, con prof_m.
  Con más de 1,5 m de agua, una casa de un piso no deja un lugar seco donde refugiarse.
  La profundidad es la de la zona (celdas de ~90 m de JRC), no una medida de cada casa.
- zona_inundable_100 y zona_inundable_10: zona inundable de JRC por profundidad.
- agua_radar_2017, agua_radar_2023, agua_radar_reciente: agua vista por Sentinel-1.
- colegios y salud: todos los locales, con su situación frente a la zona de 1 en 100 años.
- inundaciones_reportadas: noticias georreferenciadas por el proyecto.
- vias, provincias, departamentos, area_estudio.

CÓMO LEER LAS CIFRAS
- «Expuesto» no es «afectado»: la zona inundable es un escenario, no un pronóstico.
- La probabilidad semanal vale para ordenar distritos. Cuando el mar está fuera del
  rango del entrenamiento, el campo «nivel» muestra tercios (más alta, media, más baja).
- La zona de JRC no considera defensas ribereñas.

FUENTES (cítelas en cada mapa que publique)
{FUENTES}
"""


def main() -> None:
    QGIS.mkdir(exist_ok=True)
    GPKG.unlink(missing_ok=True)
    resumen = []
    for nombre, g in capas().items():
        if g is None or not len(g):
            continue
        g = g.set_crs(SRC, allow_override=True)
        g.to_file(GPKG, layer=nombre, driver="GPKG")
        resumen.append(f"{nombre} ({len(g)})")
    print("  " + GPKG.name + ": " + ", ".join(resumen))
    d = gpd.read_file(GPKG, layer="distritos")
    semana = d["semana"].dropna().iloc[0] if "semana" in d and d["semana"].notna().any() else None
    ZIP.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(GPKG, "tumbes_piura/tumbes_piura.gpkg")
        for n in ("tumbes_piura.qgz", "guia_primeros_pasos_qgis.pdf"):
            if (QGIS / n).exists():
                z.write(QGIS / n, f"tumbes_piura/{n}")
            else:
                print(f"  aviso: falta qgis/{n}")
        z.writestr("tumbes_piura/LEEME.txt", leeme(semana))
    print(f"  {ZIP.name}: {ZIP.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

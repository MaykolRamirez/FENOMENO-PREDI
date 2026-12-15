"""¿Acertamos? Lo que predijo el modelo por plazo frente a lo que registró después el SINPAD.

Dos partes, que el tablero muestra por separado y nunca mezcla:

    prospectivo     las predicciones guardadas cada lunes en data/prospectivo/predicciones.csv (registro_prospectivo.py),
                    comparadas con el SINPAD en cuanto este publica esas semanas. Es la prueba sin ninguna fuga.
    retrospectivo   la validación 2008-2025 del modelo (cada año predicho con un modelo que no lo vio,
                    data/modelo/resultados_plazo/). Es un techo: usa lluvia y caudal de reanálisis (doc 3.6).

Medida principal, fácil de leer: si cada semana de temporada (enero-abril) se hubiera atendido a los 10 distritos con
mayor probabilidad, ¿qué parte de las emergencias habría estado en esa lista? Se compara con la historia del distrito
(climatología distrito y mes) y con elegir 10 al azar. Además, PR-AUC por año.

Solo usa la biblioteca estándar: corre igual en GitHub Actions y en cualquier computadora.
Salida: dashboard/data/acertamos.json
"""
from __future__ import annotations

import csv
import gzip
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config import DASH_DATA, DATA  # noqa: E402

PLAZO = DATA / "modelo" / "resultados_plazo"
SINPAD = DATA / "modelo" / "sinpad" / "sinpad_semanal.csv"
BASE = DATA / "modelo" / "base_distrito_semana.csv"
REGISTRO = DATA / "prospectivo" / "predicciones.csv"
SALIDA = DASH_DATA / "acertamos.json"

MODELO = "logística con aviso, calibrada"       # el que publica el tablero (prediccion_semanal.CALIBRADO)
CLIM = "climatología distrito y mes"
TOP = 10
MESES = {1, 2, 3, 4}                              # temporada de lluvias
TEMPORADAS = (2017, 2023, 2024, 2025)            # semana a semana en el tablero


def pr_auc(p: list[float], y: list[int]) -> float | None:
    """Precisión promedio (PR-AUC), igual que sklearn.metrics.average_precision_score (empates por umbral)."""
    pos = sum(y)
    if not pos:
        return None
    pares = sorted(zip(p, y), key=lambda t: -t[0])
    ap, tp, n, i = 0.0, 0, 0, 0
    while i < len(pares):
        j, tp_bloque = i, 0
        while j < len(pares) and pares[j][0] == pares[i][0]:
            tp_bloque += pares[j][1]
            j += 1
        n += j - i
        tp += tp_bloque
        ap += (tp / n) * tp_bloque / pos
        i = j
    return round(ap, 4)


def captura(filas: list[dict], col: str) -> tuple[int, int]:
    """Emergencias de la temporada que caían en los TOP distritos de mayor probabilidad de su semana."""
    sem = defaultdict(list)
    for f in filas:
        sem[f["semana"]].append(f)
    tot = hit = 0
    for fs in sem.values():
        orden = sorted(fs, key=lambda f: (-f[col], f["clave"]))
        tot += sum(f["y"] for f in fs)
        hit += sum(f["y"] for f in orden[:TOP])
    return hit, tot


def tope(filas: list[dict]) -> int:
    """Lo máximo que puede contener una lista de TOP por semana: en una semana con 40 distritos afectados, solo 10."""
    sem = defaultdict(int)
    for f in filas:
        sem[f["semana"]] += f["y"]
    return sum(min(TOP, n) for n in sem.values())


def retrospectivo() -> dict:
    # PR-AUC por año, el mismo archivo que usa el tablero para «gana en x de 18 años»
    anual = defaultdict(dict)
    with open(PLAZO / "metricas_por_anio.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["modelo"] in (MODELO, CLIM) and r["h"] in ("1", "2"):
                d = anual[int(r["anio"])].setdefault(f"h{r['h']}", {"tasa": round(float(r["tasa"]), 4)})
                d["modelo" if r["modelo"] == MODELO else "clim"] = round(float(r["pr_auc"]), 4)
    # predicciones fuera de muestra, h = 1, solo enero-abril
    pred = {}
    with gzip.open(PLAZO / "predicciones_validacion.csv.gz", "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["h"] != "1" or r["modelo"] not in (MODELO, CLIM) or int(r["semana_obj"][5:7]) not in MESES:
                continue
            k = (r["clave"], r["semana_obj"])
            d = pred.setdefault(k, {"clave": r["clave"], "semana": r["semana_obj"], "y": int(float(r["y"]))})
            d["p" if r["modelo"] == MODELO else "c"] = float(r["p"])
    filas = [d for d in pred.values() if "p" in d and "c" in d]
    por_anio = defaultdict(list)
    for d in filas:
        por_anio[int(d["semana"][:4])].append(d)
    anios = []
    for a in sorted(por_anio):
        fs = por_anio[a]
        hm, tot = captura(fs, "p")
        hc, _ = captura(fs, "c")
        n_dist = len({d["clave"] for d in fs})
        anios.append({"anio": a, "emergencias": tot, "top_max": tope(fs), "top_modelo": hm, "top_clim": hc,
                      "top_azar": round(tot * TOP / n_dist, 1), **anual.get(a, {})})
    total = {k: sum(x[k] for x in anios) for k in ("emergencias", "top_max", "top_modelo", "top_clim", "top_azar")}
    semanas = {}
    for a in TEMPORADAS:
        sem = defaultdict(list)
        for d in por_anio.get(a, []):
            sem[d["semana"]].append(d)
        semanas[str(a)] = [{"semana": s, "emergencias": captura(fs, "p")[1], "modelo": captura(fs, "p")[0],
                            "clim": captura(fs, "c")[0]} for s, fs in sorted(sem.items())]
    gana = {h: [sum(1 for x in anios if h in x and x[h]["modelo"] > x[h]["clim"]), sum(1 for x in anios if h in x)]
            for h in ("h1", "h2")}
    return {"plazo": 1, "top": TOP, "meses": sorted(MESES), "n_distritos": max(len({d["clave"] for d in v}) for v in por_anio.values()),
            "anios": anios, "total": total, "gana_pr_auc": gana, "temporadas": semanas}


def prospectivo() -> dict:
    """Las predicciones registradas frente al SINPAD de las semanas que ya están publicadas."""
    if not REGISTRO.exists():
        return {"registros": [], "evaluables": 0}
    with open(REGISTRO, encoding="utf-8") as f:
        reg = list(csv.DictReader(f))
    with open(SINPAD, encoding="utf-8") as f:
        s = list(csv.DictReader(f))
    hasta = max(r["semana"] for r in s)
    ev = defaultdict(float)
    for r in s:
        ev[(r["clave"], r["semana"])] += float(r["eventos"] or 0)
    clave = {}
    with open(BASE, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            clave.setdefault(r["ubigeo"], r["clave"])
            if len(clave) >= 78:
                break
    grupos = defaultdict(list)
    for r in reg:
        grupos[(r["semana_base"], r["registrado_utc"], r["huella_modelo"])].append(r)
    registros = [{"semana_base": sb, "registrado_utc": ru, "huella_modelo": hu,
                  "semanas_objetivo": sorted({r["semana_objetivo"] for r in rs}), "distritos": len({r["ubigeo"] for r in rs}),
                  "fuera_de_rango": rs[0].get("fuera_de_rango") or ""} for (sb, ru, hu), rs in sorted(grupos.items())]
    evaluables = [r for r in reg if r["semana_objetivo"] <= hasta and r["climatologia"] not in ("", None)]
    por_plazo = []
    for h in ("1", "2", "3", "4"):
        fs = [{"clave": clave.get(r["ubigeo"]), "semana": r["semana_objetivo"], "p": float(r["prob"]),
               "c": float(r["climatologia"]), "y": int(ev.get((clave.get(r["ubigeo"]), r["semana_objetivo"]), 0) > 0)}
              for r in evaluables if r["h"] == h]
        if not fs:
            continue
        hm, tot = captura(fs, "p")
        hc, _ = captura(fs, "c")
        por_plazo.append({"h": int(h), "n": len(fs), "emergencias": tot, "top_max": tope(fs), "top_modelo": hm, "top_clim": hc,
                          "pr_auc_modelo": pr_auc([x["p"] for x in fs], [x["y"] for x in fs]),
                          "pr_auc_clim": pr_auc([x["c"] for x in fs], [x["y"] for x in fs])})
    return {"registros": registros, "predicciones": len(reg), "sinpad_hasta": hasta,
            "primera_semana_objetivo": min((r["semana_objetivo"] for r in reg), default=None),
            "evaluables": len(evaluables), "por_plazo": por_plazo}


def main() -> None:
    out = {"generado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"), "modelo": MODELO,
           "prospectivo": prospectivo(), "retrospectivo": retrospectivo()}
    SALIDA.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    t, p = out["retrospectivo"]["total"], out["prospectivo"]
    print(f"  {SALIDA.name}: retrospectivo {t['top_modelo']}/{t['emergencias']} emergencias en los {TOP} primeros "
          f"(historia {t['top_clim']}, azar {t['top_azar']:.0f}); prospectivo {p['evaluables']} de {p['predicciones']} evaluables")


if __name__ == "__main__":
    main()

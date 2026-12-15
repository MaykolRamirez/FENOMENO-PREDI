"""Prueba prospectiva: guarda cada semana las predicciones ANTES de que ocurra lo que predicen.

Es la única prueba sin ninguna fuga de información posible (docs/3_validacion/3.7_MEJORAS_TRAS_EL_TEST.md): las
predicciones quedan en git con su fecha y la huella (SHA-256) del código del modelo, así que nadie puede cambiarlas
después. Cuando el SINPAD publique las emergencias de la temporada (enero-abril 2027), se comparan con lo que pasó.

    registrar   lee dashboard/data/prediccion_semanal.json y dashboard/data/riesgo.json y agrega una fila por distrito
                y plazo a data/prospectivo/predicciones.csv (si esa semana base ya está registrada, no hace nada)
    --evaluar   compara las predicciones registradas con el SINPAD (data/modelo/sinpad/sinpad_semanal.csv) en las
                semanas que ya tienen dato, frente a la climatología registrada en el mismo momento

Regla para que la prueba valga: no cambiar src/prediccion_semanal.py ni src/modelo_inundacion.py entre enero y abril de
2027. Si cambian, la huella cambia y la evaluación lo separa.
Uso: python src/registro_prospectivo.py [--evaluar]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from config import DASH_DATA, DATA  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = DATA / "prospectivo"
REGISTRO = CARPETA / "predicciones.csv"
CODIGO = [RAIZ / "src" / "prediccion_semanal.py", RAIZ / "src" / "modelo_inundacion.py"]


def huella() -> str:
    h = hashlib.sha256()
    for f in CODIGO:
        h.update(f.read_bytes().replace(b"\r\n", b"\n"))      # igual en Windows y en GitHub Actions
    return h.hexdigest()[:16]


def plano(x: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().upper() if c.isalnum())


def climatologia() -> dict[tuple[str, int], float]:
    """Referencia contra la que se mide el modelo: la «climatología distrito y mes» de prediccion_semanal.con_historia,
    con todas las semanas etiquetadas (INICIO a FIN_ETIQUETA). Es la frecuencia de semanas con emergencia del distrito
    en ese mes, mezclada mitad y mitad con la del mes en toda la región. Se calcula aquí porque prediccion_semanal.json
    dejó de traer clim_h1..4 (sincronización del 14/12/2026) y no se toca el modelo para no cambiar su huella.
    Solo usa el SINPAD hasta 2025: no sabe nada de las semanas que se predicen."""
    from prediccion_semanal import BASE, FIN_ETIQUETA, INICIO, SINPAD
    b = pd.read_csv(BASE, usecols=["clave", "ubigeo", "semana"], parse_dates=["semana"], dtype={"ubigeo": str})
    b = b[(b.semana >= INICIO) & (b.semana <= FIN_ETIQUETA)]
    s = pd.read_csv(SINPAD, parse_dates=["semana"]).groupby(["clave", "semana"])["eventos"].sum().reset_index()
    b = b.merge(s, on=["clave", "semana"], how="left")
    b["y"] = (b.eventos.fillna(0) > 0).astype(float)
    b["mes"] = b.semana.dt.month
    mes = b.groupby("mes")["y"].mean()
    return {(u, int(m)): round(0.5 * v + 0.5 * float(mes[m]), 5) for (u, m), v in b.groupby(["ubigeo", "mes"])["y"].mean().items()}


def fuera_de_rango(semana_base: str, rango: dict | None) -> str:
    """Niño 1+2 de la semana base frente al mayor que vio el modelo al entrenarse (rango_entrenamiento del JSON)."""
    if not rango:
        return ""
    from prediccion_semanal import BASE
    b = pd.read_csv(BASE, usecols=["semana", "nino12"])
    v = b.loc[b.semana == str(semana_base)[:10], "nino12"].dropna()
    if v.empty or float(v.max()) <= float(rango["nino12_max"]):
        return ""
    return f"Niño 1+2 (°C de anomalía): {float(v.max()):.2f} > {rango['nino12_max']} ({rango.get('nino12_max_anio')})"


def filas(clim: dict[tuple[str, int], float]) -> pd.DataFrame:
    p = json.loads((DASH_DATA / "prediccion_semanal.json").read_text(encoding="utf-8"))
    r = json.loads((DASH_DATA / "riesgo.json").read_text(encoding="utf-8"))
    riesgo = {plano(d["departamento"]) + plano(d["provincia"]) + plano(d["distrito"]): d for d in r["distritos_hoy"]}
    ahora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    fuera = "; ".join(v["variable"] for v in p.get("fuera_de_rango", [])) or \
        fuera_de_rango(p["semana_base"], p.get("rango_entrenamiento"))
    out = []
    for d in p["distritos"]:
        rr = riesgo.get(plano(d["departamento"]) + plano(d["provincia"]) + plano(d["distrito"]), {})
        for h in (1, 2, 3, 4):
            obj = p["semana_objetivo"][f"h{h}"]
            out.append({"registrado_utc": ahora, "huella_modelo": huella(), "semana_base": p["semana_base"],
                        "semana_datos": p.get("semana_datos"), "h": h, "semana_objetivo": obj,
                        "ubigeo": d["ubigeo"], "departamento": d["departamento"], "provincia": d["provincia"],
                        "distrito": d["distrito"], "prob": d[f"prob_h{h}"],
                        "climatologia": d.get(f"clim_h{h}", clim.get((str(d["ubigeo"]), int(obj[5:7])))),
                        "riesgo_4_semanas": rr.get("riesgo"), "alerta_4_semanas": rr.get("alerta"),
                        "semana_riesgo_4_semanas": r.get("semana_actual"), "fuera_de_rango": fuera})
    return pd.DataFrame(out)


def completar(viejo: pd.DataFrame, clim: dict[tuple[str, int], float]) -> int:
    """Rellena la climatología que quedó vacía en registros ya guardados (la del 15/12/2026). Es válido: la climatología
    solo usa el SINPAD 2003-2025, así que es la misma que se habría calculado el día del registro. No toca prob."""
    falta = viejo.climatologia.isna()
    viejo.loc[falta, "climatologia"] = [clim.get((u, int(str(o)[5:7])))
                                        for u, o in zip(viejo.ubigeo[falta], viejo.semana_objetivo[falta])]
    return int(falta.sum())


def registrar() -> None:
    CARPETA.mkdir(parents=True, exist_ok=True)
    clim = climatologia()
    nuevo = filas(clim)
    if REGISTRO.exists():
        viejo = pd.read_csv(REGISTRO, dtype={"ubigeo": str})
        n = completar(viejo, clim)
        if n:
            print(f"Climatología completada en {n:,} predicciones ya registradas")
        ya = set(zip(viejo.semana_base, viejo.huella_modelo))
        if (nuevo.semana_base.iloc[0], nuevo.huella_modelo.iloc[0]) in ya:
            print(f"Semana base {nuevo.semana_base.iloc[0]} ya registrada con este modelo: sin predicciones nuevas")
            if n:
                viejo.to_csv(REGISTRO, index=False)
            return
        nuevo = pd.concat([viejo, nuevo], ignore_index=True)
    if nuevo.climatologia.isna().any():
        raise SystemExit("Hay predicciones sin climatología: sin ella la prueba prospectiva no se puede evaluar")
    nuevo.to_csv(REGISTRO, index=False)
    print(f"Registradas {len(nuevo):,} predicciones (semana base {nuevo.semana_base.iloc[-1]}, modelo {huella()})")


def evaluar() -> dict:
    from sklearn.metrics import average_precision_score, brier_score_loss
    from etiqueta_sinpad import normal
    reg = pd.read_csv(REGISTRO, dtype={"ubigeo": str}, parse_dates=["semana_objetivo"])
    s = pd.read_csv(DATA / "modelo" / "sinpad" / "sinpad_semanal.csv", parse_dates=["semana"])
    reg["clave"] = (reg.departamento.map(plano) + reg.distrito.map(plano))
    reg["prov_n"] = reg.provincia.map(normal)
    reg = reg.merge(s[["clave", "prov_n", "semana", "eventos"]].rename(columns={"semana": "semana_objetivo"}),
                    on=["clave", "prov_n", "semana_objetivo"], how="left")
    hay = reg.semana_objetivo <= s.semana.max()
    reg = reg[hay].assign(y=lambda d: (d.eventos.fillna(0) > 0).astype(int))
    out = {"semanas_con_dato_hasta": str(s.semana.max().date()), "predicciones_evaluables": len(reg)}
    for (h, hu), d in reg.groupby(["h", "huella_modelo"]):
        if d.y.sum() == 0:
            out[f"h{h}_{hu}"] = {"n": len(d), "positivos": 0}
            continue
        out[f"h{h}_{hu}"] = {"n": len(d), "positivos": int(d.y.sum()),
                             "pr_auc_modelo": round(average_precision_score(d.y, d.prob), 4),
                             "pr_auc_climatologia": round(average_precision_score(d.y, d.climatologia), 4),
                             "brier_modelo": round(brier_score_loss(d.y, d.prob), 4),
                             "brier_climatologia": round(brier_score_loss(d.y, d.climatologia), 4)}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--evaluar", action="store_true")
    evaluar() if ap.parse_args().evaluar else registrar()

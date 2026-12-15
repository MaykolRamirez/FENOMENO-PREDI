"""La pestaña «¿Acertamos?» compara bien: cifras coherentes con la validación y PR-AUC igual a la de sklearn."""
import json

import pytest
from sklearn.metrics import average_precision_score

import acertamos as ac


@pytest.fixture(scope="module")
def retro():
    return ac.retrospectivo()


def test_pr_auc_igual_a_sklearn():
    p = [0.9, 0.8, 0.8, 0.5, 0.3, 0.3, 0.1, 0.05]
    y = [1, 0, 1, 0, 1, 0, 0, 0]
    assert ac.pr_auc(p, y) == pytest.approx(average_precision_score(y, p), abs=1e-4)
    assert ac.pr_auc([0.2, 0.1], [0, 0]) is None


def test_captura_y_tope():
    filas = [{"clave": f"D{i}", "semana": "s1", "p": 1 - i / 20, "c": i / 20, "y": int(i < 12)} for i in range(20)]
    assert ac.captura(filas, "p") == (ac.TOP, 12)          # el modelo pone arriba a los 12 con emergencia: caben 10
    assert ac.tope(filas) == ac.TOP
    assert ac.captura(filas, "c")[0] == 2                   # la referencia invertida solo atrapa 2


def test_retrospectivo_coherente(retro):
    assert [a["anio"] for a in retro["anios"]] == list(range(2008, 2026))
    for a in retro["anios"]:
        assert 0 <= a["top_modelo"] <= a["top_max"] <= a["emergencias"]
        assert 0 <= a["top_clim"] <= a["top_max"]
    t = retro["total"]
    assert t["emergencias"] > 1000 and t["top_azar"] < t["top_clim"]
    # el mismo «gana en x de 18 años» que ya muestra el tablero (prediccion_semanal.json)
    p = json.load(open(ac.DASH_DATA / "prediccion_semanal.json", encoding="utf-8"))
    h1 = next(c for c in p["calidad_por_plazo"] if c["h"] == 1)
    assert retro["gana_pr_auc"]["h1"] == [h1["anios_que_gana"], h1["anios"]]


def test_prospectivo_no_evalua_sin_sinpad():
    p = ac.prospectivo()
    assert p["predicciones"] >= 624
    assert all(r["distritos"] == 78 for r in p["registros"])
    if p["evaluables"] == 0:
        assert p["por_plazo"] == []

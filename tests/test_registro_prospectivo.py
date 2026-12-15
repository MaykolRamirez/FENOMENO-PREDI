"""La prueba prospectiva 2027 solo vale si cada predicción guardada trae su climatología de referencia."""
import pandas as pd
import pytest

import registro_prospectivo as rp


@pytest.fixture(scope="module")
def clim():
    return rp.climatologia()


def test_climatologia_cubre_78_distritos_y_12_meses(clim):
    assert len({u for u, _ in clim}) == 78
    assert {m for _, m in clim} == set(range(1, 13))
    assert all(0 <= v <= 1 for v in clim.values())
    # temporada de lluvias (enero-abril) más alta que la seca (julio-octubre) en el promedio de los distritos
    media = lambda ms: sum(v for (_, m), v in clim.items() if m in ms) / sum(1 for (_, m) in clim if m in ms)
    assert media({1, 2, 3, 4}) > media({7, 8, 9, 10})


def test_registro_sin_huecos_de_climatologia(clim):
    reg = pd.read_csv(rp.REGISTRO, dtype={"ubigeo": str})
    rp.completar(reg, clim)
    assert reg.climatologia.notna().all()


def test_fuera_de_rango_detecta_nino_alto():
    base = pd.read_csv(rp.DATA / "modelo" / "base_distrito_semana.csv", usecols=["semana", "nino12"]).dropna()
    alta = base.sort_values("nino12").semana.iloc[-1]
    assert rp.fuera_de_rango(alta, {"nino12_max": -99, "nino12_max_anio": 2023}).startswith("Niño 1+2")
    assert rp.fuera_de_rango(alta, {"nino12_max": 99, "nino12_max_anio": 2023}) == ""
    assert rp.fuera_de_rango(alta, None) == ""

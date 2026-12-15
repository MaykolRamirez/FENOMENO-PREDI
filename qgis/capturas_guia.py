"""Capturas de pantalla reales para la guía de primeros pasos (qgis/guia/*.png).

Abre QGIS con un perfil temporal (no toca la configuración de quien lo corre), carga el proyecto, guarda capturas de
la ventana en cada paso y se cierra solo:

    "C:\\Program Files\\QGIS 4.4.0\\bin\\qgis.bat" --profiles-path %TEMP%\\qgis_guia --nologo --noversioncheck
        --code qgis/capturas_guia.py
"""
from pathlib import Path

from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject, QgsRectangle
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QApplication
from qgis.utils import iface

AQUI = Path(r"C:\Users\peucd-decg2\Documents\GitHub\FENOMENO-PREDI\qgis")
SAL = AQUI / "guia"
SAL.mkdir(exist_ok=True)
P = QgsProject.instance()
W = iface.mainWindow()
estado = {}


def log(t):
    with open(SAL / "_registro.txt", "a", encoding="utf-8") as f:
        f.write(t + "\n")


def guardar(widget, nombre):
    log("guardar " + nombre)
    QApplication.processEvents()
    # las capturas con mapa van en JPG (pesan ~4 veces menos); las de tablas, en PNG (texto nítido)
    jpg = nombre.startswith(("01", "02", "05"))
    widget.grab().save(str(SAL / f"{nombre}.{'jpg' if jpg else 'png'}"), "JPG" if jpg else "PNG", 82 if jpg else -1)


def distritos():
    return P.mapLayersByName("Probabilidad de emergencia esta semana")[0]


def acercar(o, s, e, n):
    tr = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), P.crs(), P)
    iface.mapCanvas().setExtent(tr.transformBoundingBox(QgsRectangle(o, s, e, n)))
    iface.mapCanvas().refresh()


def paso1():
    # el proyecto se abre con --project al lanzar QGIS (más estable que abrirlo desde el script)
    log(f"paso1 capas={len(P.mapLayers())}")
    W.showNormal()
    W.resize(1500, 920)
    W.move(20, 20)
    acercar(-81.40, -6.45, -79.15, -3.35)


def paso2():
    guardar(W, "01_proyecto_abierto")
    acercar(-80.76, -5.30, -80.56, -5.12)                       # Piura y Castilla


def paso3():
    guardar(W, "02_acercar_piura")
    lay = distritos()
    iface.setActiveLayer(lay)
    estado["tabla"] = iface.showAttributeTable(lay)
    estado["tabla"].resize(1300, 600)


def paso4():
    guardar(estado["tabla"], "03_tabla_de_atributos")
    estado["tabla"].close()
    lay = distritos()
    f = next(x for x in lay.getFeatures() if x["distrito"] == "Castilla")
    estado["form"] = iface.getFeatureForm(lay, f)
    estado["form"].resize(560, 760)
    estado["form"].show()


def paso5():
    guardar(estado["form"], "04_datos_de_un_distrito")
    estado["form"].close()
    lay = P.layoutManager().layouts()[0]
    estado["dis"] = iface.openLayoutDesigner(lay)
    v = estado["dis"].window()
    v.resize(1500, 920)
    lay.atlas().beginRender()
    lay.atlas().seekTo(next(i for i in range(lay.atlas().count()) if lay.atlas().nameForPage(i) == "Castilla"))
    estado["dis"].view().zoomFull()


def paso6():
    guardar(estado["dis"].window(), "05_disenador_atlas")
    estado["dis"].window().close()
    QgsApplication.exit(0)


def seguro(f):
    def g():
        try:
            log("inicio " + f.__name__)
            f()
        except Exception as e:  # noqa: BLE001
            import traceback
            log(traceback.format_exc())
            QgsApplication.exit(1)
    return g


pasos = [paso1, paso2, paso3, paso4, paso5, paso6]
esperas = [4000, 9000, 6000, 3000, 3000, 8000]                    # ms antes de cada paso (dar tiempo a dibujar)
t = 0
for f, ms in zip(pasos, esperas):
    t += ms
    QTimer.singleShot(t, seguro(f))

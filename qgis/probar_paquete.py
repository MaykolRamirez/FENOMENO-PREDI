"""Prueba el paquete como lo usaría alguien: descomprime el .zip en una carpeta nueva, abre el proyecto, comprueba
que todas las capas cargan (rutas relativas) y exporta una página del Atlas y una vista general a imágenes.

    "C:\\Program Files\\QGIS 4.4.0\\bin\\python-qgis.bat" qgis/probar_paquete.py [carpeta_de_salida]
"""
from __future__ import annotations

import sys
import tempfile
import zipfile
from pathlib import Path

from qgis.core import (QgsApplication, QgsLayoutExporter, QgsMapRendererParallelJob, QgsMapSettings, QgsProject,
                       QgsRectangle, QgsCoordinateTransform, QgsCoordinateReferenceSystem)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor

RAIZ = Path(__file__).resolve().parents[1]
ZIP = RAIZ / "dashboard" / "data" / "descargas" / "paquete_qgis_tumbes_piura.zip"


def vista(P: QgsProject, rect_wgs84, ruta: Path, ancho=1400, alto=1000, sin=()):
    ms = QgsMapSettings()
    capas = [n.layer() for n in P.layerTreeRoot().findLayers() if n.isVisible() and n.layer().name() not in sin]
    ms.setLayers(capas)
    ms.setDestinationCrs(P.crs())
    tr = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), P.crs(), P)
    ms.setExtent(tr.transformBoundingBox(QgsRectangle(*rect_wgs84)))
    ms.setOutputSize(QSize(ancho, alto))
    ms.setBackgroundColor(QColor("white"))
    job = QgsMapRendererParallelJob(ms)
    job.start()
    job.waitForFinished()
    job.renderedImage().save(str(ruta))


def main() -> None:
    sal = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp())
    sal.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    with zipfile.ZipFile(ZIP) as z:
        z.extractall(tmp)
        print("  zip:", ", ".join(z.namelist()))
    app = QgsApplication([], False)
    app.initQgis()
    P = QgsProject.instance()
    if not P.read(str(tmp / "tumbes_piura" / "tumbes_piura.qgz")):
        raise SystemExit("El proyecto no abre")
    malas = [c.name() for c in P.mapLayers().values() if not c.isValid()]
    print(f"  capas: {len(P.mapLayers())}, no válidas: {malas or 'ninguna'}")
    if malas:
        raise SystemExit(1)
    d = P.mapLayersByName("Probabilidad de emergencia esta semana")[0]
    print(f"  distritos: {d.featureCount()} · fuente: {d.source().split('|')[0]}")
    base = "Mapa base: OpenStreetMap (necesita internet)"
    vista(P, (-81.40, -6.45, -79.15, -3.35), sal / "vista_general.png", 1000, 1300)
    vista(P, (-80.76, -5.30, -80.56, -5.12), sal / "vista_piura.png", 1400, 1000)
    lay = P.layoutManager().layoutByName("Atlas por distrito (A4 horizontal)")
    a = lay.atlas()
    a.updateFeatures()
    total = a.count()
    # como lo hace QGIS al exportar el Atlas, solo con dos páginas de muestra (un distrito grande y uno chico)
    a.setFilterFeatures(True)
    a.setFilterExpression("\"distrito\" IN ('Castilla', 'Aguas Verdes')")
    a.setFilenameExpression("'atlas_' || \"distrito\"")
    r, err = QgsLayoutExporter.exportToImage(a, str(sal / "x"), "png", QgsLayoutExporter.ImageExportSettings())
    print(f"  atlas: {total} páginas · muestra exportada: {r == QgsLayoutExporter.ExportResult.Success} {err} · {sal}")
    app.exitQgis()


if __name__ == "__main__":
    main()

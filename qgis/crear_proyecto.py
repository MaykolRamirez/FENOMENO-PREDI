"""Crea qgis/tumbes_piura.qgz: el proyecto de QGIS del paquete (estilos como el tablero, grupos y Atlas por distrito).

Se corre UNA vez, con el Python de QGIS, después de src/paquete_qgis.py (que crea qgis/tumbes_piura.gpkg):

    "C:\\Program Files\\QGIS 4.4.0\\bin\\python-qgis.bat" qgis/crear_proyecto.py

El proyecto busca las capas por nombre dentro de tumbes_piura.gpkg, con ruta relativa: cada lunes se renueva el
GeoPackage y el proyecto sigue sirviendo. Solo hay que volver a correr esto si cambian nombres de capas o campos.
"""
from __future__ import annotations

import sys
from pathlib import Path

from qgis.core import (Qgis, QgsApplication, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem,
                       QgsFillSymbol, QgsLayerTreeGroup, QgsLayoutItemLabel, QgsLegendStyle,
                       QgsLayoutItemLegend, QgsLayoutItemMap, QgsLayoutItemPicture, QgsLayoutItemScaleBar,
                       QgsLayoutPoint, QgsLayoutSize, QgsLineSymbol, QgsMarkerSymbol, QgsPalLayerSettings,
                       QgsPrintLayout, QgsProject, QgsRasterLayer, QgsRendererCategory, QgsRuleBasedRenderer,
                       QgsSingleSymbolRenderer,
                       QgsTextBufferSettings, QgsTextFormat, QgsVectorLayer,
                       QgsVectorLayerSimpleLabeling)
from qgis.PyQt.QtGui import QColor, QFont

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "src"))
from paquete_qgis import FUENTES  # noqa: E402

GPKG = AQUI / "tumbes_piura.gpkg"
SALIDA = AQUI / "tumbes_piura.qgz"
MM = Qgis.LayoutUnit.Millimeters


def capa(nombre: str, titulo: str) -> QgsVectorLayer:
    c = QgsVectorLayer(f"{GPKG}|layername={nombre}", titulo, "ogr")
    if not c.isValid():
        raise SystemExit(f"Capa no válida: {nombre}")
    return c


def categorias(c: QgsVectorLayer, campo: str, clases: list[tuple], hacer) -> None:
    c.setRenderer(QgsCategorizedSymbolRenderer(campo, [QgsRendererCategory(v, hacer(col), etq) for v, col, etq in clases]))


def relleno(col, borde="#5b6770", ancho="0.15", alfa=255):
    return lambda c: QgsFillSymbol.createSimple({"color": f"{col},{alfa}" if col.count(",") == 2 else col,
                                                 "outline_color": borde, "outline_width": ancho})


def etiquetas(c: QgsVectorLayer, campo: str, tam=8.5, escala_max=600000) -> None:
    s = QgsPalLayerSettings()
    s.fieldName = campo
    f = QgsTextFormat()
    f.setFont(QFont("Arial"))
    f.setSize(tam)
    f.setColor(QColor("#1b2a33"))
    b = QgsTextBufferSettings()
    b.setEnabled(True)
    b.setSize(0.8)
    b.setColor(QColor("white"))
    f.setBuffer(b)
    s.setFormat(f)
    s.scaleVisibility = True
    s.maximumScale = 0
    s.minimumScale = escala_max            # solo se ven más cerca que 1:escala_max
    c.setLabeling(QgsVectorLayerSimpleLabeling(s))
    c.setLabelsEnabled(True)


def estilos() -> dict[str, QgsVectorLayer]:
    L = {}
    d = L["distritos"] = capa("distritos", "Probabilidad de emergencia esta semana")
    categorias(d, "nivel_orden", [(1, "109,47,134", "Nivel más alto (ver campo «nivel»)"),
                                  (2, "180,140,196", "Nivel medio"), (3, "236,228,239", "Nivel más bajo")],
               lambda col: relleno(col, "#4a3a55", "0.25", 140)(None))
    etiquetas(d, "distrito")
    z = L["zona_inundable_100"] = capa("zona_inundable_100", "Zona inundable 1 en 100 años")
    azules = [(1, "158,202,225", "hasta 0,5 m"), (2, "66,146,198", "0,5 a 1,5 m"), (3, "33,113,181", "1,5 a 3 m"), (4, "8,48,107", "más de 3 m")]
    categorias(z, "clase", azules, lambda col: QgsFillSymbol.createSimple({"color": col + ",220", "outline_style": "no"}))
    # cada edificación dentro de la zona de 1 en 100 años, por la profundidad del agua donde está (amarillo → vino)
    e = L["edificaciones_profundidad"] = capa("edificaciones_profundidad", "Edificaciones según el agua (1 en 100 años)")
    categorias(e, "clase_prof", [(1, "254,217,118", "hasta 0,5 m de agua"), (2, "253,141,60", "0,5 a 1,5 m"),
                                 (3, "227,26,28", "1,5 a 3 m: sin lugar seco en un piso"), (4, "128,0,38", "más de 3 m")],
               lambda c: QgsMarkerSymbol.createSimple({"name": "circle", "color": c, "outline_style": "no", "size": "1.3"}))
    z10 = L["zona_inundable_10"] = capa("zona_inundable_10", "Zona inundable 1 en 10 años")
    categorias(z10, "clase", azules, lambda col: QgsFillSymbol.createSimple({"color": col + ",220", "outline_style": "no"}))
    for n, t in [("agua_radar_2017", "Agua vista por radar: 2017"), ("agua_radar_2023", "Agua vista por radar: 2023"),
                 ("agua_radar_reciente", "Agua vista por radar: últimos días")]:
        c = L[n] = capa(n, t)
        c.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "0,200,255,200", "outline_style": "no"})))
    sit = [(1, "220,50,40", "Dentro de la zona inundable"), (2, "255,140,0", "A 0–500 m"),
           (3, "245,200,0", "A 500 m–1 km"), (4, "170,178,184", "Fuera (a más de 1 km)")]
    col = L["colegios"] = capa("colegios", "Colegios")
    categorias(col, "situacion_orden", sit, lambda c: QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": c, "outline_color": "#1d1d1d", "outline_width": "0.2", "size": "2.2"}))
    sal = L["salud"] = capa("salud", "Establecimientos de salud")
    categorias(sal, "situacion_orden", sit, lambda c: QgsMarkerSymbol.createSimple(
        {"name": "cross_fill", "color": c, "outline_color": "#7a0019", "outline_width": "0.25", "size": "3.4"}))
    ev = L["inundaciones_reportadas"] = capa("inundaciones_reportadas", "Inundaciones reportadas en noticias")
    ev.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "star", "color": "#14212b", "outline_color": "white", "outline_width": "0.4", "size": "4"})))
    v = L["vias"] = capa("vias", "Vías principales (OpenStreetMap)")
    categorias(v, "tipo", [("Autopista", "#c0392b", "Autopista"), ("Troncal", "#d35400", "Troncal"),
                           ("Primaria", "#e67e22", "Primaria"), ("Secundaria", "#7f8c8d", "Secundaria"),
                           ("Terciaria", "#b2babb", "Terciaria")],
               lambda c: QgsLineSymbol.createSimple({"line_color": c, "line_width": {"#c0392b": "0.9", "#d35400": "0.8",
                                                     "#e67e22": "0.6", "#7f8c8d": "0.4"}.get(c, "0.25")}))
    p = L["provincias"] = capa("provincias", "Provincias")
    p.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "0,0,0,0", "outline_color": "#33424d", "outline_width": "0.5", "outline_style": "dash"})))
    dep = L["departamentos"] = capa("departamentos", "Departamentos")
    dep.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "0,0,0,0", "outline_color": "#0e1a22", "outline_width": "0.9"})))
    etiquetas(dep, "departamento", 11, 5000000)
    # borde grueso del distrito de cada página del Atlas (fuera del Atlas no dibuja nada)
    act = L["distrito_atlas"] = capa("distritos", "Distrito de la página (Atlas)")
    r = QgsRuleBasedRenderer(QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_style": "no"}))
    raiz = r.rootRule()
    raiz.removeChildAt(0)
    regla = QgsRuleBasedRenderer.Rule(QgsFillSymbol.createSimple(
        {"color": "0,0,0,0", "outline_color": "255,214,10", "outline_width": "1.4"}), filterExp="$id = @atlas_featureid",
        label="Distrito de esta página")
    raiz.appendChild(regla)
    act.setRenderer(r)
    return L


def proyecto(L: dict[str, QgsVectorLayer]) -> QgsProject:
    P = QgsProject.instance()
    P.clear()
    P.setTitle("Inundaciones en Tumbes y Piura · Del censo a la alerta")
    P.setCrs(QgsCoordinateReferenceSystem("EPSG:32717"))   # UTM 17S: medir en metros sin pensar en grados
    raiz = P.layerTreeRoot()
    # de arriba (se dibuja encima) a abajo; el agua va sobre los distritos para que se siga viendo, como en el tablero
    grupos = [("Referencia", ["distrito_atlas", "departamentos", "provincias", "vias"], {"vias"}),
              ("Locales y noticias", ["salud", "colegios", "inundaciones_reportadas"], {"salud", "colegios", "inundaciones_reportadas"}),
              # apagada al abrir: son ~150 000 puntos; se prende al acercarse a una ciudad
              ("Edificaciones según el agua", ["edificaciones_profundidad"], {"edificaciones_profundidad"}),
              ("Zona inundable (JRC)", ["zona_inundable_100", "zona_inundable_10"], {"zona_inundable_10"}),
              ("Agua vista por radar (Sentinel-1)", ["agua_radar_reciente", "agua_radar_2023", "agua_radar_2017"],
               {"agua_radar_reciente", "agua_radar_2023", "agua_radar_2017"}),
              ("Esta semana", ["distritos"], set())]
    for nombre, capas_, apagadas in grupos:
        g: QgsLayerTreeGroup = raiz.addGroup(nombre)
        for n in capas_:
            P.addMapLayer(L[n], False)
            nodo = g.addLayer(L[n])
            nodo.setItemVisibilityChecked(n not in apagadas)
        if nombre.startswith("Agua"):
            g.setExpanded(False)
    osm = QgsRasterLayer("type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0",
                         "Mapa base: OpenStreetMap (necesita internet)", "wms")
    P.addMapLayer(osm, False)
    raiz.addLayer(osm)
    return P


def atlas(P: QgsProject, L: dict[str, QgsVectorLayer]) -> QgsPrintLayout:
    lay = QgsPrintLayout(P)
    lay.initializeDefaults()
    lay.setName("Atlas por distrito (A4 horizontal)")
    lay.pageCollection().page(0).setPageSize(QgsLayoutSize(297, 210, MM))         # A4 horizontal
    m = QgsLayoutItemMap(lay)
    m.attemptMove(QgsLayoutPoint(8, 24, MM))
    m.attemptResize(QgsLayoutSize(200, 178, MM))
    m.setFrameEnabled(True)
    m.setCrs(QgsCoordinateReferenceSystem("EPSG:32717"))
    m.zoomToExtent(L["distritos"].extent())        # zoomToExtent conserva el tamaño del marco (setExtent lo cambia)
    m.setAtlasDriven(True)
    m.setAtlasScalingMode(QgsLayoutItemMap.AtlasScalingMode.Auto)
    m.setAtlasMargin(0.12)
    lay.addLayoutItem(m)

    def texto(x, y, w, h, t, tam, negrita=False, color="#14212b"):
        e = QgsLayoutItemLabel(lay)
        e.setText(t)
        f = QgsTextFormat()
        fo = QFont("Arial")
        fo.setBold(negrita)
        f.setFont(fo)
        f.setSize(tam)
        f.setColor(QColor(color))
        e.setTextFormat(f)
        e.attemptMove(QgsLayoutPoint(x, y, MM))
        e.attemptResize(QgsLayoutSize(w, h, MM))
        lay.addLayoutItem(e)
        return e
    texto(8, 6, 280, 9, '[% "distrito" %] · provincia de [% "provincia" %], [% "departamento" %]', 17, True)
    texto(8, 15, 280, 8,
          'Probabilidad de emergencia la semana del [% "semana" %]: [% "nivel" %] ([% "prob_pct" %] %)'
          '[% CASE WHEN "puesto_prioridad" IS NOT NULL THEN \' · puesto \' || "puesto_prioridad" || \' en la prioridad de la semana\' ELSE \'\' END %]',
          10.5, color="#33424d")
    texto(212, 24, 78, 48,
          'En la zona inundable de 1 en 100 años\n'
          'Superficie: [% format_number("km2_inundable_100", 1, \'es\') %] km²\n'
          'Viviendas censadas: [% format_number("viviendas_censo_100", 0, \'es\') %]\n'
          'Personas censadas: [% format_number("personas_censo_100", 0, \'es\') %]\n'
          'Edificaciones (satélite): [% format_number("edificaciones_100", 0, \'es\') %]\n'
          'Colegios: [% format_number("colegios_dentro_100", 0) %] · Salud: [% format_number("salud_dentro_100", 0) %]\n'
          'Edificaciones según la profundidad del agua:\n'
          '   hasta 0,5 m: [% format_number("edif_agua_hasta_0_5m", 0, \'es\') %]'
          ' · 0,5 a 1,5 m: [% format_number("edif_agua_0_5_a_1_5m", 0, \'es\') %]\n'
          '   más de 1,5 m: [% format_number("edif_agua_mas_1_5m", 0, \'es\') %] (sin lugar seco en 1 piso)', 8.5)
    ley = QgsLayoutItemLegend(lay)
    ley.setLinkedMap(m)
    ley.setLegendFilterByMapEnabled(True)      # solo lo que aparece en el mapa de cada página
    ley.setTitle("Leyenda")
    for s, t in ((QgsLegendStyle.Style.Title, 10), (QgsLegendStyle.Style.Group, 8), (QgsLegendStyle.Style.Subgroup, 7.5),
                 (QgsLegendStyle.Style.SymbolLabel, 7)):
        f = ley.rstyle(s).textFormat()
        f.setSize(t)
        if s in (QgsLegendStyle.Style.Group, QgsLegendStyle.Style.Subgroup):
            fo = f.font()
            fo.setBold(True)
            f.setFont(fo)
        ley.rstyle(s).setTextFormat(f)
    ley.setSymbolHeight(3.2)
    ley.setSymbolWidth(5.5)
    ley.setWrapString("¦")
    ley.attemptMove(QgsLayoutPoint(212, 72, MM))
    ley.attemptResize(QgsLayoutSize(78, 95, MM))
    ley.setResizeToContents(False)
    # sin el mapa base en la leyenda (leyenda manual: si se sincroniza con el proyecto, el mapa base vuelve)
    if hasattr(ley, "setSyncMode"):
        ley.setSyncMode(Qgis.LegendSyncMode.Manual)
    else:
        ley.setAutoUpdateModel(False)
    raiz = ley.model().rootGroup()
    for nodo in list(raiz.findLayers()):
        if nodo.layer() and nodo.layer().name().startswith("Mapa base"):
            nodo.parent().removeChildNode(nodo)
    lay.addLayoutItem(ley)
    e = QgsLayoutItemScaleBar(lay)
    e.setStyle("Single Box")
    e.setLinkedMap(m)
    e.setUnits(Qgis.DistanceUnit.Kilometers)
    e.setUnitLabel("km")
    e.setNumberOfSegments(3)
    e.setNumberOfSegmentsLeft(0)
    # el tamaño de cada tramo se ajusta solo a la escala de cada página del Atlas (distritos grandes y chicos)
    e.setSegmentSizeMode(Qgis.ScaleBarSegmentSizeMode.FitWidth)
    e.setMinimumBarWidth(35)
    e.setMaximumBarWidth(60)
    e.setUnitsPerSegment(1)
    f = e.textFormat()
    f.setSize(8)
    e.setTextFormat(f)
    e.setBackgroundEnabled(True)
    e.attemptMove(QgsLayoutPoint(11, 190, MM))
    lay.addLayoutItem(e)
    n = QgsLayoutItemPicture(lay)
    n.setPicturePath(QgsApplication.svgPaths()[0] + "/arrows/NorthArrow_02.svg" if QgsApplication.svgPaths() else "")
    n.attemptMove(QgsLayoutPoint(192, 26, MM))
    n.attemptResize(QgsLayoutSize(12, 12, MM))
    lay.addLayoutItem(n)
    texto(212, 168, 78, 36, FUENTES + "\n«Expuesto» no es «afectado»: la zona inundable es un escenario.", 6, color="#4b5a64")
    a = lay.atlas()
    a.setCoverageLayer(L["distritos"])
    a.setEnabled(True)
    a.setPageNameExpression('"distrito"')
    a.setSortFeatures(True)
    a.setSortExpression('"distrito"')
    a.setFilenameExpression("'atlas_' || \"ubigeo\" || '_' || \"distrito\"")
    P.layoutManager().addLayout(lay)
    return lay


def main() -> None:
    app = QgsApplication([], False)
    app.initQgis()
    if not GPKG.exists():
        raise SystemExit("Primero: python src/paquete_qgis.py")
    L = estilos()
    P = proyecto(L)
    atlas(P, L)
    P.setFilePathStorage(Qgis.FilePathType.Relative)
    if not P.write(str(SALIDA)):
        raise SystemExit("No se pudo guardar el proyecto")
    print(f"  {SALIDA.name}: {len(P.mapLayers())} capas, {len(P.layoutManager().layouts())} diseño(s) de impresión")
    app.exitQgis()


if __name__ == "__main__":
    main()

# Transcriptor de audios - Copyright (C) 2026 jhoel0521
# Licencia: GPL v3 o posterior, con permiso adicional. Ver LICENSE y EXCEPCION-GPL.md.

"""Ventana para transcribir audios con Whisper local (PySide6).

- Cola de audios: se pueden seguir agregando mientras transcribe.
- Historial local (datos/historial.db) con carpetas propias y búsqueda.
- Arrastrar y soltar: audios hacia la ventana o hacia una carpeta; resultados hacia una carpeta
  (para moverlos) o hacia el Explorador / escritorio (se crea un .txt).

Abrir con:
    .venv\\Scripts\\pythonw.exe app.pyw
"""

import json
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path
from string import Template

from PySide6.QtCore import (QByteArray, QItemSelectionModel, QMimeData, QObject, QPoint, QRectF, QSize, Qt, QTimer,
                            QUrl, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QDrag, QFont, QFontMetrics, QGuiApplication, QIcon,
                           QKeySequence, QPainter, QPainterPath, QPalette, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QFrame,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QSplitter, QStackedWidget, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from historial import SIN_CARPETA, TODAS, Historial, huella_archivo, texto_con_tiempos
from transcribir import (EXTENSIONES, __version__, buscar_audios, cargar_modelo, carpeta_modelos, formato_tiempo,
                         modelo_local, transcribir_audio)

TITULO = f"Transcriptor de audios {__version__}"

MODELOS = {
    "Preciso (large-v3-turbo)": "large-v3-turbo",
    "Rápido (small)": "small",
}
NOMBRE_CORTO = {"large-v3-turbo": "Preciso", "small": "Rápido"}

MIME_IDS = "application/x-transcriptor-ids"  # resultados arrastrados dentro de la ventana
CARPETA_ARRASTRE = Path(tempfile.gettempdir()) / "transcriptor-arrastre"

# Datos guardados en cada fila de las listas
ROL_ID = Qt.UserRole
ROL_TITULO = Qt.UserRole + 1
ROL_META = Qt.UserRole + 2
ROL_RESUMEN = Qt.UserRole + 3
ROL_PROGRESO = Qt.UserRole + 4
ROL_ERROR = Qt.UserRole + 5
ROL_CUENTA = Qt.UserRole + 6

CLAVE_TODAS = "todas"  # fila "Todas" de la lista de carpetas

# ---------- colores ----------

CLARO = dict(fondo="#f4f4f2", panel="#ffffff", borde="#e6e5e1", borde_fuerte="#d3d1c7", texto="#1f1f1e",
             secundario="#5f5e5a", tenue="#8a8984", acento="#2563eb", acento_hover="#1d4fd0",
             acento_suave="#e8effd", hover="#f1f0ec", peligro="#b83226")
OSCURO = dict(fondo="#1b1b1a", panel="#252524", borde="#363634", borde_fuerte="#4a4a47", texto="#ecebe7",
              secundario="#b4b2a9", tenue="#888780", acento="#5b8def", acento_hover="#7aa3f3",
              acento_suave="#24314a", hover="#2e2e2c", peligro="#e8796d")

ESTILO = Template("""
QWidget { color: $texto; font-size: 10pt; }
QMainWindow, QWidget#raiz, QStatusBar { background: $fondo; }
QFrame#panel { background: $panel; border: 1px solid $borde; border-radius: 10px; }
QLabel#seccion { color: $tenue; font-size: 9pt; }
QLabel#titulo { font-size: 13pt; font-weight: 600; }
QLabel#meta { color: $secundario; font-size: 9pt; }
QLabel#vacio { color: $tenue; font-size: 11pt; }
QLabel#zona { border: 1px dashed $borde_fuerte; border-radius: 8px; color: $secundario; padding: 10px; }
QLabel#zona[activo="true"] { border: 1px solid $acento; background: $acento_suave; color: $acento; }
QPushButton { background: $panel; border: 1px solid $borde_fuerte; border-radius: 6px; padding: 6px 14px; }
QPushButton:hover { background: $hover; }
QPushButton:pressed { background: $borde; }
QPushButton#primario { background: $acento; color: #ffffff; border: none; }
QPushButton#primario:hover { background: $acento_hover; }
QPushButton#fantasma { background: transparent; border: none; color: $secundario; text-align: left;
                       padding: 6px 10px; }
QPushButton#fantasma:hover { background: $hover; color: $texto; }
QLineEdit, QComboBox { background: $panel; border: 1px solid $borde_fuerte; border-radius: 6px; padding: 5px 8px; }
QLineEdit:focus, QPlainTextEdit:focus { border-color: $acento; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url("$flecha"); width: 10px; height: 10px; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid $borde_fuerte; border-radius: 4px;
                       background: $panel; }
QCheckBox::indicator:hover { border-color: $acento; }
QCheckBox::indicator:checked { background: $acento; border-color: $acento; image: url("$marca"); }
QCheckBox::indicator:disabled { background: $hover; border-color: $borde; }
QStatusBar QLabel { padding: 0 6px; }
QComboBox QAbstractItemView { background: $panel; border: 1px solid $borde; outline: 0;
                              selection-background-color: $acento_suave; selection-color: $texto; }
QPlainTextEdit { background: $panel; border: 1px solid $borde; border-radius: 8px; padding: 6px;
                 font-size: 11pt; selection-background-color: $acento; selection-color: #ffffff; }
QListWidget { background: transparent; border: none; outline: 0; }
QProgressBar { background: $borde; border: none; border-radius: 3px; max-height: 6px; min-width: 160px; }
QProgressBar::chunk { background: $acento; border-radius: 3px; }
QSplitter::handle { background: transparent; }
QMenu { background: $panel; border: 1px solid $borde; padding: 4px; }
QMenu::item { padding: 6px 22px 6px 14px; border-radius: 4px; }
QMenu::item:selected { background: $acento_suave; color: $texto; }
QMenu::separator { height: 1px; background: $borde; margin: 4px 6px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: $borde_fuerte; border-radius: 4px; min-height: 30px; margin: 2px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QToolTip { background: $panel; color: $texto; border: 1px solid $borde; }
""")


def modo_oscuro():
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:  # Qt antiguo
        return False


def aplicar_tema(app, c):
    paleta = QPalette()
    for rol, color in ((QPalette.Window, c["fondo"]), (QPalette.Base, c["panel"]), (QPalette.AlternateBase, c["hover"]),
                       (QPalette.Text, c["texto"]), (QPalette.WindowText, c["texto"]), (QPalette.Button, c["panel"]),
                       (QPalette.ButtonText, c["texto"]), (QPalette.Highlight, c["acento"]),
                       (QPalette.HighlightedText, "#ffffff"), (QPalette.PlaceholderText, c["tenue"]),
                       (QPalette.ToolTipBase, c["panel"]), (QPalette.ToolTipText, c["texto"])):
        paleta.setColor(rol, QColor(color))
    app.setPalette(paleta)
    # íconos pequeños del tema (flecha del selector y marca de la casilla), como SVG en la carpeta temporal
    iconos = Path(tempfile.gettempdir()) / "transcriptor-estilo"
    iconos.mkdir(exist_ok=True)
    flecha, marca = iconos / f"flecha-{c['secundario'][1:]}.svg", iconos / "marca.svg"
    flecha.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M1.5 3.5 5 7l3.5-3.5" '
                      f'fill="none" stroke="{c["secundario"]}" stroke-width="1.4" stroke-linecap="round" '
                      'stroke-linejoin="round"/></svg>')
    marca.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 14 14"><path d="M3.5 7.2 6 9.6l4.6-5" '
                     'fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
                     '</svg>')
    app.setStyleSheet(ESTILO.substitute(c, flecha=flecha.as_posix(), marca=marca.as_posix()))


# ---------- formato ----------

def fecha_corta(iso):
    fecha = datetime.fromisoformat(iso)
    hoy = datetime.now().date()
    if fecha.date() == hoy:
        return f"Hoy {fecha:%H:%M}"
    if fecha.date() == hoy - timedelta(days=1):
        return f"Ayer {fecha:%H:%M}"
    return f"{fecha:%d/%m/%Y %H:%M}"


def meta_de(fila, con_carpeta):
    partes = [fecha_corta(fila["fecha"]), formato_tiempo(fila["duracion"]),
              NOMBRE_CORTO.get(fila["modelo"], fila["modelo"])]
    if con_carpeta and fila["carpeta"]:
        partes.append(fila["carpeta"])
    return " · ".join(partes)


def resumen_de(texto):
    return " ".join(texto.split())[:200]


# ---------- dibujo de las filas ----------

class TarjetaDelegate(QStyledItemDelegate):
    """Dibuja cada resultado (o audio en cola) como una tarjeta: nombre, datos, inicio del texto y avance."""

    def __init__(self, colores, parent=None):
        super().__init__(parent)
        self.c = colores

    def _fuentes(self, option):
        titulo = QFont(option.font)
        titulo.setWeight(QFont.DemiBold)
        chica = QFont(option.font)
        chica.setPointSizeF(max(7.0, option.font.pointSizeF() - 1))
        return titulo, chica

    def sizeHint(self, option, index):
        titulo, chica = self._fuentes(option)
        alto = 16 + QFontMetrics(titulo).height() + 2 + QFontMetrics(chica).height()
        if index.data(ROL_RESUMEN):
            alto += 2 + QFontMetrics(chica).height()
        if index.data(ROL_PROGRESO) is not None:
            alto += 10
        return QSize(100, alto + 6)

    def paint(self, p, option, index):
        c = self.c
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(1, 3, -1, -3)
        seleccionada = bool(option.state & QStyle.State_Selected)
        encima = bool(option.state & QStyle.State_MouseOver)
        camino = QPainterPath()
        camino.addRoundedRect(r, 8, 8)
        p.fillPath(camino, QColor(c["acento_suave"] if seleccionada else c["hover"] if encima else c["panel"]))
        p.setPen(QPen(QColor(c["acento"] if seleccionada else c["borde"]), 1))
        p.drawPath(camino)

        titulo, chica = self._fuentes(option)
        x, ancho, y = r.left() + 12, r.width() - 24, r.top() + 8
        fm = QFontMetrics(titulo)
        p.setFont(titulo)
        p.setPen(QColor(c["texto"]))
        p.drawText(QRectF(x, y, ancho, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(index.data(ROL_TITULO) or "", Qt.ElideMiddle, int(ancho)))
        y += fm.height() + 2

        fm = QFontMetrics(chica)
        p.setFont(chica)
        p.setPen(QColor(c["peligro"] if index.data(ROL_ERROR) else c["secundario"]))
        p.drawText(QRectF(x, y, ancho, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(index.data(ROL_META) or "", Qt.ElideRight, int(ancho)))
        y += fm.height() + 2

        resumen = index.data(ROL_RESUMEN)
        if resumen:
            p.setPen(QColor(c["tenue"]))
            p.drawText(QRectF(x, y, ancho, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       fm.elidedText(resumen, Qt.ElideRight, int(ancho)))

        progreso = index.data(ROL_PROGRESO)
        if progreso is not None:
            barra = QRectF(x, r.bottom() - 12, ancho, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["borde"]))
            p.drawRoundedRect(barra, 2, 2)
            if progreso > 0:
                p.setBrush(QColor(c["acento"]))
                p.drawRoundedRect(QRectF(barra.left(), barra.top(), barra.width() * min(progreso, 100) / 100, 4), 2, 2)
        p.restore()


class CarpetaDelegate(QStyledItemDelegate):
    def __init__(self, colores, lista):
        super().__init__(lista)
        self.c = colores
        self.lista = lista

    def sizeHint(self, option, index):
        return QSize(100, QFontMetrics(option.font).height() + 16)

    def paint(self, p, option, index):
        c = self.c
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(0, 1, 0, -1)
        resaltada = self.lista.resaltada == index.row()
        seleccionada = bool(option.state & QStyle.State_Selected)
        if resaltada or seleccionada or option.state & QStyle.State_MouseOver:
            camino = QPainterPath()
            camino.addRoundedRect(r, 6, 6)
            p.fillPath(camino, QColor(c["acento_suave"] if (resaltada or seleccionada) else c["hover"]))
            if resaltada:
                p.setPen(QPen(QColor(c["acento"]), 1))
                p.drawPath(camino)
        fm = QFontMetrics(option.font)
        cuenta = str(index.data(ROL_CUENTA) or "")
        ancho_cuenta = fm.horizontalAdvance(cuenta) + 10
        p.setPen(QColor(c["tenue"]))
        p.drawText(r.adjusted(0, 0, -10, 0), Qt.AlignRight | Qt.AlignVCenter, cuenta)
        p.setPen(QColor(c["acento"] if resaltada else c["texto"]))
        p.drawText(r.adjusted(10, 0, -10 - ancho_cuenta, 0), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(index.data(Qt.DisplayRole) or "", Qt.ElideRight, int(r.width() - 20 - ancho_cuenta)))
        p.restore()


def rutas_locales(mime):
    return [u.toLocalFile() for u in mime.urls() if u.isLocalFile()] if mime.hasUrls() else []


# ---------- listas ----------

class ListaCarpetas(QListWidget):
    """Carpetas del historial. Recibe resultados arrastrados (los mueve) y audios (los transcribe ahí)."""
    soltaron_ids = Signal(list, object)      # ids, clave de carpeta
    soltaron_audios = Signal(list, object)   # rutas, clave de carpeta

    def __init__(self, colores):
        super().__init__()
        self.resaltada = -1
        self.setItemDelegate(CarpetaDelegate(colores, self))
        self.setAcceptDrops(True)
        self.viewport().setAttribute(Qt.WA_Hover)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

    def _destino(self, evento):
        """Fila bajo el cursor si acepta lo que se arrastra, o None."""
        item = self.itemAt(evento.position().toPoint())
        if item is None:
            return None
        clave = item.data(ROL_ID)
        if evento.mimeData().hasFormat(MIME_IDS):
            return item if clave != CLAVE_TODAS else None
        return item if any(Path(r).is_dir() or Path(r).suffix.lower() in EXTENSIONES
                           for r in rutas_locales(evento.mimeData())) else None

    def _resaltar(self, fila):
        if fila != self.resaltada:
            self.resaltada = fila
            self.viewport().update()

    def dragEnterEvent(self, evento):
        if evento.mimeData().hasFormat(MIME_IDS) or evento.mimeData().hasUrls():
            evento.acceptProposedAction()
        else:
            evento.ignore()

    def dragMoveEvent(self, evento):
        item = self._destino(evento)
        self._resaltar(self.row(item) if item else -1)
        if item:
            evento.acceptProposedAction()
        else:
            evento.ignore()

    def dragLeaveEvent(self, evento):
        self._resaltar(-1)

    def dropEvent(self, evento):
        item = self._destino(evento)
        self._resaltar(-1)
        if item is None:
            evento.ignore()
            return
        clave = item.data(ROL_ID)
        mime = evento.mimeData()
        if mime.hasFormat(MIME_IDS):
            self.soltaron_ids.emit(json.loads(bytes(mime.data(MIME_IDS)).decode()), clave)
        else:
            self.soltaron_audios.emit(rutas_locales(mime), clave)
        evento.acceptProposedAction()


class ListaResultados(QListWidget):
    """Resultados del historial. Se arrastran hacia una carpeta o fuera del programa (como .txt)."""

    def __init__(self, colores, textos_de):
        super().__init__()
        self.c = colores
        self.textos_de = textos_de  # ids -> [(archivo, texto)]
        self.setItemDelegate(TarjetaDelegate(colores, self))
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.viewport().setAttribute(Qt.WA_Hover)
        self.texto_vacio = ""

    def ids_seleccionados(self):
        return [it.data(ROL_ID) for it in self.selectedItems()]

    def startDrag(self, acciones):
        ids = self.ids_seleccionados()
        if not ids:
            return
        textos = self.textos_de(ids)
        mime = QMimeData()
        mime.setData(MIME_IDS, QByteArray(json.dumps(ids).encode()))
        mime.setText("\n\n".join(t for _, t in textos))  # al soltar en un editor o chat, pega el texto
        mime.setUrls([QUrl.fromLocalFile(str(r)) for r in escribir_txt_temporales(textos)])

        drag = QDrag(self)
        drag.setMimeData(mime)
        etiqueta = textos[0][0] if len(textos) == 1 else f"{len(textos)} transcripciones"
        pixmap = pixmap_etiqueta(etiqueta, self.c, self.devicePixelRatioF())
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(-12, -8))
        drag.exec(Qt.CopyAction, Qt.CopyAction)

    def paintEvent(self, evento):
        super().paintEvent(evento)
        if self.count() == 0 and self.texto_vacio:
            p = QPainter(self.viewport())
            p.setPen(QColor(self.c["tenue"]))
            p.drawText(self.viewport().rect().adjusted(20, 0, -20, 0), Qt.AlignCenter | Qt.TextWordWrap,
                       self.texto_vacio)


def escribir_txt_temporales(textos):
    """Crea un .txt por transcripción para poder soltarlos en el Explorador o el escritorio."""
    shutil.rmtree(CARPETA_ARRASTRE, ignore_errors=True)  # los del arrastre anterior ya se copiaron
    CARPETA_ARRASTRE.mkdir(parents=True, exist_ok=True)
    rutas = []
    for archivo, texto in textos:
        base = Path(archivo).stem or "transcripcion"
        destino = CARPETA_ARRASTRE / f"{base}.txt"
        n = 2
        while destino.exists():
            destino = CARPETA_ARRASTRE / f"{base} ({n}).txt"
            n += 1
        destino.write_text(texto + "\n", encoding="utf-8")
        rutas.append(destino)
    return rutas


def pixmap_etiqueta(texto, c, escala):
    fuente = QFont()
    fuente.setWeight(QFont.DemiBold)
    fm = QFontMetrics(fuente)
    texto = fm.elidedText(texto, Qt.ElideMiddle, 280)
    ancho, alto = fm.horizontalAdvance(texto) + 28, fm.height() + 14
    pixmap = QPixmap(int(ancho * escala), int(alto * escala))
    pixmap.setDevicePixelRatio(escala)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(c["acento"]))
    p.drawRoundedRect(QRectF(0, 0, ancho, alto), 8, 8)
    p.setFont(fuente)
    p.setPen(QColor("#ffffff"))
    p.drawText(QRectF(0, 0, ancho, alto), Qt.AlignCenter, texto)
    p.end()
    return pixmap


# ---------- trabajo en segundo plano ----------

class Trabajador(QObject):
    """Hilo que transcribe los audios de la cola uno por uno y los guarda en el historial."""
    estado = Signal(int, str)
    progreso = Signal(int, float)
    parcial = Signal(int, str)
    listo = Signal(int, int, bool)  # trabajo, id en el historial, ya existía
    error = Signal(int, str)
    cancelado = Signal(int)
    aviso = Signal(str)
    inactivo = Signal()

    def __init__(self):
        super().__init__()
        self.cola = queue.Queue()
        self.quitados = set()
        self.actual = None
        self.cancelar_actual = threading.Event()
        self.modelos = {}
        self.hilo = threading.Thread(target=self._bucle, daemon=True)
        self.hilo.start()

    def agregar(self, trabajo, ruta, modelo, carpeta_id):
        self.cola.put((trabajo, ruta, modelo, carpeta_id))

    def quitar(self, trabajo):
        self.quitados.add(trabajo)
        if self.actual == trabajo:
            self.cancelar_actual.set()

    def cancelar_todo(self):
        while True:
            try:
                self.quitados.add(self.cola.get_nowait()[0])
            except queue.Empty:
                break
        self.cancelar_actual.set()

    def _bucle(self):
        historial = Historial()  # conexión propia de este hilo
        while True:
            trabajo, ruta, modelo, carpeta_id = self.cola.get()
            if trabajo in self.quitados:
                if self.cola.empty():
                    self.inactivo.emit()
                continue
            self.actual = trabajo
            self.cancelar_actual.clear()
            try:
                self._procesar(historial, trabajo, Path(ruta), modelo, carpeta_id)
            except Exception as e:
                self.error.emit(trabajo, str(e) or e.__class__.__name__)
            finally:
                self.actual = None
            if self.cola.empty():
                self.inactivo.emit()

    def _cargar_modelo(self, trabajo, nombre):
        if nombre not in self.modelos:
            descargado = modelo_local(nombre) or any(
                carpeta_modelos().glob(f"models--*{nombre}*/snapshots/*/model.bin"))
            if descargado:
                self.estado.emit(trabajo, f"Cargando modelo {NOMBRE_CORTO.get(nombre, nombre)}...")
            else:
                self.estado.emit(trabajo, "Descargando el modelo de voz (solo la primera vez)...")
                self.aviso.emit("Descargando el modelo de voz: solo la primera vez, puede tardar varios minutos "
                                "según tu internet.")
            self.modelos[nombre] = cargar_modelo(nombre)
        return self.modelos[nombre]

    def _procesar(self, historial, trabajo, ruta, nombre_modelo, carpeta_id):
        self.estado.emit(trabajo, "Revisando...")
        huella = huella_archivo(ruta)
        existente = historial.buscar_huella(huella, nombre_modelo)
        if existente:
            if carpeta_id:
                historial.mover([existente], carpeta_id)
            self.listo.emit(trabajo, existente, True)
            return

        modelo = self._cargar_modelo(trabajo, nombre_modelo)
        if self.cancelar_actual.is_set():
            self.cancelado.emit(trabajo)
            return
        self.estado.emit(trabajo, "Transcribiendo...")
        self.progreso.emit(trabajo, 0)
        segmentos, info = transcribir_audio(modelo, ruta, "es")
        lista = []
        for seg in segmentos:
            if self.cancelar_actual.is_set():
                self.cancelado.emit(trabajo)
                return
            texto = seg.text.strip()
            lista.append({"inicio": round(seg.start, 2), "fin": round(seg.end, 2), "texto": texto})
            self.parcial.emit(trabajo, texto)
            if info.duration:
                self.progreso.emit(trabajo, min(100.0, seg.end / info.duration * 100))
        nuevo = historial.agregar(ruta, huella, info.duration or 0, nombre_modelo, lista, carpeta_id)
        self.listo.emit(trabajo, nuevo, False)


# ---------- ventana ----------

def etiqueta(texto, nombre):
    lbl = QLabel(texto)
    lbl.setObjectName(nombre)
    return lbl


def panel():
    marco = QFrame()
    marco.setObjectName("panel")
    caja = QVBoxLayout(marco)
    caja.setContentsMargins(10, 10, 10, 10)
    caja.setSpacing(8)
    return marco, caja


class Ventana(QMainWindow):
    def __init__(self, historial, colores):
        super().__init__()
        self.hist = historial
        self.c = colores
        self.trabajos = {}        # id de trabajo -> {"ruta", "item", "texto"}
        self.siguiente_trabajo = 1
        self.actual_id = None     # transcripción mostrada a la derecha
        self.viendo_trabajo = None  # audio en cola mostrado a la derecha (texto en vivo)
        self.cargando = False
        self.edicion_pendiente = None

        self.setWindowTitle(TITULO)
        self.resize(1120, 700)
        self.setMinimumSize(820, 500)
        self.setAcceptDrops(True)

        self.trabajador = Trabajador()
        self.trabajador.estado.connect(self._al_estado)
        self.trabajador.progreso.connect(self._al_progreso)
        self.trabajador.parcial.connect(self._al_parcial)
        self.trabajador.listo.connect(self._al_listo)
        self.trabajador.error.connect(self._al_error)
        self.trabajador.cancelado.connect(self._al_cancelado)
        self.trabajador.aviso.connect(lambda msg: self.lbl_estado.setText(msg))
        self.trabajador.inactivo.connect(self._al_inactivo)

        self.timer_busqueda = QTimer(self, singleShot=True, interval=250, timeout=self.refrescar_resultados)
        self.timer_edicion = QTimer(self, singleShot=True, interval=700, timeout=self.guardar_edicion)

        self._armar()
        self._restaurar_ajustes()
        self.refrescar_carpetas()
        self.lista_carpetas.setCurrentRow(0)
        self.refrescar_resultados()
        self._mostrar_vacio()

    # ---------- interfaz ----------

    def _armar(self):
        raiz = QWidget(objectName="raiz")
        self.setCentralWidget(raiz)
        vertical = QVBoxLayout(raiz)
        vertical.setContentsMargins(12, 12, 12, 4)
        vertical.setSpacing(10)

        barra = QHBoxLayout()
        self.btn_agregar = QPushButton("Agregar audios", objectName="primario")
        self.btn_agregar.setToolTip("Ctrl+O")
        self.btn_agregar.clicked.connect(self.seleccionar_audios)
        barra.addWidget(self.btn_agregar)
        self.btn_detener = QPushButton("Detener todo")
        self.btn_detener.clicked.connect(self.detener_todo)
        self.btn_detener.hide()
        barra.addWidget(self.btn_detener)
        barra.addStretch()
        barra.addWidget(etiqueta("Modelo", "meta"))
        self.combo_modelo = QComboBox()
        self.combo_modelo.addItems(list(MODELOS))
        self.combo_modelo.setToolTip("Preciso se equivoca menos; Rápido tarda menos.\n"
                                     "Se aplica a los audios que agregues desde ahora.")
        barra.addWidget(self.combo_modelo)
        vertical.addLayout(barra)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(10)
        self.splitter.setChildrenCollapsible(False)
        vertical.addWidget(self.splitter, 1)

        # carpetas
        marco, caja = panel()
        caja.addWidget(etiqueta("Carpetas", "seccion"))
        self.lista_carpetas = ListaCarpetas(self.c)
        self.lista_carpetas.currentRowChanged.connect(lambda _: self.refrescar_resultados())
        self.lista_carpetas.soltaron_ids.connect(self.mover_a)
        self.lista_carpetas.soltaron_audios.connect(
            lambda rutas, clave: self.agregar_audios(rutas, clave if isinstance(clave, int) and clave > 0 else None))
        self.lista_carpetas.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista_carpetas.customContextMenuRequested.connect(self._menu_carpeta)
        caja.addWidget(self.lista_carpetas, 1)
        btn_nueva = QPushButton("+  Nueva carpeta", objectName="fantasma")
        btn_nueva.clicked.connect(self.nueva_carpeta)
        caja.addWidget(btn_nueva)
        marco.setMinimumWidth(170)
        self.splitter.addWidget(marco)

        # cola y resultados
        marco, caja = panel()
        self.zona = etiqueta("Suelta audios o carpetas en cualquier parte de la ventana", "zona")
        self.zona.setAlignment(Qt.AlignCenter)
        caja.addWidget(self.zona)
        self.buscador = QLineEdit(placeholderText="Buscar en el historial  (Ctrl+F)")
        self.buscador.setClearButtonEnabled(True)
        self.buscador.setAcceptDrops(False)
        self.buscador.textChanged.connect(lambda _: self.timer_busqueda.start())
        caja.addWidget(self.buscador)

        self.lbl_cola = etiqueta("En cola", "seccion")
        caja.addWidget(self.lbl_cola)
        self.lista_cola = QListWidget()
        self.lista_cola.setItemDelegate(TarjetaDelegate(self.c, self.lista_cola))
        self.lista_cola.viewport().setAttribute(Qt.WA_Hover)
        self.lista_cola.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.lista_cola.itemClicked.connect(self._ver_trabajo)
        self.lista_cola.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista_cola.customContextMenuRequested.connect(self._menu_cola)
        caja.addWidget(self.lista_cola)

        self.lbl_resultados = etiqueta("Resultados", "seccion")
        caja.addWidget(self.lbl_resultados)
        self.lista = ListaResultados(self.c, self._textos_de)
        self.lista.currentItemChanged.connect(self._al_cambiar_resultado)
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(self._menu_resultado)
        caja.addWidget(self.lista, 1)
        marco.setMinimumWidth(300)
        self.splitter.addWidget(marco)
        self._actualizar_cola()

        # detalle
        marco, caja = panel()
        self.pila = QStackedWidget()
        vacio = etiqueta("Elige una transcripción para ver su texto.\n\n"
                         "Arrastra resultados a una carpeta para ordenarlos,\n"
                         "o al escritorio para guardarlos como .txt.", "vacio")
        vacio.setAlignment(Qt.AlignCenter)
        self.pila.addWidget(vacio)
        detalle = QWidget()
        caja_detalle = QVBoxLayout(detalle)
        caja_detalle.setContentsMargins(0, 0, 0, 0)
        caja_detalle.setSpacing(6)
        self.lbl_titulo = etiqueta("", "titulo")
        self.lbl_titulo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        caja_detalle.addWidget(self.lbl_titulo)
        self.lbl_meta = etiqueta("", "meta")
        caja_detalle.addWidget(self.lbl_meta)
        self.editor = QPlainTextEdit()
        self.editor.setAcceptDrops(False)
        self.editor.textChanged.connect(self._al_editar)
        caja_detalle.addWidget(self.editor, 1)
        fila = QHBoxLayout()
        self.chk_tiempos = QCheckBox("Con tiempos")
        self.chk_tiempos.setToolTip("Marca el minuto de cada frase (solo lectura)")
        self.chk_tiempos.toggled.connect(lambda _: self.actual_id and self.mostrar(self.actual_id))
        fila.addWidget(self.chk_tiempos)
        fila.addStretch()
        btn = QPushButton("Copiar")
        btn.clicked.connect(self.copiar_detalle)
        fila.addWidget(btn)
        btn = QPushButton("Guardar .txt")
        btn.clicked.connect(self.guardar_detalle)
        fila.addWidget(btn)
        caja_detalle.addLayout(fila)
        self.pila.addWidget(detalle)
        caja.addWidget(self.pila)
        marco.setMinimumWidth(300)
        self.splitter.addWidget(marco)
        self.splitter.setSizes([200, 400, 520])
        self.splitter.setStretchFactor(2, 1)

        self.lbl_estado = QLabel("Agrega o arrastra audios para transcribirlos.")
        self.barra_progreso = QProgressBar(maximum=100, textVisible=False)
        self.barra_progreso.hide()
        self.statusBar().addWidget(self.lbl_estado, 1)
        self.statusBar().addPermanentWidget(self.barra_progreso)
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().setContentsMargins(6, 0, 12, 4)

        QShortcut(QKeySequence.Open, self, self.seleccionar_audios)
        QShortcut(QKeySequence.Find, self, lambda: (self.buscador.setFocus(), self.buscador.selectAll()))
        QShortcut(QKeySequence.Delete, self.lista, self.borrar_seleccion, context=Qt.WidgetShortcut)
        QShortcut(QKeySequence.Copy, self.lista, self.copiar_seleccion, context=Qt.WidgetShortcut)

    def _restaurar_ajustes(self):
        modelo = self.hist.ajuste("modelo")
        for i, nombre in enumerate(MODELOS):
            if MODELOS[nombre] == modelo:
                self.combo_modelo.setCurrentIndex(i)
        geometria = self.hist.ajuste("geometria")
        if geometria:
            self.restoreGeometry(QByteArray.fromHex(geometria.encode()))
        divisiones = self.hist.ajuste("divisiones")
        if divisiones:
            self.splitter.restoreState(QByteArray.fromHex(divisiones.encode()))
        self.chk_tiempos.setChecked(self.hist.ajuste("tiempos") == "1")

    def closeEvent(self, evento):
        self.guardar_edicion()
        self.hist.guardar_ajuste("modelo", MODELOS[self.combo_modelo.currentText()])
        self.hist.guardar_ajuste("geometria", bytes(self.saveGeometry().toHex()).decode())
        self.hist.guardar_ajuste("divisiones", bytes(self.splitter.saveState().toHex()).decode())
        self.hist.guardar_ajuste("tiempos", "1" if self.chk_tiempos.isChecked() else "0")
        shutil.rmtree(CARPETA_ARRASTRE, ignore_errors=True)
        super().closeEvent(evento)

    # ---------- carpetas ----------

    def clave_carpeta(self):
        item = self.lista_carpetas.currentItem()
        return item.data(ROL_ID) if item else CLAVE_TODAS

    def refrescar_carpetas(self):
        clave = self.clave_carpeta() if self.lista_carpetas.count() else CLAVE_TODAS
        conteo = self.hist.contar()
        self.lista_carpetas.blockSignals(True)
        self.lista_carpetas.clear()
        filas = [("Todas", CLAVE_TODAS, conteo["total"]), ("Sin carpeta", SIN_CARPETA, conteo.get(None, 0))]
        filas += [(c["nombre"], c["id"], conteo.get(c["id"], 0)) for c in self.hist.carpetas()]
        for nombre, valor, cantidad in filas:
            item = QListWidgetItem(nombre)
            item.setData(ROL_ID, valor)
            item.setData(ROL_CUENTA, cantidad)
            self.lista_carpetas.addItem(item)
            if valor == clave:
                self.lista_carpetas.setCurrentItem(item)
        if self.lista_carpetas.currentRow() < 0:
            self.lista_carpetas.setCurrentRow(0)
        self.lista_carpetas.blockSignals(False)

    def nombre_carpeta(self, clave):
        for i in range(self.lista_carpetas.count()):
            item = self.lista_carpetas.item(i)
            if item.data(ROL_ID) == clave:
                return item.text()
        return ""

    def nueva_carpeta(self):
        nombre, ok = QInputDialog.getText(self, "Nueva carpeta", "Nombre de la carpeta:")
        if ok and nombre.strip():
            nuevo = self.hist.crear_carpeta(nombre.strip())
            self.refrescar_carpetas()
            self._seleccionar_carpeta(nuevo)
            return nuevo
        return None

    def _seleccionar_carpeta(self, clave):
        for i in range(self.lista_carpetas.count()):
            if self.lista_carpetas.item(i).data(ROL_ID) == clave:
                self.lista_carpetas.setCurrentRow(i)

    def _menu_carpeta(self, pos):
        item = self.lista_carpetas.itemAt(pos)
        menu = QMenu(self)
        if item and isinstance(item.data(ROL_ID), int) and item.data(ROL_ID) > 0:
            clave = item.data(ROL_ID)
            menu.addAction("Renombrar...", lambda: self._renombrar_carpeta(clave, item.text()))
            menu.addAction("Borrar carpeta", lambda: self._borrar_carpeta(clave, item.text()))
            menu.addSeparator()
        menu.addAction("Nueva carpeta...", self.nueva_carpeta)
        menu.exec(self.lista_carpetas.viewport().mapToGlobal(pos))

    def _renombrar_carpeta(self, clave, actual):
        nombre, ok = QInputDialog.getText(self, "Renombrar carpeta", "Nuevo nombre:", text=actual)
        if ok and nombre.strip():
            self.hist.renombrar_carpeta(clave, nombre.strip())
            self.refrescar_carpetas()
            self.refrescar_resultados()

    def _borrar_carpeta(self, clave, nombre):
        if QMessageBox.question(self, "Borrar carpeta",
                                f"¿Borrar la carpeta \"{nombre}\"?\n\n"
                                "Sus transcripciones no se borran: pasan a \"Sin carpeta\".") == QMessageBox.Yes:
            self.hist.borrar_carpeta(clave)
            self.refrescar_carpetas()
            self.refrescar_resultados()

    def mover_a(self, ids, clave):
        carpeta = clave if isinstance(clave, int) and clave > 0 else None
        self.hist.mover(ids, carpeta)
        self.refrescar_carpetas()
        self.refrescar_resultados()
        if self.actual_id in ids:
            self.mostrar(self.actual_id)
        destino = self.nombre_carpeta(clave) if carpeta else "Sin carpeta"
        cuantas = "1 transcripción" if len(ids) == 1 else f"{len(ids)} transcripciones"
        self.lbl_estado.setText(f"{cuantas} movida{'s' if len(ids) > 1 else ''} a \"{destino}\".")

    # ---------- resultados ----------

    def refrescar_resultados(self):
        clave = self.clave_carpeta()
        filtro = TODAS if clave == CLAVE_TODAS else clave
        busqueda = self.buscador.text()
        seleccion = set(self.lista.ids_seleccionados())
        actual = self.lista.currentItem().data(ROL_ID) if self.lista.currentItem() else None
        filas = self.hist.listar(filtro, busqueda)

        self.lista.blockSignals(True)
        self.lista.clear()
        for fila in filas:
            item = QListWidgetItem(fila["archivo"])
            item.setData(ROL_ID, fila["id"])
            item.setData(ROL_TITULO, fila["archivo"])
            item.setData(ROL_META, meta_de(fila, clave == CLAVE_TODAS))
            item.setData(ROL_RESUMEN, resumen_de(fila["texto"]) or "(sin voz)")
            item.setData(ROL_PROGRESO, None)
            self.lista.addItem(item)
            if fila["id"] == actual:
                self.lista.setCurrentItem(item, QItemSelectionModel.NoUpdate)
            item.setSelected(fila["id"] in seleccion)
        self.lista.blockSignals(False)

        if busqueda.strip():
            self.lista.texto_vacio = f"Nada coincide con \"{busqueda.strip()}\"."
        elif clave == CLAVE_TODAS:
            self.lista.texto_vacio = "Aún no hay transcripciones.\nArrastra audios a la ventana para empezar."
        else:
            self.lista.texto_vacio = "Esta carpeta está vacía.\nArrastra resultados aquí, o suelta audios encima."
        self.lbl_resultados.setText(f"Resultados  ·  {len(filas)}" if filas else "Resultados")
        self.lista.viewport().update()

    def _al_cambiar_resultado(self, item, _anterior):
        if item is not None:
            self.mostrar(item.data(ROL_ID))

    def _textos_de(self, ids):
        textos = []
        for id_ in ids:
            if id_ == self.actual_id:
                self.guardar_edicion()
            datos = self.hist.obtener(id_)
            if datos:
                textos.append((datos["archivo"], self._texto_para_exportar(datos)))
        return textos

    def _texto_para_exportar(self, datos):
        return texto_con_tiempos(datos["segmentos"]) if self.chk_tiempos.isChecked() else datos["texto"]

    def _menu_resultado(self, pos):
        item = self.lista.itemAt(pos)
        if item is None:
            return
        if not item.isSelected():
            self.lista.setCurrentItem(item)
        ids = self.lista.ids_seleccionados()
        menu = QMenu(self)
        menu.addAction("Copiar texto", self.copiar_seleccion)
        menu.addAction("Guardar como .txt...", self.guardar_seleccion)
        mover = menu.addMenu("Mover a")
        mover.addAction("Sin carpeta", lambda: self.mover_a(ids, SIN_CARPETA))
        carpetas = self.hist.carpetas()
        if carpetas:
            mover.addSeparator()
        for c in carpetas:
            mover.addAction(c["nombre"], lambda clave=c["id"]: self.mover_a(ids, clave))
        mover.addSeparator()
        mover.addAction("Nueva carpeta...", lambda: self._mover_a_nueva(ids))
        if len(ids) == 1:
            menu.addAction("Mostrar el audio en su carpeta", lambda: self.mostrar_audio(ids[0]))
        menu.addSeparator()
        menu.addAction("Borrar del historial", self.borrar_seleccion)
        menu.exec(self.lista.viewport().mapToGlobal(pos))

    def _mover_a_nueva(self, ids):
        nueva = self.nueva_carpeta()
        if nueva:
            self.mover_a(ids, nueva)

    def copiar_seleccion(self):
        textos = self._textos_de(self.lista.ids_seleccionados())
        if textos:
            QApplication.clipboard().setText("\n\n".join(t for _, t in textos))
            self.lbl_estado.setText("Texto copiado al portapapeles.")

    def guardar_seleccion(self):
        textos = self._textos_de(self.lista.ids_seleccionados())
        if len(textos) == 1:
            self._guardar_uno(*textos[0])
        elif textos:
            carpeta = QFileDialog.getExistingDirectory(self, "Elegir carpeta para los .txt")
            if carpeta:
                for archivo, texto in textos:
                    (Path(carpeta) / f"{Path(archivo).stem}.txt").write_text(texto + "\n", encoding="utf-8")
                self.lbl_estado.setText(f"{len(textos)} archivos guardados en {carpeta}")

    def _guardar_uno(self, archivo, texto, carpeta_inicial=""):
        sugerido = str(Path(carpeta_inicial) / f"{Path(archivo).stem}.txt")
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar texto", sugerido, "Texto (*.txt)")
        if ruta:
            Path(ruta).write_text(texto + "\n", encoding="utf-8")
            self.lbl_estado.setText(f"Guardado en {ruta}")

    def borrar_seleccion(self):
        ids = self.lista.ids_seleccionados()
        if not ids:
            return
        que = "esta transcripción" if len(ids) == 1 else f"estas {len(ids)} transcripciones"
        if QMessageBox.question(self, "Borrar del historial",
                                f"¿Borrar {que} del historial?\n\nLos audios no se tocan.") != QMessageBox.Yes:
            return
        self.hist.borrar(ids)
        if self.actual_id in ids:
            self.actual_id = None
            self._mostrar_vacio()
        self.refrescar_carpetas()
        self.refrescar_resultados()

    def mostrar_audio(self, id_):
        datos = self.hist.obtener(id_)
        ruta = Path(datos["ruta"]) if datos else None
        if not ruta or not ruta.exists():
            QMessageBox.information(self, "Audio no encontrado",
                                    f"El audio ya no está en:\n{ruta}\n\nLa transcripción sigue en el historial.")
            return
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(ruta)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta.parent)))

    # ---------- detalle ----------

    def _mostrar_vacio(self):
        self.pila.setCurrentIndex(0)

    def mostrar(self, id_):
        self.guardar_edicion()
        datos = self.hist.obtener(id_)
        if datos is None:
            self._mostrar_vacio()
            return
        self.actual_id = id_
        self.viendo_trabajo = None
        self.lista_cola.clearSelection()
        self.pila.setCurrentIndex(1)
        self.lbl_titulo.setText(datos["archivo"])
        self.lbl_titulo.setToolTip(datos["ruta"])
        partes = [fecha_corta(datos["fecha"]), f"duración {formato_tiempo(datos['duracion'])}",
                  f"modelo {NOMBRE_CORTO.get(datos['modelo'], datos['modelo'])}",
                  datos["carpeta"] or "Sin carpeta"]
        self.lbl_meta.setText("  ·  ".join(partes))
        self.chk_tiempos.setEnabled(True)
        tiempos = self.chk_tiempos.isChecked()
        self.cargando = True
        self.editor.setPlainText(texto_con_tiempos(datos["segmentos"]) if tiempos else datos["texto"])
        self.cargando = False
        self.editor.setReadOnly(tiempos)
        self.editor.setPlaceholderText("" if tiempos else "(No se detectó voz en este audio.)")

    def _al_editar(self):
        if self.cargando or self.editor.isReadOnly() or self.actual_id is None:
            return
        self.edicion_pendiente = self.actual_id
        self.timer_edicion.start()

    def guardar_edicion(self):
        """Guarda en el historial lo que se escribió a mano en el texto."""
        self.timer_edicion.stop()
        if self.edicion_pendiente is None:
            return
        id_, self.edicion_pendiente = self.edicion_pendiente, None
        texto = self.editor.toPlainText()
        self.hist.actualizar_texto(id_, texto)
        for i in range(self.lista.count()):
            item = self.lista.item(i)
            if item.data(ROL_ID) == id_:
                item.setData(ROL_RESUMEN, resumen_de(texto) or "(sin voz)")

    def copiar_detalle(self):
        QApplication.clipboard().setText(self.editor.toPlainText())
        self.lbl_estado.setText("Texto copiado al portapapeles.")

    def guardar_detalle(self):
        if self.viendo_trabajo is not None:
            ruta = Path(self.trabajos[self.viendo_trabajo]["ruta"])
        elif self.actual_id is not None:
            ruta = Path(self.hist.obtener(self.actual_id)["ruta"])
        else:
            return
        self._guardar_uno(ruta.name, self.editor.toPlainText(), str(ruta.parent) if ruta.parent.exists() else "")

    # ---------- cola ----------

    def seleccionar_audios(self):
        patron = " ".join(f"*{e}" for e in sorted(EXTENSIONES))
        archivos, _ = QFileDialog.getOpenFileNames(self, "Seleccionar audios", "",
                                                   f"Audios ({patron});;Todos los archivos (*.*)")
        if archivos:
            self.agregar_audios(archivos)

    def agregar_audios(self, rutas, carpeta_id="actual"):
        if carpeta_id == "actual":
            clave = self.clave_carpeta()
            carpeta_id = clave if isinstance(clave, int) and clave > 0 else None
        audios = [a for a in buscar_audios(rutas) if a.suffix.lower() in EXTENSIONES]
        if not audios:
            self.lbl_estado.setText("Lo que soltaste no contiene audios compatibles.")
            return
        modelo = MODELOS[self.combo_modelo.currentText()]
        for audio in audios:
            trabajo = self.siguiente_trabajo
            self.siguiente_trabajo += 1
            item = QListWidgetItem(audio.name)
            item.setData(ROL_ID, trabajo)
            item.setData(ROL_TITULO, audio.name)
            item.setData(ROL_META, "En espera")
            item.setData(ROL_PROGRESO, None)
            item.setToolTip(str(audio))
            self.lista_cola.addItem(item)
            self.trabajos[trabajo] = {"ruta": str(audio), "item": item, "texto": []}
            self.trabajador.agregar(trabajo, audio, modelo, carpeta_id)
        self.btn_detener.show()
        destino = f" (irán a \"{self.nombre_carpeta(carpeta_id)}\")" if carpeta_id else ""
        cuantos = "1 audio agregado" if len(audios) == 1 else f"{len(audios)} audios agregados"
        self.lbl_estado.setText(f"{cuantos} a la cola{destino}.")
        self._actualizar_cola()

    def _actualizar_cola(self):
        n = self.lista_cola.count()
        self.lbl_cola.setVisible(n > 0)
        self.lista_cola.setVisible(n > 0)
        if n:
            self.lbl_cola.setText(f"En cola  ·  {n}")
            alto = sum(self.lista_cola.sizeHintForRow(i) for i in range(min(n, 3)))
            self.lista_cola.setFixedHeight(alto + 4)

    def _quitar_item_cola(self, trabajo):
        datos = self.trabajos.pop(trabajo, None)
        if datos:
            self.lista_cola.takeItem(self.lista_cola.row(datos["item"]))
        if self.viendo_trabajo == trabajo:
            self.viendo_trabajo = None
            self._mostrar_vacio()
        self._actualizar_cola()

    def _menu_cola(self, pos):
        item = self.lista_cola.itemAt(pos)
        if item is None:
            return
        trabajo = item.data(ROL_ID)
        menu = QMenu(self)
        menu.addAction("Quitar de la cola", lambda: (self.trabajador.quitar(trabajo), self._quitar_item_cola(trabajo)))
        menu.exec(self.lista_cola.viewport().mapToGlobal(pos))

    def _ver_trabajo(self, item):
        """Muestra a la derecha el texto que se va transcribiendo."""
        self.guardar_edicion()
        trabajo = item.data(ROL_ID)
        datos = self.trabajos.get(trabajo)
        if not datos:
            return
        self.viendo_trabajo = trabajo
        self.actual_id = None
        self.lista.clearSelection()
        self.pila.setCurrentIndex(1)
        self.lbl_titulo.setText(Path(datos["ruta"]).name)
        self.lbl_titulo.setToolTip(datos["ruta"])
        self.lbl_meta.setText(item.data(ROL_META))
        self.chk_tiempos.setEnabled(False)
        self.cargando = True
        self.editor.setPlainText(" ".join(datos["texto"]))
        self.cargando = False
        self.editor.setReadOnly(True)
        self.editor.setPlaceholderText("El texto aparecerá aquí a medida que se transcribe...")

    def detener_todo(self):
        self.trabajador.cancelar_todo()
        for trabajo in list(self.trabajos):
            if self.trabajador.actual != trabajo:
                self._quitar_item_cola(trabajo)
        self.lbl_estado.setText("Deteniendo...")

    def _al_estado(self, trabajo, mensaje):
        datos = self.trabajos.get(trabajo)
        if datos:
            datos["item"].setData(ROL_META, mensaje)
            if self.viendo_trabajo == trabajo:
                self.lbl_meta.setText(mensaje)
            self.lbl_estado.setText(f"{Path(datos['ruta']).name}: {mensaje}")

    def _al_progreso(self, trabajo, valor):
        datos = self.trabajos.get(trabajo)
        if not datos:
            return
        datos["item"].setData(ROL_PROGRESO, valor)
        datos["item"].setData(ROL_META, f"Transcribiendo  {valor:.0f}%")
        espera = len(self.trabajos) - 1
        extra = f"  ·  {espera} en espera" if espera else ""
        self.lbl_estado.setText(f"Transcribiendo {Path(datos['ruta']).name}{extra}")
        self.barra_progreso.show()
        self.barra_progreso.setValue(int(valor))
        self.setWindowTitle(f"{valor:.0f}% - {TITULO}")
        self._actualizar_cola()

    def _al_parcial(self, trabajo, texto):
        datos = self.trabajos.get(trabajo)
        if not datos:
            return
        datos["texto"].append(texto)
        if self.viendo_trabajo == trabajo:
            cursor = self.editor.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            cursor.insertText((" " if len(datos["texto"]) > 1 else "") + texto)
            self.editor.ensureCursorVisible()

    def _al_listo(self, trabajo, id_, ya_existia):
        datos = self.trabajos.get(trabajo)
        nombre = Path(datos["ruta"]).name if datos else ""
        mirando = self.viendo_trabajo == trabajo or (self.actual_id is None and self.viendo_trabajo is None)
        self._quitar_item_cola(trabajo)
        self.refrescar_carpetas()
        self.refrescar_resultados()
        if mirando:
            for i in range(self.lista.count()):
                if self.lista.item(i).data(ROL_ID) == id_:
                    self.lista.setCurrentRow(i)
                    break
            else:
                self.mostrar(id_)
        self.lbl_estado.setText(f"Ya estaba en el historial: {nombre}" if ya_existia else f"Listo: {nombre}")

    def _al_error(self, trabajo, mensaje):
        datos = self.trabajos.get(trabajo)
        if datos:
            datos["item"].setData(ROL_ERROR, True)
            datos["item"].setData(ROL_PROGRESO, None)
            datos["item"].setData(ROL_META, f"Error: {mensaje}")
            datos["item"].setToolTip(f"{datos['ruta']}\n\n{mensaje}\n\nClic derecho para quitarlo de la cola.")
            self.lbl_estado.setText(f"No se pudo transcribir {Path(datos['ruta']).name}.")
            self._actualizar_cola()

    def _al_cancelado(self, trabajo):
        self._quitar_item_cola(trabajo)

    def _al_inactivo(self):
        pendientes = [t for t, d in self.trabajos.items() if not d["item"].data(ROL_ERROR)]
        if pendientes:  # llegaron audios nuevos justo al terminar
            return
        self.btn_detener.hide()
        self.barra_progreso.hide()
        self.setWindowTitle(TITULO)
        if self.lbl_estado.text() == "Deteniendo...":
            self.lbl_estado.setText("Detenido.")

    # ---------- soltar audios en la ventana ----------

    def _marcar_zona(self, activa):
        self.zona.setProperty("activo", activa)
        self.zona.style().unpolish(self.zona)
        self.zona.style().polish(self.zona)

    def dragEnterEvent(self, evento):
        mime = evento.mimeData()
        if mime.hasUrls() and not mime.hasFormat(MIME_IDS):
            evento.acceptProposedAction()
            self._marcar_zona(True)
        else:
            evento.ignore()

    def dragMoveEvent(self, evento):
        if evento.mimeData().hasUrls() and not evento.mimeData().hasFormat(MIME_IDS):
            evento.acceptProposedAction()

    def dragLeaveEvent(self, evento):
        self._marcar_zona(False)

    def dropEvent(self, evento):
        self._marcar_zona(False)
        rutas = rutas_locales(evento.mimeData())
        if rutas:
            evento.acceptProposedAction()
            self.agregar_audios(rutas)


def main():
    if sys.platform == "win32":
        # en la barra de tareas aparece como programa propio, no agrupado con Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("transcriptor.audios")
    app = QApplication(sys.argv)
    app.setApplicationName("Transcriptor")
    app.setStyle("Fusion")
    icono = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "icono.ico"
    if icono.exists():
        app.setWindowIcon(QIcon(str(icono)))
    colores = OSCURO if modo_oscuro() else CLARO
    aplicar_tema(app, colores)

    ventana = Ventana(Historial(), colores)
    ventana.show()
    # audios soltados encima del ícono del programa o abiertos con "Abrir con"
    if sys.argv[1:]:
        QTimer.singleShot(200, lambda: ventana.agregar_audios(sys.argv[1:]))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

# Transcriptor de audios - Copyright (C) 2026 jhoel0521
# Licencia: GPL v3 o posterior, con permiso adicional. Ver LICENSE y EXCEPCION-GPL.md.

"""Historial local de transcripciones y carpetas (SQLite).

El archivo vive en "datos/historial.db" junto al programa, así la carpeta sigue siendo portable.
Cada hilo debe usar su propio objeto Historial (SQLite no comparte conexiones entre hilos).
"""

import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from transcribir import carpeta_programa, formato_tiempo

ESQUEMA = """
CREATE TABLE IF NOT EXISTS carpetas (
    id     INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transcripciones (
    id         INTEGER PRIMARY KEY,
    archivo    TEXT NOT NULL,
    ruta       TEXT NOT NULL,
    huella     TEXT NOT NULL,
    fecha      TEXT NOT NULL,
    duracion   REAL NOT NULL DEFAULT 0,
    modelo     TEXT NOT NULL,
    texto      TEXT NOT NULL,
    segmentos  TEXT NOT NULL DEFAULT '[]',
    carpeta_id INTEGER REFERENCES carpetas(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_huella ON transcripciones(huella, modelo);
CREATE INDEX IF NOT EXISTS idx_carpeta ON transcripciones(carpeta_id);
CREATE TABLE IF NOT EXISTS ajustes (
    clave TEXT PRIMARY KEY,
    valor TEXT
);
"""

# Valores especiales del filtro de carpeta en listar()
TODAS = None
SIN_CARPETA = 0


def carpeta_datos():
    """Carpeta "datos" junto al programa; si no se puede escribir ahí, la del usuario."""
    if getattr(sys, "frozen", False) and sys.platform == "darwin":
        candidata = Path.home() / "Library" / "Application Support" / "Transcriptor" / "datos"
    else:
        candidata = carpeta_programa() / "datos"
    try:
        candidata.mkdir(parents=True, exist_ok=True)
        prueba = candidata / ".escritura"
        prueba.write_text("ok")
        prueba.unlink()
        return candidata
    except OSError:  # ej. el programa está en "Archivos de programa"
        respaldo = Path.home() / ".transcriptor" / "datos"
        respaldo.mkdir(parents=True, exist_ok=True)
        return respaldo


def huella_archivo(ruta):
    """SHA-256 del contenido: reconoce el mismo audio aunque cambie de nombre o de carpeta."""
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def texto_con_tiempos(segmentos):
    return "\n".join(f"[{formato_tiempo(s['inicio'])}] {s['texto']}" for s in segmentos)


class Historial:
    def __init__(self, ruta_db=None):
        self.ruta = Path(ruta_db) if ruta_db else carpeta_datos() / "historial.db"
        self.db = sqlite3.connect(self.ruta, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")  # el hilo de trabajo escribe mientras la ventana lee
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(ESQUEMA)

    def cerrar(self):
        self.db.close()

    # ---------- carpetas ----------

    def carpetas(self):
        return self.db.execute("SELECT id, nombre FROM carpetas ORDER BY nombre COLLATE NOCASE").fetchall()

    def crear_carpeta(self, nombre):
        with self.db:
            return self.db.execute("INSERT INTO carpetas (nombre) VALUES (?)", (nombre,)).lastrowid

    def renombrar_carpeta(self, carpeta_id, nombre):
        with self.db:
            self.db.execute("UPDATE carpetas SET nombre = ? WHERE id = ?", (nombre, carpeta_id))

    def borrar_carpeta(self, carpeta_id):
        """Las transcripciones de la carpeta pasan a "Sin carpeta", no se borran."""
        with self.db:
            self.db.execute("DELETE FROM carpetas WHERE id = ?", (carpeta_id,))

    def contar(self):
        """{carpeta_id o None: cantidad}, más "total"."""
        conteo = {fila[0]: fila[1] for fila in self.db.execute(
            "SELECT carpeta_id, COUNT(*) FROM transcripciones GROUP BY carpeta_id")}
        conteo["total"] = sum(conteo.values())
        return conteo

    # ---------- transcripciones ----------

    def agregar(self, ruta, huella, duracion, modelo, segmentos, carpeta_id=None):
        texto = " ".join(s["texto"] for s in segmentos).strip()
        with self.db:
            return self.db.execute(
                "INSERT INTO transcripciones (archivo, ruta, huella, fecha, duracion, modelo, texto, segmentos,"
                " carpeta_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (Path(ruta).name, str(ruta), huella, datetime.now().isoformat(timespec="seconds"), duracion,
                 modelo, texto, json.dumps(segmentos, ensure_ascii=False), carpeta_id or None),
            ).lastrowid

    def buscar_huella(self, huella, modelo):
        fila = self.db.execute(
            "SELECT id FROM transcripciones WHERE huella = ? AND modelo = ? ORDER BY id DESC LIMIT 1",
            (huella, modelo)).fetchone()
        return fila["id"] if fila else None

    def listar(self, carpeta=TODAS, busqueda=""):
        sql = ("SELECT t.id, t.archivo, t.fecha, t.duracion, t.modelo, t.texto, t.carpeta_id, c.nombre AS carpeta"
               " FROM transcripciones t LEFT JOIN carpetas c ON c.id = t.carpeta_id WHERE 1=1")
        args = []
        if carpeta == SIN_CARPETA:
            sql += " AND t.carpeta_id IS NULL"
        elif carpeta is not None:
            sql += " AND t.carpeta_id = ?"
            args.append(carpeta)
        busqueda = busqueda.strip()
        if busqueda:
            sql += " AND (t.texto LIKE ? ESCAPE '\\' OR t.archivo LIKE ? ESCAPE '\\')"
            patron = "%" + busqueda.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            args += [patron, patron]
        return self.db.execute(sql + " ORDER BY t.fecha DESC, t.id DESC", args).fetchall()

    def obtener(self, id_):
        fila = self.db.execute(
            "SELECT t.*, c.nombre AS carpeta FROM transcripciones t LEFT JOIN carpetas c ON c.id = t.carpeta_id"
            " WHERE t.id = ?", (id_,)).fetchone()
        if fila is None:
            return None
        datos = dict(fila)
        datos["segmentos"] = json.loads(datos["segmentos"])
        return datos

    def actualizar_texto(self, id_, texto):
        with self.db:
            self.db.execute("UPDATE transcripciones SET texto = ? WHERE id = ?", (texto, id_))

    def mover(self, ids, carpeta_id):
        with self.db:
            self.db.executemany("UPDATE transcripciones SET carpeta_id = ? WHERE id = ?",
                                [(carpeta_id or None, i) for i in ids])

    def borrar(self, ids):
        with self.db:
            self.db.executemany("DELETE FROM transcripciones WHERE id = ?", [(i,) for i in ids])

    # ---------- ajustes ----------

    def ajuste(self, clave, por_defecto=None):
        fila = self.db.execute("SELECT valor FROM ajustes WHERE clave = ?", (clave,)).fetchone()
        return fila["valor"] if fila else por_defecto

    def guardar_ajuste(self, clave, valor):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO ajustes (clave, valor) VALUES (?, ?)", (clave, str(valor)))

#!/usr/bin/env python3
"""API centralizada para Navidad que abraza.

Sin dependencias externas: sirve la web y persiste datos en navidad.db.
"""
import json
import mimetypes
import os
import re
import secrets
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("DB_PATH", os.path.join(ROOT, "navidad.db"))
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "nigga")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def init():
    con = db()
    con.executescript("""
      CREATE TABLE IF NOT EXISTS ninos (
        id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, edad INTEGER NOT NULL,
        emoji TEXT NOT NULL, gustos_descripcion TEXT NOT NULL,
        estado TEXT NOT NULL DEFAULT 'disponible'
      );
      CREATE TABLE IF NOT EXISTS regalos (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nino_id INTEGER NOT NULL,
        nombre_regalo TEXT NOT NULL, apadrinado INTEGER NOT NULL DEFAULT 0,
        padrino_id INTEGER, FOREIGN KEY(nino_id) REFERENCES ninos(id)
      );
      CREATE TABLE IF NOT EXISTS padrinos (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL,
        telefono TEXT NOT NULL, redes_sociales TEXT, nino_id INTEGER NOT NULL,
        creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(nino_id) REFERENCES ninos(id)
      );
      CREATE TABLE IF NOT EXISTS notificaciones (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo TEXT NOT NULL,
        fecha TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        nino_id INTEGER NOT NULL,
        nino_nombre TEXT NOT NULL,
        nino_estado TEXT NOT NULL,
        padrino_nombre TEXT NOT NULL,
        padrino_telefono TEXT NOT NULL,
        padrino_redes_sociales TEXT,
        regalos_json TEXT NOT NULL,
        leida INTEGER NOT NULL DEFAULT 0,
        FOREIGN KEY(nino_id) REFERENCES ninos(id)
      );
    """)
    if con.execute("SELECT COUNT(*) FROM ninos").fetchone()[0] == 0:
        seed_path = os.path.join(ROOT, "seed.json")
        if os.path.exists(seed_path):
            for child in json.load(open(seed_path, encoding="utf-8")):
                con.execute("INSERT INTO ninos(id,nombre,edad,emoji,gustos_descripcion) VALUES(?,?,?,?,?)", (child["id"], child["nombre"], child["edad"], "👦🏻", child["gustos_descripcion"]))
                con.executemany("INSERT INTO regalos(nino_id,nombre_regalo) VALUES(?,?)", [(child["id"], gift) for gift in child["regalos"]])
    con.commit()
    con.close()

def json_response(handler, status, data):
    raw = json.dumps(data, ensure_ascii=False).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)

def body(handler):
    length = int(handler.headers.get("Content-Length", 0))
    return json.loads(handler.rfile.read(length) or "{}")

def admin_required(handler):
    return handler.headers.get("X-Admin-Token") == ADMIN_TOKEN

def child_fields(data, partial=False):
    fields = {}
    for key, column in (("nombre", "nombre"), ("edad", "edad"),
                        ("emoji", "emoji"), ("gustos_descripcion", "gustos_descripcion")):
        if key in data:
            value = data[key]
            if key == "edad":
                if isinstance(value, bool) or not isinstance(value, int) or not 0 < value < 120:
                    raise ValueError("La edad debe ser un entero válido")
            elif not isinstance(value, str) or not value.strip():
                raise ValueError(f"{key} es obligatorio")
            fields[column] = value.strip() if isinstance(value, str) else value
        elif not partial:
            raise ValueError(f"Falta {key}")
    return fields

class API(BaseHTTPRequestHandler):
    def log_message(self, *_): pass

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/notifications":
            if self.headers.get("X-Admin-Token") != ADMIN_TOKEN:
                return json_response(self, 401, {"error": "No autorizado"})
            con = db()
            rows = con.execute("SELECT * FROM notificaciones ORDER BY id DESC").fetchall()
            con.close()
            result = []
            for row in rows:
                result.append({
                    "id": row["id"], "tipo": row["tipo"], "fecha": row["fecha"],
                    "nino": {"id": row["nino_id"], "nombre": row["nino_nombre"], "estado": row["nino_estado"]},
                    "padrino": {"nombre": row["padrino_nombre"], "telefono": row["padrino_telefono"], "redesSociales": row["padrino_redes_sociales"] or ""},
                    "regalos": json.loads(row["regalos_json"]), "leida": bool(row["leida"])
                })
            return json_response(self, 200, result)
        if not path.startswith("/api/"):
            filename = "index.html" if path in ("/", "") else path.lstrip("/")
            fullpath = os.path.abspath(os.path.join(ROOT, filename))
            if not fullpath.startswith(ROOT) or not os.path.isfile(fullpath):
                return self.send_error(404)
            data = open(fullpath, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(fullpath)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path != "/api/children":
            return self.send_error(404)
        con = db()
        children = []
        for child in con.execute("SELECT * FROM ninos ORDER BY id"):
            gifts = con.execute("SELECT id,nombre_regalo,apadrinado FROM regalos WHERE nino_id=?", (child["id"],)).fetchall()
            reserved = sum(g["apadrinado"] for g in gifts)
            sponsor = con.execute(
                """SELECT nombre, telefono, redes_sociales
                   FROM padrinos WHERE nino_id=? ORDER BY id DESC LIMIT 1""",
                (child["id"],),
            ).fetchone()
            item = {
                "id": child["id"],
                "nombre": child["nombre"],
                "edad": child["edad"],
                "emoji": child["emoji"],
                "gustos_descripcion": child["gustos_descripcion"],
                "estado": "noDisponible" if reserved else "disponible",
                "regalos": [dict(g) for g in gifts],
            }
            if item["estado"] == "noDisponible" and sponsor:
                item.update({
                    "nombrePadrino": sponsor["nombre"],
                    "telefono": sponsor["telefono"],
                    "redesSociales": sponsor["redes_sociales"] or "",
                })
            children.append(item)
        con.close()
        json_response(self, 200, children)

    def do_POST(self):
        if self.path == "/api/children":
            if not admin_required(self):
                return json_response(self, 401, {"error": "No autorizado"})
            data = body(self)
            try:
                fields = child_fields(data)
                gifts = data.get("regalos", [])
                if not isinstance(gifts, list) or not gifts or any(not isinstance(g, str) or not g.strip() for g in gifts):
                    raise ValueError("regalos debe ser una lista no vacía")
            except (ValueError, TypeError) as error:
                return json_response(self, 400, {"error": str(error)})
            con = db()
            try:
                with con:
                    cur = con.execute(
                        "INSERT INTO ninos(nombre,edad,emoji,gustos_descripcion) VALUES(?,?,?,?)",
                        (fields["nombre"], fields["edad"], fields["emoji"], fields["gustos_descripcion"]))
                    child_id = cur.lastrowid
                    con.executemany(
                        "INSERT INTO regalos(nino_id,nombre_regalo) VALUES(?,?)",
                        [(child_id, gift.strip()) for gift in gifts])
                return json_response(self, 201, {"id": child_id})
            finally:
                con.close()
        if self.path != "/api/sponsors":
            return self.send_error(404)
        data = body(self)
        required = ("nombre", "telefono", "ninoId", "regalos")
        if any(not data.get(k) for k in required) or not isinstance(data["regalos"], list) or not re.fullmatch(r"[0-9+() -]{7,20}", str(data.get("telefono", ""))):
            return json_response(self, 400, {"error": "Datos incompletos"})
        con = db()
        try:
            with con:
                child = con.execute("SELECT id FROM ninos WHERE id=?", (data["ninoId"],)).fetchone()
                if not child:
                    return json_response(self, 404, {"error": "Niño no encontrado"})
                gift_ids = [int(x) for x in data["regalos"]]
                marks = ",".join("?" for _ in gift_ids)
                gifts = con.execute(f"SELECT id FROM regalos WHERE nino_id=? AND id IN ({marks}) AND apadrinado=0", [data["ninoId"], *gift_ids]).fetchall()
                if len(gifts) != len(set(gift_ids)):
                    return json_response(self, 409, {"error": "Uno o más regalos ya fueron apadrinados"})
                cur = con.execute("INSERT INTO padrinos(nombre,telefono,redes_sociales,nino_id) VALUES(?,?,?,?)",
                                  (data["nombre"].strip(), data["telefono"].strip(), data.get("redesSociales", ""), data["ninoId"]))
                sponsor_id = cur.lastrowid
                con.executemany("UPDATE regalos SET apadrinado=1,padrino_id=? WHERE id=?", [(sponsor_id, gid) for gid in gift_ids])
                remaining = con.execute("SELECT COUNT(*) FROM regalos WHERE nino_id=? AND apadrinado=0", (data["ninoId"],)).fetchone()[0]
                estado = "noDisponible" if len(gifts) > 0 else "disponible"
                if remaining == 0:
                    con.execute("UPDATE ninos SET estado='apadrinado' WHERE id=?", (data["ninoId"],))
                child_name = con.execute("SELECT nombre FROM ninos WHERE id=?", (data["ninoId"],)).fetchone()["nombre"]
                gift_names = [row["nombre_regalo"] for row in con.execute(f"SELECT nombre_regalo FROM regalos WHERE id IN ({marks}) ORDER BY id", gift_ids)]
                con.execute("""INSERT INTO notificaciones
                  (tipo,nino_id,nino_nombre,nino_estado,padrino_nombre,padrino_telefono,padrino_redes_sociales,regalos_json)
                  VALUES(?,?,?,?,?,?,?,?)""",
                  ("nuevo_apadrinamiento", data["ninoId"], child_name, estado,
                   data["nombre"].strip(), data["telefono"].strip(), data.get("redesSociales", ""), json.dumps(gift_names, ensure_ascii=False)))
                return json_response(self, 201, {"id": sponsor_id, "ninoId": data["ninoId"], "regalos": gift_ids, "notificacion": True})
        finally:
            con.close()

    def do_PATCH(self):
        match = re.fullmatch(r"/api/children/(\d+)", urlparse(self.path).path)
        if not match:
            return self.send_error(404)
        if not admin_required(self):
            return json_response(self, 401, {"error": "No autorizado"})
        try:
            fields = child_fields(body(self), partial=True)
            if not fields:
                raise ValueError("No hay atributos para actualizar")
        except (ValueError, TypeError) as error:
            return json_response(self, 400, {"error": str(error)})
        con = db()
        try:
            with con:
                if not con.execute("SELECT 1 FROM ninos WHERE id=?", (int(match.group(1)),)).fetchone():
                    return json_response(self, 404, {"error": "Niño no encontrado"})
                changes = ", ".join(f"{key}=?" for key in fields)
                con.execute(f"UPDATE ninos SET {changes} WHERE id=?", [*fields.values(), int(match.group(1))])
            return json_response(self, 200, {"ok": True})
        finally:
            con.close()

    def do_DELETE(self):
        if urlparse(self.path).path == "/api/gifts":
            if not admin_required(self):
                return json_response(self, 401, {"error": "No autorizado"})
            query = parse_qs(urlparse(self.path).query)
            term = query.get("contains", [""])[0].strip()
            if not term:
                return json_response(self, 400, {"error": "Falta el parámetro contains"})
            con = db()
            try:
                with con:
                    rows = con.execute(
                        "SELECT id,nino_id,nombre_regalo FROM regalos "
                        "WHERE apadrinado=0 AND nombre_regalo LIKE ?",
                        (f"%{term}%",)).fetchall()
                    con.execute(
                        "DELETE FROM regalos WHERE apadrinado=0 AND nombre_regalo LIKE ?",
                        (f"%{term}%",))
                return json_response(self, 200, {
                    "eliminados": len(rows),
                    "regalos": [dict(row) for row in rows],
                })
            finally:
                con.close()
        match = re.fullmatch(r"/api/children/(\d+)", urlparse(self.path).path)
        if not match:
            return self.send_error(404)
        if self.headers.get("X-Admin-Token") != ADMIN_TOKEN:
            return json_response(self, 401, {"error": "No autorizado"})
        con = db()
        with con:
            con.execute("UPDATE regalos SET apadrinado=0,padrino_id=NULL WHERE nino_id=?", (int(match.group(1)),))
            con.execute("DELETE FROM padrinos WHERE nino_id=?", (int(match.group(1)),))
            con.execute("UPDATE ninos SET estado='disponible' WHERE id=?", (int(match.group(1)),))
        con.close()
        json_response(self, 200, {"ok": True})

if __name__ == "__main__":
    init()
    port = int(os.environ.get("PORT", "8080"))
    print(f"API disponible en el puerto {port}")
    ThreadingHTTPServer(("0.0.0.0", port), API).serve_forever()

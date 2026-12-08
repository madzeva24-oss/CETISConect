"""Carga idempotentemente datos sintéticos de demostración.

Ejecutar solo apuntando MONGO_URI a una base separada, por ejemplo
mongodb://127.0.0.1:27017/cetisconect_demo. Las cuentas son de prueba.
"""
import os
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from werkzeug.security import generate_password_hash

import app as cetis


def seed():
    if cetis.db.name == "cetisconect_mongo":
        raise RuntimeError("Por seguridad, usa una base separada: cetisconect_demo.")
    cetis.mongo_client.admin.command("ping")
    users_collection = cetis.users_collection
    users_collection.create_index("correo", unique=True, name="uq_usuarios_correo")
    cetis.posts_collection.create_index([("estado", 1), ("created_at", -1)])
    users = [
        ("Control", "control.demo@cetis26.edu.mx", "Institución", "staff", None, None),
        ("Estudiante Demo Uno", "demo.uno@cetis26.edu.mx", "1A", "student", "1", "A"),
        ("Estudiante Demo Dos", "demo.dos@cetis26.edu.mx", "5B", "student", "5", "B"),
    ]
    now = datetime.now(timezone.utc)
    inserted = {}
    for name, email, group, role, semester, group_letter in users:
        doc = cetis.users_collection.find_one({"correo": email})
        password_hash = generate_password_hash(
            os.environ.get("CETIS_DEMO_PASSWORD", "Demo-Cetis-2026!")
        )
        if not doc:
            doc = {
                "nombre": name, "correo": email, "grupo": group,
                "password_hash": password_hash,
                "rol": role, "activo": True, "email_verificado": True,
                "verificacion_estado": "demo", "created_at": now,
                "terminos_version": cetis.TERMS_VERSION, "terminos_aceptados_en": now,
            }
            if semester:
                doc.update({"semestre": semester, "grupo_letra": group_letter})
            result = cetis.users_collection.insert_one(doc)
            doc["_id"] = result.inserted_id
        else:
            cetis.users_collection.update_one(
                {"_id": doc["_id"]},
                {"$set": {"nombre": name, "password_hash": password_hash, "activo": True,
                           "email_verificado": True, "rol": role, "grupo": group,
                           **({"semestre": semester, "grupo_letra": group_letter} if semester else {})}},
            )
        inserted[email] = doc["_id"]

    one, two = inserted["demo.uno@cetis26.edu.mx"], inserted["demo.dos@cetis26.edu.mx"]
    sample_posts = [
        ("¿Alguien comparte los apuntes de matemáticas?", "published", one),
        ("El club de programación se reúne el jueves.", "published", two),
        ("Recordatorio: compartir con respeto y cuidar los datos personales.", "pending", one),
    ]
    post_ids = []
    for i, (body, state, author) in enumerate(sample_posts):
        existing = cetis.posts_collection.find_one({"contenido": body, "usuario_id": author})
        if not existing:
            existing = {"contenido": body, "estado": state, "usuario_id": author,
                        "created_at": now - timedelta(hours=i), "mood": "Reflexivo"}
            existing["_id"] = cetis.posts_collection.insert_one(existing).inserted_id
        post_ids.append(existing["_id"])

    report = {"motivo": "Contenido de demostración para revisión.",
              "categoria": "Spam / Contenido No Escolar", "estado": "open",
              "publicacion_id": post_ids[0], "reportante_id": two,
              "created_at": now - timedelta(minutes=30)}
    cetis.reports_collection.update_one(
        {"publicacion_id": report["publicacion_id"], "reportante_id": two, "estado": "open"},
        {"$setOnInsert": report}, upsert=True,
    )
    print(f"Datos demo listos en {cetis.db.name}: 3 cuentas, 3 publicaciones y 1 reporte.")
    print("Usuario staff: control.demo@cetis26.edu.mx")
    print("Usuario estudiante: demo.uno@cetis26.edu.mx")
    print("Contraseña de demostración: la definida en CETIS_DEMO_PASSWORD (por defecto, Demo-Cetis-2026!).")


if __name__ == "__main__":
    seed()

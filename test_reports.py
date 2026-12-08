"""Pruebas de integración aisladas para consultas y reportes."""
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

os.environ.setdefault("CETIS_SECRET_KEY", "test-only-key-not-for-production")
os.environ.setdefault("MONGO_URI", "mongodb://127.0.0.1:27017/cetisconect_test_reports")
os.environ.setdefault("MONGO_DB_NAME", "cetisconect_test_reports")

import app as cetis  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402


class ReportIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cetis.mongo_client.admin.command("ping")

    def setUp(self):
        self.app = cetis.app
        self.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        self.client = self.app.test_client()
        self.staff_id = cetis.users_collection.insert_one({
            "nombre": "Staff prueba", "correo": "staff-test@cetis26.edu.mx",
            "grupo": "Institución", "password_hash": generate_password_hash("test"),
            "rol": "staff", "activo": True, "created_at": datetime.now(timezone.utc),
        }).inserted_id
        self.student_id = cetis.users_collection.insert_one({
            "nombre": "Estudiante prueba", "correo": "student-test@cetis26.edu.mx",
            "grupo": "1A", "semestre": "1", "grupo_letra": "A",
            "password_hash": generate_password_hash("test"),
            "rol": "student", "activo": True, "created_at": datetime.now(timezone.utc),
        }).inserted_id
        self.post_id = cetis.posts_collection.insert_one({
            "contenido": "Publicación sintética para verificar reportes.",
            "estado": "published", "usuario_id": self.student_id,
            "created_at": datetime.now(timezone.utc),
        }).inserted_id
        self.report_id = cetis.reports_collection.insert_one({
            "motivo": "Reporte sintético de prueba.", "categoria": "Otro",
            "estado": "open", "publicacion_id": self.post_id,
            "reportante_id": self.staff_id, "created_at": datetime.now(timezone.utc),
        }).inserted_id

    def tearDown(self):
        cetis.reports_collection.delete_one({"_id": self.report_id})
        cetis.posts_collection.delete_one({"_id": self.post_id})
        cetis.notifications_collection.delete_many({"usuario_id": {"$in": [self.staff_id, self.student_id]}})
        cetis.users_collection.delete_many({"_id": {"$in": [self.staff_id, self.student_id]}})

    def as_role(self, user_id):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user_id)
            session["_fresh"] = True
        response = self.client.get("/control-educativo/consultas")
        self.assertIn(response.status_code, (200, 403))
        with self.client.session_transaction() as session:
            return session.get("_csrf_token")

    def test_staff_sees_filtered_report(self):
        self.as_role(self.staff_id)
        response = self.client.get("/control-educativo/consultas?tipo=reportes&estado=open&q=Otro")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Otro</td>", response.data)
        self.assertNotIn(b"Reporte sint", response.data)

    def test_report_filters_explain_results_and_can_be_cleared(self):
        self.as_role(self.staff_id)
        response = self.client.get("/control-educativo/consultas?tipo=reportes")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"coincidencia encontrada", response.data)
        self.assertIn(b"Limpiar filtros", response.data)
        self.assertIn("Motivo o categoría".encode(), response.data)

    def test_csv_does_not_include_private_reason_or_email(self):
        self.as_role(self.staff_id)
        response = self.client.get("/control-educativo/consultas?tipo=reportes&export=csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"text/csv", response.content_type.encode())
        self.assertNotIn(b"Reporte sint\xc3\xa9tico", response.data)
        self.assertNotIn(b"student-test@", response.data)

    def test_student_cannot_access_staff_report(self):
        self.as_role(self.student_id)
        response = self.client.get("/control-educativo/consultas")
        self.assertEqual(response.status_code, 403)

    def test_mutation_requires_csrf(self):
        self.as_role(self.staff_id)
        response = self.client.post("/salir")
        self.assertEqual(response.status_code, 400)

    def test_invalid_date_is_rejected(self):
        self.as_role(self.staff_id)
        response = self.client.get("/control-educativo/consultas?desde=fecha-invalida")
        self.assertEqual(response.status_code, 400)

    def test_login_form_does_not_ask_for_semester_or_group(self):
        response = self.client.get("/iniciar-sesion")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Personal de Control Educativo', response.data)
        self.assertNotIn(b'Semestre', response.data)
        self.assertNotIn(b'Grupo</label>', response.data)

    def test_staff_login_does_not_require_semester_or_group(self):
        self.client.get("/iniciar-sesion")
        with self.client.session_transaction() as session:
            token = session["_csrf_token"]
        response = self.client.post("/iniciar-sesion", data={
            "account_type": "staff",
            "email": "staff-test@cetis26.edu.mx",
            "password": "test",
            "csrf_token": token,
        })
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(session.get("_user_id"), str(self.staff_id))

    def test_registration_stores_selected_semester_and_group(self):
        email = "student-register-test@cetis26.edu.mx"
        self.client.get("/registro")
        with self.client.session_transaction() as session:
            token = session["_csrf_token"]
        with patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_FROM": ""}):
            response = self.client.post("/registro", data={
                "name": "Registro sintético", "email": email,
                "semester": "5", "group_letter": "N",
                "password": "TestPass12345", "confirm": "TestPass12345",
                "accept_terms": "on", "csrf_token": token,
            })
        self.assertEqual(response.status_code, 302)
        user = cetis.users_collection.find_one({"correo": email})
        self.assertEqual(user["semestre"], "5")
        self.assertEqual(user["grupo_letra"], "N")
        self.assertEqual(user["grupo"], "5N")
        cetis.email_tokens_collection.delete_many({"usuario_id": user["_id"]})
        cetis.users_collection.delete_one({"_id": user["_id"]})

    def test_staff_message_from_profile_is_delivered_without_review(self):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.staff_id)
            session["_fresh"] = True
        self.client.get(f"/perfil/{self.student_id}")
        with self.client.session_transaction() as session:
            token = session["_csrf_token"]
        response = self.client.post(
            f"/mensaje/{self.student_id}",
            data={"body": "Aviso institucional de prueba.", "csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        message = cetis.messages_collection.find_one({
            "remitente_id": self.staff_id, "destinatario_id": self.student_id,
            "contenido": "Aviso institucional de prueba.",
        })
        self.assertEqual(message["estado"], "approved")
        self.assertEqual(message["tipo"], "staff_notice")
        self.assertEqual(message["revisado_por"], self.staff_id)
        self.assertTrue(cetis.notifications_collection.find_one({
            "usuario_id": self.student_id, "tipo": "staff_message",
        }))
        cetis.messages_collection.delete_one({"_id": message["_id"]})

    def test_student_private_message_still_waits_for_review(self):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.student_id)
            session["_fresh"] = True
        self.client.get(f"/perfil/{self.staff_id}")
        with self.client.session_transaction() as session:
            token = session["_csrf_token"]
        response = self.client.post(
            f"/mensaje/{self.staff_id}",
            data={"body": "Mensaje de estudiante de prueba.", "csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        message = cetis.messages_collection.find_one({
            "remitente_id": self.student_id, "destinatario_id": self.staff_id,
            "contenido": "Mensaje de estudiante de prueba.",
        })
        self.assertEqual(message["estado"], "pending")
        cetis.messages_collection.delete_one({"_id": message["_id"]})

    def test_login_and_post_moderation_flow(self):
        self.client.get("/iniciar-sesion")
        with self.client.session_transaction() as session:
            token = session["_csrf_token"]
        login = self.client.post("/iniciar-sesion", data={
            "email": "student-test@cetis26.edu.mx", "password": "test",
            "account_type": "student", "csrf_token": token,
        })
        self.assertEqual(login.status_code, 302)
        self.client.get("/")
        with self.client.session_transaction() as session:
            token = session["_csrf_token"]
        create = self.client.post("/publicar", data={
            "body": "Flujo sintético para validar CRUD.", "mood": "Motivado", "csrf_token": token,
        })
        self.assertEqual(create.status_code, 302)
        post = cetis.posts_collection.find_one({
            "usuario_id": self.student_id, "contenido": "Flujo sintético para validar CRUD."
        })
        self.assertIsNotNone(post)
        self.assertEqual(post["estado"], "pending")

        with self.client.session_transaction() as session:
            session.clear()
            session["_user_id"] = str(self.staff_id)
            session["_fresh"] = True
        page = self.client.get("/control-educativo/consultas")
        self.assertEqual(page.status_code, 200)
        with self.client.session_transaction() as session:
            token = session["_csrf_token"]
        reviewed = self.client.post(
            f"/control-educativo/publicacion/{post['_id']}/aprobar",
            data={"csrf_token": token},
        )
        self.assertEqual(reviewed.status_code, 302)
        post = cetis.posts_collection.find_one({"_id": post["_id"]})
        self.assertEqual(post["estado"], "published")
        cetis.posts_collection.delete_one({"_id": post["_id"]})

    def test_resolve_report_updates_status(self):
        token = self.as_role(self.staff_id)
        response = self.client.post(
            f"/control-educativo/reporte/{self.report_id}/resolver",
            data={"csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        report = cetis.reports_collection.find_one({"_id": self.report_id})
        self.assertEqual(report["estado"], "resolved")


if __name__ == "__main__":
    unittest.main()

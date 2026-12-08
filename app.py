"""CETISConect: mini red social escolar con Flask y MongoDB."""
import csv
import hmac
import io
import os
import re
import secrets
import hashlib
import smtplib
import ssl
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
from pathlib import Path

from bson import ObjectId
from flask import (
    Flask, Response, abort, flash, redirect, render_template,
    request, send_from_directory, session, url_for,
)
from flask_login import (LoginManager, UserMixin, current_user, login_required,
                         login_user, logout_user)
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__, template_folder=".", static_folder=".")
secret_key = os.environ.get("CETIS_SECRET_KEY")
if not secret_key:
    raise RuntimeError("Configura CETIS_SECRET_KEY con una clave aleatoria antes de iniciar CETISConect.")
app.config["SECRET_KEY"] = secret_key
app.config["MONGO_URI"] = os.environ.get(
    "MONGO_URI", "mongodb://127.0.0.1:27017/cetisconect_mongo"
)
mongo_client = MongoClient(app.config["MONGO_URI"], serverSelectionTimeoutMS=5000)
db = mongo_client.get_default_database(
    os.environ.get("MONGO_DB_NAME", "cetisconect_mongo")
)
users_collection = db["usuarios"]
posts_collection = db["publicaciones"]
reports_collection = db["reportes"]
messages_collection = db["mensajes"]
notifications_collection = db["notificaciones"]
email_tokens_collection = db["verificacion_correo"]
PAGE_SIZE = 10
TERMS_VERSION = "2026-11-23"
MAX_PROFILE_IMAGE_BYTES = 2 * 1024 * 1024
UPLOAD_FOLDER = Path(app.root_path) / "static" / "uploads" / "profiles"
INSTITUTIONAL_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@cetis26\.edu\.mx")
REPORT_CATEGORIES = (
    "Acoso o Falta de Respeto",
    "Datos Personales Expuestos",
    "Spam / Contenido No Escolar",
    "Otro",
)
POST_MOODS = ("Reflexivo", "Motivado", "Agradecido", "Con dudas")
SEMESTER_OPTIONS = ("1", "3", "5")
GROUP_LETTERS = tuple("ABCDEFGHIJKLMN")

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("CETIS_COOKIE_SECURE", "0").lower() in {"1", "true", "yes"},
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=MAX_PROFILE_IMAGE_BYTES + 512 * 1024,
)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Inicia sesión para continuar."
login_manager.login_message_category = "info"


@app.get("/static/<path:filename>")
def serve_root_static(filename):
    root_dir = Path(app.root_path).resolve()
    candidate = (root_dir / filename).resolve()
    if root_dir in candidate.parents and candidate.is_file():
        return send_from_directory(root_dir, filename)
    static_subdir = (root_dir / "static").resolve()
    sub_candidate = (static_subdir / filename).resolve()
    if static_subdir in sub_candidate.parents and sub_candidate.is_file():
        return send_from_directory(static_subdir, filename)
    abort(404)


@app.get("/<path:filename>")
def serve_root_asset(filename):
    protected_prefixes = (
        "iniciar-sesion",
        "registro",
        "terminos",
        "verificar-correo",
        "reenviar-verificacion",
        "salir",
        "publicar",
        "personas",
        "perfil",
        "mi-perfil",
        "mensaje",
        "mensajes",
        "notificaciones",
        "control-educativo",
        "publicacion",
        "reportar",
        "eliminar-publicacion",
        "static",
    )
    first_segment = filename.split("/", 1)[0]
    if first_segment in protected_prefixes:
        abort(404)

    root_dir = Path(app.root_path).resolve()
    candidate = (root_dir / filename).resolve()
    if root_dir in candidate.parents and candidate.is_file() and candidate.suffix != ".py":
        return send_from_directory(root_dir, filename)

    static_subdir = (root_dir / "static").resolve()
    sub_candidate = (static_subdir / filename).resolve()
    if static_subdir in sub_candidate.parents and sub_candidate.is_file():
        return send_from_directory(static_subdir, filename)

    abort(404)


def csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


@app.before_request
def protect_state_changing_requests():
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        expected = session.get("_csrf_token", "")
        supplied = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
        if not expected or not supplied or not hmac.compare_digest(expected, supplied):
            abort(400, description="El formulario venció. Actualiza la página e inténtalo de nuevo.")


def now_utc():
    return datetime.now(timezone.utc)


def ensure_setup():
    """Crea índices y la cuenta inicial de Control Educativo si aún no existen."""
    try:
        users_collection.create_index("correo", unique=True, name="uq_usuarios_correo")
        users_collection.create_index(
            [("activo", 1), ("created_at", -1), ("_id", -1)],
            name="ix_usuarios_activo_fecha_id",
        )
        users_collection.create_index(
            [("rol", 1), ("created_at", -1), ("_id", -1)],
            name="ix_usuarios_rol_fecha_id",
        )
        posts_collection.create_index([("estado", 1), ("created_at", -1)], name="ix_publicaciones_estado_fecha")
        posts_collection.create_index(
            [("estado", 1), ("created_at", -1), ("_id", -1)],
            name="ix_publicaciones_estado_fecha_id",
        )
        reports_collection.create_index(
            [("publicacion_id", 1), ("reportante_id", 1)], unique=True,
            partialFilterExpression={"estado": "open"}, name="uq_reporte_abierto_por_usuario",
        )
        reports_collection.create_index([("estado", 1), ("created_at", -1)], name="ix_reportes_estado_fecha")
        messages_collection.create_index([("estado", 1), ("created_at", -1)], name="ix_mensajes_estado_fecha")
        messages_collection.create_index([("remitente_id", 1), ("destinatario_id", 1), ("created_at", -1)], name="ix_mensajes_conversacion")
        notifications_collection.create_index([("usuario_id", 1), ("leida", 1), ("created_at", -1)], name="ix_notificaciones_usuario")
        email_tokens_collection.create_index("token_hash", unique=True, name="uq_verificacion_token")
        email_tokens_collection.create_index("expires_at", expireAfterSeconds=0, name="ttl_verificacion_expira")

        email = os.environ.get("CETIS_ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("CETIS_ADMIN_PASSWORD", "")
        if email and password and INSTITUTIONAL_EMAIL_RE.fullmatch(email):
            if not users_collection.find_one({"correo": email}):
                users_collection.insert_one({
                    "nombre": "Control Educativo",
                    "correo": email,
                    "grupo": "Institución",
                    "password_hash": generate_password_hash(password),
                    "rol": "staff",
                    "activo": True,
                    "email_verificado": True,
                    "created_at": now_utc(),
                })
                print(f"Cuenta de Control Educativo ({email}) creada automáticamente.")
    except PyMongoError as exc:
        print(f"Aviso: No se pudo completar la inicialización automática de MongoDB: {exc}")


# Ejecutar la inicialización automáticamente al arrancar el servidor (Gunicorn / Render)
ensure_setup()


class User(UserMixin):
    def __init__(self, document):
        self.id = str(document["_id"])
        self.name = document["nombre"]
        self.email = document["correo"]
        self.group_name = document["grupo"]
        self.password_hash = document["password_hash"]
        self.role = document.get("rol", "student")
        self.active = document.get("activo", True)
        self.created_at = document.get("created_at", now_utc())

    def get_id(self):
        return self.id

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


def as_user(document):
    return User(document) if document else None


def notify(user_id, title, body, kind, target=None):
    notifications_collection.insert_one({
        "usuario_id": user_id, "titulo": title, "contenido": body,
        "tipo": kind, "destino": target, "leida": False, "created_at": now_utc(),
    })


def public_user(document):
    if not document:
        return None
    user = as_user(document)
    user.bio = document.get("bio", "")
    user.photo = document.get("foto", "")
    return user


def detect_image_extension(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def send_verification_email(email, token):
    host = os.environ.get("SMTP_HOST", "").strip()
    sender = os.environ.get("SMTP_FROM", os.environ.get("SMTP_USER", "")).strip()
    if not host or not sender:
        raise RuntimeError("SMTP no está configurado.")
    base_url = os.environ.get("CETIS_PUBLIC_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
    verification_url = f"{base_url}{url_for('verify_email', token=token)}"
    message = EmailMessage()
    message["Subject"] = "Confirma tu correo de CETISConect"
    message["From"] = sender
    message["To"] = email
    message.set_content(
        "Para confirmar que tienes acceso a este correo y activar tu cuenta de CETISConect, "
        f"abre este enlace dentro de los próximos 30 minutos:\n\n{verification_url}\n\n"
        "Si no solicitaste esta cuenta, puedes ignorar este mensaje."
    )
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=15) as server:
        server.ehlo()
        if os.environ.get("SMTP_USE_TLS", "1").lower() in {"1", "true", "yes"}:
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
        smtp_user = os.environ.get("SMTP_USER", "")
        if smtp_user:
            server.login(smtp_user, os.environ.get("SMTP_PASSWORD", ""))
        server.send_message(message)


def create_email_verification(user_doc):
    now = now_utc()
    recent = email_tokens_collection.find_one({
        "correo": user_doc["correo"], "created_at": {"$gt": now - timedelta(seconds=60)},
    })
    if recent:
        raise RuntimeError("Espera un minuto antes de solicitar otro correo.")
    token = secrets.token_urlsafe(32)
    email_tokens_collection.delete_many({"usuario_id": user_doc["_id"]})
    email_tokens_collection.insert_one({
        "usuario_id": user_doc["_id"], "correo": user_doc["correo"],
        "token_hash": hashlib.sha256(token.encode("utf-8")).hexdigest(),
        "created_at": now, "expires_at": now + timedelta(minutes=30),
    })
    try:
        send_verification_email(user_doc["correo"], token)
    except Exception:
        email_tokens_collection.delete_many({"usuario_id": user_doc["_id"]})
        raise


@app.context_processor
def navigation_context():
    unread = 0
    if current_user.is_authenticated:
        unread = notifications_collection.count_documents({
            "usuario_id": ObjectId(current_user.id), "leida": False,
        })
    return {
        "unread_notifications": unread,
        "csrf_token": csrf_token,
        "semester_options": SEMESTER_OPTIONS,
        "group_letters": GROUP_LETTERS,
    }


def object_id(value):
    if not ObjectId.is_valid(value):
        abort(404)
    return ObjectId(value)


def staff_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.role != "staff":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


@login_manager.user_loader
def load_user(user_id):
    if not ObjectId.is_valid(user_id):
        return None
    document = users_collection.find_one({"_id": ObjectId(user_id), "activo": True})
    if document and not INSTITUTIONAL_EMAIL_RE.fullmatch(document.get("correo", "")):
        return None
    return as_user(document)


@app.route("/")
def index():
    posts = []
    try:
        page = max(int(request.args.get("pagina", "1")), 1)
    except (TypeError, ValueError):
        page = 1
    has_next = False
    if current_user.is_authenticated:
        pipeline = [
            {"$match": {"estado": "published"}},
            {"$sort": {"created_at": -1, "_id": -1}},
            {"$skip": (page - 1) * PAGE_SIZE},
            {"$limit": PAGE_SIZE + 1},
            {"$lookup": {
                "from": "usuarios",
                "localField": "usuario_id",
                "foreignField": "_id",
                "as": "autor",
            }},
            {"$unwind": {"path": "$autor", "preserveNullAndEmptyArrays": True}},
            {"$project": {
                "_id": 1,
                "usuario_id": 1,
                "contenido": 1,
                "created_at": 1,
                "estado": 1,
                "autor.nombre": 1,
                "autor.grupo": 1,
                "autor.foto": 1,
            }},
        ]
        results = list(posts_collection.aggregate(pipeline))
        has_next = len(results) > PAGE_SIZE
        for document in results[:PAGE_SIZE]:
            document["id"] = str(document["_id"])
            document["user_id"] = str(document["usuario_id"])
            document["body"] = document["contenido"]
            document["status"] = document["estado"]
            author = document.get("autor") or {}
            document["author"] = {
                "name": author.get("nombre", "Cuenta no disponible"),
                "group_name": author.get("grupo", ""),
                "photo": author.get("foto", ""),
            }
            posts.append(document)
    return render_template(
        "index.html", posts=posts, page=page,
        has_previous=page > 1, has_next=has_next,
    )


@app.route("/registro", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        semester = request.form.get("semester", "").strip()
        group_letter = request.form.get("group_letter", "").strip().upper()
        group_name = f"{semester}{group_letter}"
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        accepted_terms = request.form.get("accept_terms") == "on"
        valid_email = INSTITUTIONAL_EMAIL_RE.fullmatch(email)
        if not 2 <= len(name) <= 60:
            flash("Escribe un nombre de 2 a 60 caracteres.", "error")
        elif not valid_email:
            flash("Usa tu correo institucional terminado en @cetis26.edu.mx.", "error")
        elif semester not in SEMESTER_OPTIONS or group_letter not in GROUP_LETTERS:
            flash("Selecciona un semestre y grupo válidos.", "error")
        elif len(password) < 10 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            flash("La contraseña debe tener al menos 10 caracteres, letras y números.", "error")
        elif password != confirm:
            flash("Las contraseñas no coinciden.", "error")
        elif not accepted_terms:
            flash("Debes aceptar los términos y condiciones para crear tu cuenta.", "error")
        elif users_collection.find_one({"correo": email}):
            flash("Ya existe una cuenta con ese correo.", "error")
        else:
            user_doc = {
                "nombre": name, "correo": email, "grupo": group_name,
                "semestre": semester, "grupo_letra": group_letter,
                "password_hash": generate_password_hash(password), "rol": "student",
                "activo": True, "created_at": now_utc(), "bio": "", "foto": "",
                "terminos_version": TERMS_VERSION, "terminos_aceptados_en": now_utc(),
                "email_verificado": False,
            }
            try:
                result = users_collection.insert_one(user_doc)
            except DuplicateKeyError:
                flash("Ya existe una cuenta con ese correo.", "error")
            else:
                created_user = users_collection.find_one({"_id": result.inserted_id})
                smtp_ready = bool(os.environ.get("SMTP_HOST", "").strip() and os.environ.get("SMTP_FROM", os.environ.get("SMTP_USER", "")).strip())
                if not smtp_ready:
                    users_collection.update_one({"_id": result.inserted_id}, {"$set": {
                        "activo": False, "verificacion_estado": "pending_manual",
                    }})
                    for admin in users_collection.find({"rol": "staff", "activo": True}, {"_id": 1}):
                        notify(admin["_id"], "Cuenta por validar", f"{name} solicitó acceso con {email}; coteja sus datos institucionales.", "account_review", url_for("dashboard"))
                    flash("Tu solicitud quedó pendiente. Control Educativo debe cotejar tu correo con los registros institucionales y activar la cuenta.", "info")
                    return redirect(url_for("login"))
                try:
                    create_email_verification(created_user)
                except Exception as exc:
                    users_collection.delete_one({"_id": result.inserted_id})
                    email_tokens_collection.delete_many({"usuario_id": result.inserted_id})
                    if "no está configurado" in str(exc):
                        flash("No se pudo enviar la verificación: Control Educativo debe configurar el correo SMTP institucional.", "error")
                    elif "Espera un minuto" in str(exc):
                        flash(str(exc), "error")
                    else:
                        flash("No se pudo enviar el correo de verificación. Revisa la configuración SMTP e inténtalo otra vez.", "error")
                else:
                    flash("Te enviamos un enlace. Confirma tu correo para activar la cuenta.", "success")
                    return redirect(url_for("login"))
    return render_template("auth.html", mode="register")


@app.get("/terminos")
def terms():
    return render_template("terms.html")


@app.route("/iniciar-sesion", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        if not INSTITUTIONAL_EMAIL_RE.fullmatch(email):
            flash("Solo se permite iniciar sesión con un correo @cetis26.edu.mx.", "error")
            return render_template("auth.html", mode="login")
        account_type = request.form.get("account_type", "student").strip()
        user_doc = users_collection.find_one({"correo": email})
        user = as_user(user_doc)
        account_type_matches = bool(user_doc and (
            (account_type == "staff" and user_doc.get("rol") == "staff")
            or (account_type == "student" and user_doc.get("rol", "student") != "staff")
        ))
        email_verified = user_doc.get("email_verificado", True) if user_doc else False
        manually_approved = bool(user_doc and user_doc.get("verificacion_estado") == "institutional_manual")
        if user and user.active and account_type_matches and (email_verified or manually_approved) and user.check_password(request.form.get("password", "")):
            session.clear()
            session.permanent = True
            login_user(user)
            return redirect(url_for("index"))
        if user and not email_verified and not manually_approved:
            if user_doc.get("verificacion_estado") == "pending_manual":
                flash("Tu cuenta está pendiente de validación por Control Educativo.", "info")
            else:
                flash("Confirma tu correo antes de iniciar sesión. Puedes solicitar otro enlace aquí.", "info")
            return render_template("auth.html", mode="login", pending_email=email)
        flash("No pudimos validar tus datos. Revisa correo y contraseña.", "error")
    return render_template("auth.html", mode="login")


@app.get("/verificar-correo")
def verify_email():
    token = request.args.get("token", "")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    record = email_tokens_collection.find_one({"token_hash": token_hash, "expires_at": {"$gt": now_utc()}})
    if not record:
        flash("El enlace no es válido o ya venció. Solicita uno nuevo.", "error")
        return redirect(url_for("login"))
    user_doc = users_collection.find_one({"_id": record["usuario_id"], "correo": record["correo"], "activo": True})
    if not user_doc:
        email_tokens_collection.delete_many({"usuario_id": record["usuario_id"]})
        flash("No encontramos una cuenta pendiente para ese enlace.", "error")
        return redirect(url_for("register"))
    users_collection.update_one({"_id": user_doc["_id"]}, {"$set": {
        "email_verificado": True, "correo_verificado_en": now_utc(),
    }})
    email_tokens_collection.delete_many({"usuario_id": user_doc["_id"]})
    login_user(as_user(user_doc))
    flash("Correo confirmado. Tu cuenta ya está activa.", "success")
    return redirect(url_for("index"))


@app.post("/reenviar-verificacion")
def resend_verification():
    email = request.form.get("email", "").strip().lower()
    if INSTITUTIONAL_EMAIL_RE.fullmatch(email):
        user_doc = users_collection.find_one({"correo": email, "email_verificado": False, "activo": True})
        if user_doc:
            try:
                create_email_verification(user_doc)
            except Exception:
                pass
    flash("Si hay una cuenta pendiente con ese correo, enviaremos un enlace de verificación.", "info")
    return redirect(url_for("login"))


@app.post("/salir")
@login_required
def logout():
    logout_user()
    flash("Sesión cerrada.", "success")
    return redirect(url_for("index"))


@app.post("/publicar")
@login_required
def create_post():
    body = request.form.get("body", "").strip()
    mood = request.form.get("mood", "").strip()
    if not 1 <= len(body) <= 1000:
        flash("Tu publicación debe tener entre 1 y 1000 caracteres.", "error")
    else:
        post = {
            "contenido": body, "created_at": now_utc(), "estado": "pending",
            "usuario_id": ObjectId(current_user.id),
        }
        if mood in POST_MOODS:
            post["mood"] = mood
        posts_collection.insert_one(post)
        staff = list(users_collection.find({"rol": "staff", "activo": True}, {"_id": 1}))
        for admin in staff:
            notify(admin["_id"], "Publicación por revisar", f"{current_user.name} envió una publicación para moderación.", "post_review", url_for("dashboard"))
        flash("Publicación enviada. Aparecerá en el muro cuando Control Educativo la apruebe.", "success")
    return redirect(url_for("index"))


@app.get("/personas")
@login_required
def people():
    query = request.args.get("q", "").strip()
    filters = {"activo": True, "_id": {"$ne": ObjectId(current_user.id)}}
    if query:
        safe_query = re.escape(query[:50])
        filters["$or"] = [{"nombre": {"$regex": safe_query, "$options": "i"}},
                          {"grupo": {"$regex": safe_query, "$options": "i"}}]
    people_list = [public_user(doc) for doc in users_collection.find(filters).sort("nombre", 1).limit(100)]
    return render_template("people.html", people=people_list, query=query)


@app.get("/perfil/<user_id>")
@login_required
def profile(user_id):
    person = public_user(users_collection.find_one({"_id": object_id(user_id), "activo": True}))
    if not person:
        abort(404)
    own_posts = []
    own_filter = {"usuario_id": ObjectId(person.id), "estado": {"$in": ["published", "pending", "rejected"]} if person.id == current_user.id else "published"}
    for doc in posts_collection.find(own_filter).sort("created_at", -1).limit(20):
        own_posts.append({"id": str(doc["_id"]), "body": doc["contenido"], "created_at": doc["created_at"], "status": doc["estado"]})
    return render_template("profile.html", person=person, own_posts=own_posts, is_self=person.id == current_user.id)


@app.route("/mi-perfil/editar", methods=["GET", "POST"])
@login_required
def edit_profile():
    user_oid = ObjectId(current_user.id)
    user_doc = users_collection.find_one({"_id": user_oid})
    if request.method == "POST":
        bio = request.form.get("bio", "").strip()
        if len(bio) > 300:
            flash("La biografía puede tener hasta 300 caracteres.", "error")
            return redirect(url_for("edit_profile"))
        updates = {"bio": bio}
        photo = request.files.get("photo")
        if photo and photo.filename:
            data = photo.read(MAX_PROFILE_IMAGE_BYTES + 1)
            ext = detect_image_extension(data)
            if len(data) > MAX_PROFILE_IMAGE_BYTES or not ext:
                flash("Sube una imagen PNG, JPG, GIF o WEBP de máximo 2 MB.", "error")
                return redirect(url_for("edit_profile"))
            UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
            filename = f"{user_oid}-{uuid.uuid4().hex}{ext}"
            (UPLOAD_FOLDER / secure_filename(filename)).write_bytes(data)
            updates["foto"] = f"uploads/profiles/{filename}"
        users_collection.update_one({"_id": user_oid}, {"$set": updates})
        flash("Tu perfil se actualizó.", "success")
        return redirect(url_for("profile", user_id=current_user.id))
    return render_template("edit_profile.html", person=public_user(user_doc))


@app.post("/mensaje/<user_id>")
@login_required
def send_message(user_id):
    recipient_oid = object_id(user_id)
    recipient = users_collection.find_one({"_id": recipient_oid, "activo": True})
    body = request.form.get("body", "").strip()
    if not recipient or recipient_oid == ObjectId(current_user.id):
        abort(404)
    if not 1 <= len(body) <= 1000:
        flash("El mensaje debe tener entre 1 y 1000 caracteres.", "error")
    else:
        direct_staff_notice = current_user.role == "staff" and recipient.get("rol") == "student"
        message_doc = {
            "remitente_id": ObjectId(current_user.id), "destinatario_id": recipient_oid,
            "contenido": body,
            "estado": "approved" if direct_staff_notice else "pending",
            "created_at": now_utc(),
        }
        if direct_staff_notice:
            message_doc.update({
                "reviewed_at": now_utc(), "revisado_por": ObjectId(current_user.id),
                "tipo": "staff_notice",
            })
        messages_collection.insert_one(message_doc)
        if direct_staff_notice:
            notify(recipient_oid, "Aviso de Control Educativo", "Tienes un nuevo mensaje privado de Control Educativo.", "staff_message", url_for("inbox"))
            flash("El mensaje se envió directamente al buzón de la persona.", "success")
        else:
            for admin in users_collection.find({"rol": "staff", "activo": True}, {"_id": 1}):
                notify(admin["_id"], "Mensaje por revisar", f"{current_user.name} envió un mensaje para moderación.", "message_review", url_for("dashboard"))
            flash("Tu mensaje se envió a revisión. La otra persona lo recibirá si Control Educativo lo aprueba.", "success")
    return redirect(url_for("profile", user_id=user_id))


@app.get("/mensajes")
@login_required
def inbox():
    user_oid = ObjectId(current_user.id)
    docs = list(messages_collection.find({"$or": [
        {"remitente_id": user_oid, "estado": {"$in": ["pending", "approved", "rejected"]}},
        {"destinatario_id": user_oid, "estado": "approved"},
    ]}).sort("created_at", -1).limit(100))
    items = []
    for doc in docs:
        sender = users_collection.find_one({"_id": doc["remitente_id"]})
        recipient = users_collection.find_one({"_id": doc["destinatario_id"]})
        doc.update({"id": str(doc["_id"]), "sender": public_user(sender), "recipient": public_user(recipient),
                    "mine": doc["remitente_id"] == user_oid})
        items.append(doc)
    return render_template("inbox.html", messages=items)


@app.get("/notificaciones")
@login_required
def notifications():
    user_oid = ObjectId(current_user.id)
    notifications_collection.update_many({"usuario_id": user_oid, "leida": False}, {"$set": {"leida": True}})
    items = list(notifications_collection.find({"usuario_id": user_oid}).sort("created_at", -1).limit(100))
    for item in items:
        item["id"] = str(item["_id"])
    return render_template("notifications.html", notifications=items)


@app.post("/control-educativo/publicacion/<post_id>/<decision>")
@staff_required
def moderate_post(post_id, decision):
    if decision not in {"aprobar", "rechazar"}:
        abort(404)
    post_oid = object_id(post_id)
    status = "published" if decision == "aprobar" else "rejected"
    post = posts_collection.find_one_and_update(
        {"_id": post_oid, "estado": "pending"}, {"$set": {"estado": status, "reviewed_at": now_utc()}}
    )
    if not post:
        abort(404)
    notify(post["usuario_id"], "Publicación aprobada" if status == "published" else "Publicación rechazada",
           "Tu publicación ya aparece en el muro." if status == "published" else "Control Educativo rechazó tu publicación. Puedes editarla y volver a enviarla.",
           "post_approved" if status == "published" else "post_rejected", url_for("index"))
    flash("La publicación fue " + ("aprobada." if status == "published" else "rechazada."), "success")
    return redirect(url_for("dashboard"))


@app.route("/publicacion/<post_id>/editar", methods=["GET", "POST"])
@login_required
def edit_post(post_id):
    post_oid = object_id(post_id)
    post = posts_collection.find_one({"_id": post_oid})
    if not post:
        abort(404)
    if post["usuario_id"] != ObjectId(current_user.id):
        abort(403)
    if request.method == "POST":
        body = request.form.get("body", "").strip()
        if not 1 <= len(body) <= 1000:
            flash("La publicación debe tener entre 1 y 1000 caracteres.", "error")
        else:
            posts_collection.update_one({"_id": post_oid}, {"$set": {
                "contenido": body, "estado": "pending", "updated_at": now_utc(),
            }})
            flash("Cambios guardados. La publicación volverá a aparecer cuando se apruebe.", "success")
            return redirect(url_for("profile", user_id=current_user.id))
    return render_template("edit_post.html", post=post)


@app.post("/control-educativo/mensaje/<message_id>/<decision>")
@staff_required
def moderate_message(message_id, decision):
    if decision not in {"aprobar", "rechazar"}:
        abort(404)
    message_oid = object_id(message_id)
    status = "approved" if decision == "aprobar" else "rejected"
    message = messages_collection.find_one_and_update(
        {"_id": message_oid, "estado": "pending"}, {"$set": {"estado": status, "reviewed_at": now_utc()}}
    )
    if not message:
        abort(404)
    if status == "approved":
        sender = users_collection.find_one({"_id": message["remitente_id"]})
        notify(message["destinatario_id"], "Nuevo mensaje", f"{sender.get('nombre', 'Una persona')} te envió un mensaje.", "message_received", url_for("inbox"))
    notify(message["remitente_id"], "Mensaje aprobado" if status == "approved" else "Mensaje rechazado",
           "Tu mensaje fue aprobado y enviado." if status == "approved" else "Control Educativo rechazó tu mensaje.",
           "message_approved" if status == "approved" else "message_rejected", url_for("inbox"))
    flash("El mensaje fue " + ("aprobado y entregado." if status == "approved" else "rechazado."), "success")
    return redirect(url_for("dashboard"))


@app.post("/control-educativo/usuario/<user_id>/mensaje")
@staff_required
def staff_message_user(user_id):
    recipient_oid = object_id(user_id)
    recipient = users_collection.find_one({"_id": recipient_oid, "activo": True, "rol": "student"})
    body = request.form.get("body", "").strip()
    if not recipient or recipient_oid == ObjectId(current_user.id):
        abort(404)
    if not 1 <= len(body) <= 1000:
        flash("El aviso debe tener entre 1 y 1000 caracteres.", "error")
        return redirect(url_for("dashboard"))
    messages_collection.insert_one({
        "remitente_id": ObjectId(current_user.id), "destinatario_id": recipient_oid,
        "contenido": body, "estado": "approved", "created_at": now_utc(),
        "reviewed_at": now_utc(), "revisado_por": ObjectId(current_user.id),
        "tipo": "staff_notice",
    })
    notify(recipient_oid, "Aviso de Control Educativo", "Tienes un nuevo aviso privado de Control Educativo.", "staff_message", url_for("inbox"))
    flash(f"Aviso enviado a {recipient['nombre']}.", "success")
    return redirect(url_for("dashboard"))


@app.post("/reportar/<post_id>")
@login_required
def report_post(post_id):
    post_oid = object_id(post_id)
    post = posts_collection.find_one({"_id": post_oid})
    if not post:
        abort(404)
    category = request.form.get("category", "").strip()
    reason = request.form.get("reason", "").strip()
    if post["usuario_id"] == ObjectId(current_user.id):
        flash("No puedes reportar tu propia publicación.", "error")
    elif category not in REPORT_CATEGORIES:
        flash("Selecciona una categoría válida para el reporte.", "error")
    elif reason and not 5 <= len(reason) <= 300:
        flash("El detalle opcional debe tener entre 5 y 300 caracteres.", "error")
    elif reports_collection.find_one({
        "publicacion_id": post_oid, "reportante_id": ObjectId(current_user.id), "estado": "open"
    }):
        flash("Ya enviaste un reporte para esta publicación.", "info")
    else:
        try:
            reports_collection.insert_one({
                "categoria": category, "motivo": reason or category,
                "created_at": now_utc(), "estado": "open",
                "publicacion_id": post_oid, "reportante_id": ObjectId(current_user.id),
            })
        except DuplicateKeyError:
            flash("Ya enviaste un reporte para esta publicación.", "info")
        else:
            flash("Reporte enviado a Control Educativo.", "success")
    return redirect(url_for("index"))


@app.post("/eliminar-publicacion/<post_id>")
@login_required
def delete_post(post_id):
    post_oid = object_id(post_id)
    post = posts_collection.find_one({"_id": post_oid})
    if not post:
        abort(404)
    if post["usuario_id"] != ObjectId(current_user.id) and current_user.role != "staff":
        abort(403)
    posts_collection.update_one({"_id": post_oid}, {"$set": {"estado": "removed"}})
    reports_collection.update_many({"publicacion_id": post_oid}, {"$set": {"estado": "resolved"}})
    flash("Publicación retirada.", "success")
    return redirect(request.referrer or url_for("index"))


@app.get("/control-educativo")
@staff_required
def dashboard():
    pending_posts = []
    for doc in posts_collection.find({"estado": "pending"}).sort("created_at", 1):
        author = users_collection.find_one({"_id": doc["usuario_id"]})
        doc.update({"id": str(doc["_id"]), "author": public_user(author)})
        pending_posts.append(doc)
    pending_messages = []
    for doc in messages_collection.find({"estado": "pending"}).sort("created_at", 1):
        sender = users_collection.find_one({"_id": doc["remitente_id"]})
        recipient = users_collection.find_one({"_id": doc["destinatario_id"]})
        doc.update({"id": str(doc["_id"]), "sender": public_user(sender), "recipient": public_user(recipient)})
        pending_messages.append(doc)
    reports = []
    for doc in reports_collection.find({"estado": "open"}).sort("created_at", -1):
        post = posts_collection.find_one({"_id": doc["publicacion_id"]})
        reporter = users_collection.find_one({"_id": doc["reportante_id"]})
        author = users_collection.find_one({"_id": post["usuario_id"]}) if post else None
        if not post or not reporter or not author:
            continue
        doc.update({
            "id": str(doc["_id"]), "post_id": str(post["_id"]),
            "category": doc.get("categoria", "Otro"),
            "reason": "" if doc.get("motivo") == doc.get("categoria") else doc["motivo"],
            "post": {"body": post["contenido"], "author": as_user(author)},
            "reporter": as_user(reporter),
        })
        reports.append(doc)
    user_status = request.args.get("estado", "all")
    user_role = request.args.get("rol", "all")
    user_filters = {}
    if user_status == "active":
        user_filters["activo"] = True
    elif user_status == "suspended":
        user_filters["activo"] = False
    else:
        user_status = "all"
    if user_role in {"student", "staff"}:
        user_filters["rol"] = user_role
    else:
        user_role = "all"

    users = []
    for doc in users_collection.find(user_filters).sort([("created_at", -1), ("_id", -1)]):
        user = as_user(doc)
        user.id = str(doc["_id"])
        user.email_verified = doc.get("email_verificado", True)
        user.verification_pending = not user.email_verified and doc.get("verificacion_estado") != "institutional_manual"
        users.append(user)
    metrics = {
        "active_users": users_collection.count_documents({"activo": True}),
        "published_posts": posts_collection.count_documents({"estado": "published"}),
        "pending_posts": len(pending_posts),
        "open_reports": reports_collection.count_documents({"estado": "open"}),
        "resolved_reports": reports_collection.count_documents({"estado": "resolved"}),
    }
    return render_template(
        "admin.html", reports=reports, users=users, pending_posts=pending_posts,
        pending_messages=pending_messages,
        user_status=user_status, user_role=user_role, polling_seconds=60, metrics=metrics,
    )


@app.get("/control-educativo/consultas")
@staff_required
def data_reports():
    dataset = request.args.get("tipo", "reportes")
    dataset_labels = {
        "usuarios": "Cuentas",
        "publicaciones": "Publicaciones",
        "reportes": "Reportes de comunidad",
        "mensajes": "Mensajes privados",
    }
    collections = {
        "usuarios": users_collection,
        "publicaciones": posts_collection,
        "reportes": reports_collection,
        "mensajes": messages_collection,
    }
    allowed_status = {
        "usuarios": ("all", "active", "suspended", "pending"),
        "publicaciones": ("all", "pending", "published", "rejected", "removed"),
        "reportes": ("all", "open", "resolved"),
        "mensajes": ("all", "pending", "approved", "rejected"),
    }
    status_labels = {
        "active": "Activa",
        "suspended": "Suspendida",
        "pending": "Pendiente",
        "published": "Publicada",
        "rejected": "Rechazada",
        "removed": "Retirada",
        "open": "Abierto",
        "resolved": "Atendido",
        "approved": "Aprobado",
    }
    if dataset not in collections:
        abort(400, description="Selecciona un módulo válido para la consulta.")

    status = request.args.get("estado", "all")
    if status not in allowed_status[dataset]:
        status = "all"
    query_text = request.args.get("q", "").strip()[:80]
    start_text = request.args.get("desde", "").strip()
    end_text = request.args.get("hasta", "").strip()
    date_filter = {}
    try:
        if start_text:
            date_filter["$gte"] = datetime.strptime(start_text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if end_text:
            date_filter["$lt"] = (
                datetime.strptime(end_text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                + timedelta(days=1)
            )
    except ValueError:
        abort(400, description="Usa fechas válidas en formato año-mes-día.")
    if start_text and end_text and start_text > end_text:
        abort(400, description="La fecha inicial no puede ser posterior a la fecha final.")

    filters = {}
    if date_filter:
        filters["created_at"] = date_filter
    if dataset == "usuarios":
        if status == "active":
            filters["activo"] = True
        elif status == "suspended":
            filters["activo"] = False
        elif status == "pending":
            filters["activo"] = True
            filters["email_verificado"] = False
            filters["verificacion_estado"] = {"$ne": "institutional_manual"}
        if query_text:
            pattern = re.escape(query_text)
            filters["$or"] = [
                {"nombre": {"$regex": pattern, "$options": "i"}},
                {"correo": {"$regex": pattern, "$options": "i"}},
                {"grupo": {"$regex": pattern, "$options": "i"}},
            ]
    elif dataset == "publicaciones":
        if status != "all":
            filters["estado"] = status
        if query_text:
            filters["contenido"] = {"$regex": re.escape(query_text), "$options": "i"}
    elif dataset == "reportes":
        if status != "all":
            filters["estado"] = status
        if query_text:
            pattern = re.escape(query_text)
            filters["$or"] = [
                {"categoria": {"$regex": pattern, "$options": "i"}},
                {"motivo": {"$regex": pattern, "$options": "i"}},
            ]
    else:
        if status != "all":
            filters["estado"] = status
        if query_text:
            filters["contenido"] = {"$regex": re.escape(query_text), "$options": "i"}

    exporting = request.args.get("export") == "csv"
    result_count = collections[dataset].count_documents(filters)
    row_limit = 5001 if exporting else 101
    documents = list(
        collections[dataset]
        .find(filters)
        .sort([("created_at", -1), ("_id", -1)])
        .limit(row_limit)
    )
    truncated = result_count > (5000 if exporting else 100)
    documents = documents[:5000 if exporting else 100]
    rows = []
    for document in documents:
        created_at = document.get("created_at")
        date_label = created_at.strftime("%Y-%m-%d %H:%M UTC") if created_at else "Sin fecha"
        record_status = document.get("estado", "")
        if dataset == "usuarios":
            if not document.get("activo", True):
                record_status = "suspended"
            elif (
                not document.get("email_verificado", True)
                and document.get("verificacion_estado") != "institutional_manual"
            ):
                record_status = "pending"
            else:
                record_status = "active"
            detail = (
                f"{'Control Educativo' if document.get('rol') == 'staff' else 'Estudiante'} · "
                f"{document.get('grupo', 'Sin grupo')}"
            )
        elif dataset == "publicaciones":
            author = users_collection.find_one(
                {"_id": document.get("usuario_id")}, {"grupo": 1}
            ) or {}
            detail = (
                f"Grupo: {author.get('grupo', 'No disponible')} · "
                f"{len(document.get('contenido', ''))} caracteres"
            )
        elif dataset == "reportes":
            detail = document.get("categoria", "Sin categoría")
        else:
            detail = (
                f"{len(document.get('contenido', ''))} caracteres · "
                f"{'Aviso institucional' if document.get('tipo') == 'staff_notice' else 'Mensaje privado'}"
            )
        rows.append({
            "Folio": str(document["_id"])[:8],
            "Estado": status_labels.get(record_status, record_status or "Sin estado"),
            "Detalle": detail,
            "Fecha": date_label,
        })

    totals = {
        "active_users": users_collection.count_documents({"activo": True}),
        "pending_users": users_collection.count_documents({
            "activo": True, "email_verificado": False,
            "verificacion_estado": {"$ne": "institutional_manual"},
        }),
        "published_posts": posts_collection.count_documents({"estado": "published"}),
        "pending_posts": posts_collection.count_documents({"estado": "pending"}),
        "open_reports": reports_collection.count_documents({"estado": "open"}),
        "resolved_reports": reports_collection.count_documents({"estado": "resolved"}),
        "pending_messages": messages_collection.count_documents({"estado": "pending"}),
    }
    category_totals = list(reports_collection.aggregate([
        {"$group": {"_id": "$categoria", "total": {"$sum": 1}}},
        {"$sort": {"total": -1, "_id": 1}},
    ]))
    headers = ["Folio", "Estado", "Detalle", "Fecha"]
    if exporting:
        output = io.StringIO(newline="")
        output.write("\ufeff")
        writer = csv.DictWriter(output, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            safe_row = {
                key: ("'" + value if isinstance(value, str) and value[:1] in {"=", "+", "-", "@", "\t", "\r"} else value)
                for key, value in row.items()
            }
            writer.writerow(safe_row)
        filename = f"cetisconect_{dataset}_{now_utc().date().isoformat()}.csv"
        return Response(
            output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return render_template(
        "reports.html",
        dataset=dataset,
        dataset_labels=dataset_labels,
        dataset_statuses=allowed_status[dataset],
        status=status,
        status_labels=status_labels,
        query_text=query_text,
        start_text=start_text,
        end_text=end_text,
        result_count=result_count,
        search_placeholder={
            "usuarios": "Nombre, correo o grupo",
            "publicaciones": "Palabras de la publicación",
            "reportes": "Motivo o categoría",
            "mensajes": "Palabras del mensaje",
        }[dataset],
        rows=rows,
        headers=headers,
        truncated=truncated,
        totals=totals,
        category_totals=category_totals,
    )


@app.post("/control-educativo/reporte/<report_id>/resolver")
@staff_required
def resolve_report(report_id):
    result = reports_collection.update_one(
        {"_id": object_id(report_id)}, {"$set": {"estado": "resolved"}}
    )
    if result.matched_count == 0:
        abort(404)
    flash("Reporte marcado como atendido.", "success")
    return redirect(url_for("dashboard"))


@app.post("/control-educativo/reporte/<report_id>/eliminar")
@staff_required
def delete_report(report_id):
    result = reports_collection.delete_one({"_id": object_id(report_id)})
    if result.deleted_count == 0:
        abort(404)
    flash("Reporte eliminado.", "success")
    return redirect(url_for("dashboard"))


@app.post("/control-educativo/usuario/<user_id>/estado")
@staff_required
def toggle_user(user_id):
    user_oid = object_id(user_id)
    user = users_collection.find_one({"_id": user_oid})
    if not user:
        abort(404)
    if user_oid == ObjectId(current_user.id):
        flash("No puedes suspender tu propia cuenta.", "error")
    elif not user.get("email_verificado", True):
        users_collection.update_one({"_id": user_oid}, {"$set": {
            "activo": True, "cuenta_validada_en": now_utc(),
            "verificacion_estado": "institutional_manual", "verificacion_por": ObjectId(current_user.id),
        }})
        notify(user_oid, "Cuenta activada", "Control Educativo cotejó tu correo con los registros institucionales y activó la cuenta. La bandeja de entrada no se confirmó por email.", "account_approved", url_for("login"))
        flash("Cuenta activada tras cotejarla con los registros institucionales. No se confirmó acceso a la bandeja de correo.", "success")
    else:
        users_collection.update_one({"_id": user_oid}, {"$set": {"activo": not user.get("activo", True)}})
        flash("Estado de cuenta actualizado.", "success")
    return redirect(url_for("dashboard"))


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="No tienes permiso para ver esta sección."), 403


@app.errorhandler(400)
def bad_request(error):
    message = getattr(error, "description", "No pudimos validar el formulario.")
    return render_template("error.html", code=400, message=message), 400


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="No encontramos esa página."), 404


@app.cli.command("init-db")
def init_db():
    """Comprueba MongoDB, crea índices y opcionalmente la cuenta institucional."""
    try:
        mongo_client.admin.command("ping")
        ensure_setup()
        print(f"MongoDB listo. Base de datos: {db.name}.")
    except PyMongoError as exc:
        raise RuntimeError(
            "No se pudo conectar a MongoDB. Revisa MONGO_URI, usuario/contraseña, red y acceso IP."
        ) from exc


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )

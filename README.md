# Paquete de recursos de CETISConect

## Estructura
- `app.py`: servidor web Flask, sesiones, muro, registro y Control Educativo.
- `templates/` y `static/`: interfaz HTML/CSS.
- `01_schema_validation.js`: esquema de validación e índices MongoDB.
- `02_data_seeding.js`: datos ficticios para una base de demostración limpia.
- `seed_demo.py`: crea cuentas que sí pueden iniciar sesión en una base `cetisconect_demo` separada.
- `tests/test_reports.py`: pruebas de integración en una base MongoDB temporal.
- `render.yaml`, `requirements-deploy.txt` y `wsgi.py`: punto de partida de despliegue en Render.
- `documentacion/Verificacion_Parcial2.md`: relación entre la lista de cotejo, las funciones implementadas y el registro de validación.
- `requirements.txt`: dependencias de Python.
- `.env.example`: nombres de las variables necesarias, sin claves reales.

## Puesta en marcha en Windows
1. Instala Python 3.10 o posterior y MongoDB Community Server. Inicia el servicio de MongoDB.
2. En PowerShell, dentro de esta carpeta, crea el entorno e instala dependencias:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. Configura una base MongoDB local y una clave privada para la sesión:
   ```powershell
   $env:MONGO_URI = "mongodb://127.0.0.1:27017/cetisconect_mongo"
   $env:CETIS_SECRET_KEY = "reemplaza-por-una-clave-aleatoria-larga"
   ```
4. Para crear la cuenta inicial del personal de Control Educativo en una base vacía, define credenciales institucionales:
   ```powershell
   $env:CETIS_ADMIN_EMAIL = "control@cetis26.edu.mx"
   $env:CETIS_ADMIN_PASSWORD = "elige-una-contrasena-segura"
   .\.venv\Scripts\python.exe -m flask --app app init-db
   ```
   `init-db` crea los índices operativos de la aplicación y crea la cuenta si todavía no existe. No cambia la contraseña de cuentas existentes.
5. Inicia la aplicación:
   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```
   Abre `http://127.0.0.1:5000` en el navegador.

## Esquema y datos de demostración
Para demo con cuentas que sí pueden iniciar sesión, usa una base separada. En PowerShell:
```powershell
$env:MONGO_URI = "mongodb://127.0.0.1:27017/cetisconect_demo"
$env:MONGO_DB_NAME = "cetisconect_demo"
$env:CETIS_SECRET_KEY = "clave-local-solo-para-demostracion"
python .\seed_demo.py
```
Credenciales sintéticas: `control.demo@cetis26.edu.mx` y `demo.uno@cetis26.edu.mx`; contraseña por defecto `Demo-Cetis-2026!` (puede reemplazarse con `CETIS_DEMO_PASSWORD`). No reutilices esta contraseña fuera de la demostración.

También puedes cargar el juego documental histórico solo en una base vacía seleccionada en la URI. Primero ejecuta el validador y luego el poblamiento:
```powershell
mongosh "mongodb://127.0.0.1:27017/cetisconect_demo" --file .\01_schema_validation.js
mongosh "mongodb://127.0.0.1:27017/cetisconect_demo" --file .\02_data_seeding.js
```
El script histórico usa identificadores fijos y no es idempotente; no lo ejecutes dos veces ni sobre datos de producción. Para cuentas que puedan iniciar sesión, usa `seed_demo.py`.

## Pruebas de integración
Con MongoDB local iniciado, las pruebas usan únicamente la base `cetisconect_test_reports` en el puerto local 27017; no consultan la base `cetisconect_mongo`. Instala dependencias y ejecuta desde PowerShell:
```powershell
python -m pip install -r requirements.txt
$env:MONGO_URI = "mongodb://127.0.0.1:27017/cetisconect_test_reports"
$env:MONGO_DB_NAME = "cetisconect_test_reports"
$env:CETIS_SECRET_KEY = "clave-temporal-de-pruebas"
python -m unittest discover -s tests -v
```
Las pruebas limpian solo los registros sintéticos que crean y no eliminan la base.

## Seguridad y límites
- No guardes archivos `.env` con secretos reales dentro del ZIP ni los subas a repositorios públicos.
- El registro y el inicio de sesión solo aceptan correos del dominio `@cetis26.edu.mx`; también se bloquean sesiones de cuentas antiguas con otro dominio. La comprobación oficial de matrícula queda sujeta a la institución. El registro pide semestre (1, 3 o 5) y grupo (A–N); el inicio de sesión pide correo, tipo de cuenta y contraseña.
- Para un despliegue real hacen falta HTTPS, respaldo, políticas de privacidad y un servidor WSGI de producción.

## Funciones incorporadas en la entrega
- Selectores de semestre (1, 3, 5) y grupo (A–N) en el registro; esos datos se guardan con la cuenta y no se vuelven a pedir al iniciar sesión.
- Contador de 0 a 1000 caracteres y botón Publicar desactivado mientras el campo esté vacío.
- Catálogo de categorías de reporte con detalle opcional.
- Confirmación antes de retirar publicaciones.
- Mostrar u ocultar la contraseña en registro e inicio de sesión.
- Actualización manual y automática cada 60 segundos en Control Educativo.
- Etiqueta opcional y discreta de estado de ánimo en las publicaciones.
- Perfiles públicos, búsqueda de personas, biografía y foto de perfil (máximo 2 MB).
- Términos y condiciones que deben aceptarse en el registro y aviso de privacidad básico.
- Publicaciones y mensajes privados enviados por estudiantes quedan pendientes hasta su revisión por Control Educativo.
- Notificaciones internas al aprobar/rechazar publicaciones y mensajes, y al entregar un mensaje.
- Mensajes privados de Control Educativo a estudiantes se entregan directamente; quedan registrados, llegan al buzón y generan una notificación.
- Buzón privado que solo muestra al destinatario los mensajes aprobados.
- Verificación de que la persona puede recibir correo mediante un enlace aleatorio de un solo uso con vigencia de 30 minutos.

Para comprobar que una persona recibe correo, configura `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` y `CETIS_PUBLIC_BASE_URL` con datos reales del proveedor institucional. `.env.example` solo contiene valores ilustrativos; el servidor SMTP y sus credenciales deben ser proporcionados por CETIS. Sin SMTP, las cuentas quedan pendientes para que Control Educativo coteje manualmente el correo con sus registros y las active; esto no comprueba que la bandeja reciba mensajes. En producción, `CETIS_PUBLIC_BASE_URL` debe ser una dirección HTTPS alcanzable por quien recibe el correo. El panel permite enviar un aviso directo a cada cuenta estudiantil activa; el mensaje queda en su buzón y se genera una notificación.

Para actualizar las validaciones e índices de MongoDB en una base existente, ejecuta en PowerShell `mongosh "mongodb://127.0.0.1:27017/cetisconect_mongo" --file .\01_schema_validation.js`. Este comando actualiza validadores e índices; no inserta registros de demostración.

## Preparación para despliegue (no publicado)
El blueprint de Render necesita una URI MongoDB Atlas configurada como variable `MONGO_URI`, una clave `CETIS_SECRET_KEY` y aprobación institucional antes de incluir personas reales. No uses bases escolares o correos de estudiantes para una demostración pública. El plan gratuito de Render puede suspenderse por inactividad y el disco es efímero; las fotos subidas al perfil no son persistentes en ese plan. Atlas Free tiene límites propios de almacenamiento y transferencia. Antes de publicar, acordar con el plantel la política de privacidad, responsables de moderación, HTTPS, respaldos y eliminación de información.

El despliegue queda preparado pero no se ejecutó porque no se proporcionó una cuenta de hosting ni la URI de la base aprobada. El archivo `render.yaml` no incluye contraseñas ni conecta por sí solo a una cuenta.

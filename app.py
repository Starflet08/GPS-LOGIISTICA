import os
import time
import json
import math
import hashlib
import secrets
import hmac
from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests
from flask import Flask, render_template, jsonify, request, send_from_directory, session, redirect, url_for
from werkzeug.security import check_password_hash
from dotenv import load_dotenv
from users_auth import SheetsUsers, UsersUnavailable


# ============================================================
# CONFIGURACION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_FILE)

app = Flask(__name__)
app.secret_key = os.getenv("HP_SESSION_SECRET") or secrets.token_hex(32)
app.extensions["hp_users_source"] = SheetsUsers()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.getenv("HP_COOKIE_SECURE", "0") == "1")
app.config["SESSION_COOKIE_NAME"] = os.getenv("HP_SESSION_COOKIE_NAME", "session")

@app.before_request
def hp_require_login():
    if request.endpoint in {"static", "pwa_manifest", "pwa_worker", "hp_login"}:
        return
    revoked = {email.strip().casefold() for email in os.getenv("HP_REVOKED_USERS", "").split(",") if email.strip()}
    from users_sessions import revision
    if str(session.get("hp_user", "")).casefold() in revoked or (session.get("hp_user") and session.get("hp_users_revision", 0) != revision(session["hp_user"])):
        session.clear()
    if not session.get("hp_user"):
        if request.path.startswith("/api/"):
            return jsonify(error="Sesión requerida"), 401
        return redirect(url_for("hp_login"))
    if request.path.startswith("/api/") and request.method not in {"GET", "HEAD", "OPTIONS"}:
        if request.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}:
            return jsonify(error="Origen no autorizado"), 403

@app.route("/login", methods=["GET", "POST"])
def hp_login():
    if session.get("hp_user"):
        return redirect(url_for("home"))
    error = ""
    if request.method == "POST":
        if os.getenv("HP_AUTH_SOURCE", "env").strip().lower() == "sheets":
            try:
                from users_sessions import revision
                login_email = request.form.get("user", "").strip().casefold()
                login_revision = revision(login_email)
                user = app.extensions["hp_users_source"].authenticate(
                    request.form.get("user", ""), request.form.get("password", ""))
                if user:
                    if revision(user.email) != login_revision:
                        raise UsersUnavailable("El acceso cambió durante la consulta. Inicia sesión nuevamente.")
                    session.clear()
                    session.update(hp_user=user.email, hp_name=user.name, hp_role=user.role,
                                   hp_auth_source="sheets", hp_csrf=secrets.token_hex(32))
                    from users_sessions import revision
                    session["hp_users_revision"] = login_revision
                    return redirect(url_for("home"))
                error = "Credenciales incorrectas."
            except UsersUnavailable as failure:
                error = str(failure)
        else:
            user = os.getenv("HP_LOGIN_USER", "")
            password_hash = os.getenv("HP_LOGIN_PASSWORD_HASH", "")
            if not user or not password_hash:
                error = "Configura las credenciales HP en el archivo .env."
            elif hmac.compare_digest(request.form.get("user", "").encode(), user.encode()) and check_password_hash(password_hash, request.form.get("password", "")):
                session.clear()
                session["hp_user"] = user
                session["hp_csrf"] = secrets.token_hex(32)
                return redirect(url_for("home"))
            else:
                error = "Credenciales incorrectas."
    return render_template("login.html", error=error)

from users_admin import register_users_admin
register_users_admin(app)
from role_permissions import register_role_permissions
register_role_permissions(app)


@app.post("/logout")
def hp_logout():
    if not hmac.compare_digest(request.form.get("csrf", ""), session.get("hp_csrf", "invalid")):
        return "Solicitud inválida", 403
    session.clear()
    return redirect(url_for("hp_login"))


API_URL = os.getenv(
    "TRACKSOLID_API_URL",
    "https://us-open.tracksolidpro.com/route/rest"
)

ACCOUNT = os.getenv("TRACKSOLID_ACCOUNT")
APP_KEY = os.getenv("TRACKSOLID_APP_KEY")
APP_SECRET = os.getenv("TRACKSOLID_APP_SECRET")
USER_PWD_MD5 = os.getenv("TRACKSOLID_USER_PWD_MD5")

LOCAL_TZ_NAME = os.getenv(
    "LOCAL_TZ",
    "America/Mexico_City"
)

LOCAL_TZ = ZoneInfo(LOCAL_TZ_NAME)

token_cache = {
    "access_token": None,
    "expires_at": 0,
}


# ============================================================
# UTILIDADES TRACKSOLID
# ============================================================

def validar_configuracion():
    faltantes = []

    if not ACCOUNT:
        faltantes.append("TRACKSOLID_ACCOUNT")
    if not APP_KEY:
        faltantes.append("TRACKSOLID_APP_KEY")
    if not APP_SECRET:
        faltantes.append("TRACKSOLID_APP_SECRET")
    if not USER_PWD_MD5:
        faltantes.append("TRACKSOLID_USER_PWD_MD5")

    if faltantes:
        raise RuntimeError(
            "Faltan variables en .env: " + ", ".join(faltantes)
        )


def timestamp_utc():
    return datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S")


def generar_firma(parametros):
    parametros_sin_sign = {
        k: v
        for k, v in parametros.items()
        if k != "sign"
        and v is not None
        and str(v) != ""
    }

    cadena = APP_SECRET

    for clave in sorted(parametros_sin_sign.keys()):
        cadena += f"{clave}{parametros_sin_sign[clave]}"

    cadena += APP_SECRET

    return hashlib.md5(
        cadena.encode("utf-8")
    ).hexdigest().upper()


def post_tracksolid(parametros):
    respuesta = requests.post(
        API_URL,
        data=parametros,
        timeout=30,
    )

    respuesta.raise_for_status()

    try:
        return respuesta.json()

    except ValueError:
        raise RuntimeError(
            "Tracksolid devolvio una respuesta no JSON: "
            + respuesta.text[:500]
        )


def obtener_token():
    validar_configuracion()

    ahora = time.time()

    if (
        token_cache["access_token"]
        and ahora < token_cache["expires_at"]
    ):
        return token_cache["access_token"]

    parametros = {
        "method": "jimi.oauth.token.get",
        "timestamp": timestamp_utc(),
        "app_key": APP_KEY,
        "sign_method": "md5",
        "v": "1.0",
        "format": "json",
        "user_id": ACCOUNT,
        "user_pwd_md5": USER_PWD_MD5,
        "expires_in": "7200",
    }

    parametros["sign"] = generar_firma(parametros)
    datos = post_tracksolid(parametros)

    if datos.get("code") != 0:
        raise RuntimeError(
            f"Error obteniendo access_token: {datos}"
        )

    resultado = datos.get("result") or {}
    access_token = resultado.get("accessToken")

    if not access_token:
        raise RuntimeError(
            f"Tracksolid no devolvio accessToken: {datos}"
        )

    expires_in = int(
        resultado.get("expiresIn", 7200)
    )

    token_cache["access_token"] = access_token
    token_cache["expires_at"] = (
        ahora + max(expires_in - 60, 30)
    )

    return access_token


def llamar_tracksolid(
    method,
    parametros_privados=None,
    usar_token=True
):
    validar_configuracion()

    parametros = {
        "method": method,
        "timestamp": timestamp_utc(),
        "app_key": APP_KEY,
        "sign_method": "md5",
        "v": "1.0",
        "format": "json",
    }

    if usar_token:
        parametros["access_token"] = obtener_token()

    if parametros_privados:
        parametros.update(parametros_privados)

    parametros["sign"] = generar_firma(parametros)

    return post_tracksolid(parametros)


def resultado_ok(datos):
    return (
        isinstance(datos, dict)
        and datos.get("code") == 0
    )


# ============================================================
# FECHAS / ZONA HORARIA
# ============================================================

def rango_dia_api(fecha_str):
    """
    El usuario selecciona un dia local.
    Tracksolid usa UTC por defecto, asi que convertimos el dia local
    a un rango UTC antes de enviarlo a la API.
    """

    fecha_local = datetime.strptime(
        fecha_str,
        "%Y-%m-%d"
    ).date()

    inicio_local = datetime(
        fecha_local.year,
        fecha_local.month,
        fecha_local.day,
        0, 0, 0,
        tzinfo=LOCAL_TZ
    )

    fin_local = inicio_local + timedelta(
        days=1
    ) - timedelta(
        seconds=1
    )

    ahora_local = datetime.now(
        LOCAL_TZ
    )

    if fecha_local > ahora_local.date():
        raise ValueError(
            "No puedes consultar una fecha futura."
        )

    # La API exige que end_time sea anterior al momento actual.
    if fecha_local == ahora_local.date():
        fin_local = ahora_local - timedelta(
            seconds=2
        )

    inicio_utc = inicio_local.astimezone(
        timezone.utc
    )

    fin_utc = fin_local.astimezone(
        timezone.utc
    )

    return (
        inicio_utc.strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
        fin_utc.strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
    )


# ============================================================
# NORMALIZACION DE DATOS
# ============================================================

def valor_float(valor, default=0.0):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return default


def valor_int(valor, default=0):
    try:
        return int(float(valor))
    except (TypeError, ValueError):
        return default


def segundos_a_hms(segundos):
    segundos = max(
        0,
        valor_int(segundos)
    )

    horas, resto = divmod(
        segundos,
        3600
    )

    minutos, segundos = divmod(
        resto,
        60
    )

    if horas:
        return f"{horas} h {minutos} min"

    if minutos:
        return f"{minutos} min {segundos} s"

    return f"{segundos} s"


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0

    lat1 = math.radians(lat1)
    lat2 = math.radians(lat2)

    dlat = lat2 - lat1
    dlon = math.radians(
        lon2 - lon1
    )

    a = (
        math.sin(dlat / 2) ** 2
        +
        math.cos(lat1)
        *
        math.cos(lat2)
        *
        math.sin(dlon / 2) ** 2
    )

    return 2 * r * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a)
    )


def rango_recorrido_api(fecha, hora_inicio="00:00:00", hora_fin="23:59:59", fecha_fin=None):
    """Convierte un intervalo local de una o varias fechas a UTC."""
    fecha_fin = fecha_fin or fecha
    rango_dia_api(fecha)
    _, limite_fin = rango_dia_api(fecha_fin)

    def convertir(dia, hora):
        if len(hora) == 5:
            hora += ":00"
        try:
            return datetime.strptime(
                f"{dia} {hora}", "%Y-%m-%d %H:%M:%S"
            ).replace(tzinfo=LOCAL_TZ).astimezone(timezone.utc)
        except ValueError as exc:
            raise ValueError("Indica fechas y horas válidas.") from exc

    inicio = convertir(fecha, hora_inicio)
    fin = convertir(fecha_fin, hora_fin)
    if inicio > fin:
        raise ValueError("La fecha y hora de inicio deben ser anteriores al fin.")
    limite = datetime.strptime(limite_fin, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    fin = min(fin, limite)
    if inicio > fin:
        raise ValueError("El intervalo seleccionado todavía no ha ocurrido.")
    return inicio.strftime("%Y-%m-%d %H:%M:%S"), fin.strftime("%Y-%m-%d %H:%M:%S")


def consultar_puntos_intervalo(imei, inicio, fin):
    # Solicitudes de hasta 24 horas para respetar el límite de historial por consulta.
    formato = "%Y-%m-%d %H:%M:%S"
    cursor = datetime.strptime(inicio, formato)
    limite = datetime.strptime(fin, formato)
    puntos = []
    vistos = set()
    while cursor <= limite:
        hasta = min(cursor + timedelta(days=1) - timedelta(seconds=1), limite)
        datos = llamar_tracksolid("jimi.device.track.list", {
            "imei": imei, "begin_time": cursor.strftime(formato),
            "end_time": hasta.strftime(formato), "map_type": "GOOGLE",
        })
        if not resultado_ok(datos):
            return datos
        for punto in datos.get("result") or []:
            clave = (str(punto.get("gpsTime")), str(punto.get("lat")), str(punto.get("lng")))
            if clave not in vistos:
                vistos.add(clave)
                puntos.append(punto)
        cursor = hasta + timedelta(seconds=1)
    puntos.sort(key=lambda punto: str(punto.get("gpsTime") or ""))
    return {"code": 0, "message": "success", "result": puntos}


def consultar_kilometraje_intervalo(imeis, inicio, fin, page_size=1000):
    viajes = []
    resumen = {}
    paginas = set()
    offset = 0
    while True:
        datos = llamar_tracksolid("jimi.device.track.mileage", {
            "imeis": imeis, "begin_time": inicio, "end_time": fin,
            "start_row": str(offset), "page_size": str(page_size),
        })
        if not resultado_ok(datos):
            return datos
        filas = datos.get("result") or []
        for item in datos.get("data") or []:
            resumen.setdefault(str(item.get("imei", "")), item)
        firma = json.dumps(filas, sort_keys=True)
        if filas and firma in paginas:
            raise RuntimeError("Tracksolid repitió una página de viajes. Intenta un intervalo más corto.")
        paginas.add(firma)
        viajes.extend(filas)
        if len(filas) < page_size:
            break
        offset += len(filas)
    return {"code": 0, "message": "success", "result": viajes, "data": list(resumen.values())}


def obtener_lista_dispositivos():
    datos = llamar_tracksolid(
        "jimi.user.device.list",
        {
            "target": ACCOUNT
        }
    )

    if not resultado_ok(datos):
        raise RuntimeError(
            f"No se pudo obtener la lista de dispositivos: {datos}"
        )

    resultado = datos.get("result") or []

    if isinstance(resultado, list):
        return resultado

    # Por seguridad ante variantes de respuesta.
    if isinstance(resultado, dict):
        for clave in (
            "rows",
            "list",
            "data"
        ):
            if isinstance(
                resultado.get(clave),
                list
            ):
                return resultado[clave]

    return []


def mapa_nombres_dispositivos():
    salida = {}

    for gps in obtener_lista_dispositivos():
        imei = str(
            gps.get("imei", "")
        )

        if not imei:
            continue

        salida[imei] = {
            "imei": imei,
            "deviceName": (
                gps.get("deviceName")
                or gps.get("vehicleName")
                or imei
            ),
            "model": (
                gps.get("mcType")
                or gps.get("model")
                or ""
            ),
        }

    return salida


# ============================================================
# PAGINA PRINCIPAL
# ============================================================

@app.route("/manifest.json")
def pwa_manifest():
    return send_from_directory(app.static_folder, "manifest.json", mimetype="application/manifest+json")

@app.route("/service-worker.js")
def pwa_worker():
    response = send_from_directory(app.static_folder, "service-worker.js", mimetype="application/javascript")
    response.headers["Service-Worker-Allowed"] = "/"
    response.headers["Cache-Control"] = "no-cache"
    return response

@app.after_request
def pwa_cache_policy(response):
    if not request.path.startswith("/static/") and request.path not in ("/manifest.json", "/service-worker.js"):
        response.headers["Cache-Control"] = "no-store, private"
    return response

@app.route("/control-vehicular")
def control_vehicular():
    from control_vehicular import DEFAULT_URL
    url = os.getenv("CONTROL_VEHICULAR_API_URL", "").strip() or DEFAULT_URL
    token = os.getenv("CONTROL_VEHICULAR_API_TOKEN", "").strip()
    data, metadata = app.extensions["control_vehicular_source"].peek(url, token)
    initial = {**data, "_conexion": metadata} if data is not None else None
    return render_template("control_vehicular.html", control_initial_data=initial)


from control_vehicular import register_control_vehicular
register_control_vehicular(app)
from fuel_levels import register_fuel_levels
register_fuel_levels(app)
from vehicle_documents import register_vehicle_documents
register_vehicle_documents(app)

@app.route("/")
def home():
    return render_template(
        "index.html",
        google_maps_api_key=os.getenv("GOOGLE_MAPS_API_KEY", "").strip(),
    )


# ============================================================
# API - PRUEBA
# ============================================================

@app.route("/api/test")
def api_test():
    try:
        token = obtener_token()

        return jsonify({
            "ok": True,
            "mensaje":
                "Conexion con Tracksolid correcta",
            "token_recibido":
                bool(token),
            "env_encontrado":
                ENV_FILE.exists(),
            "zona_horaria":
                LOCAL_TZ_NAME,
        })

    except Exception as exc:
        return jsonify({
            "ok": False,
            "error": str(exc),
            "env_encontrado":
                ENV_FILE.exists(),
            "env_ruta":
                str(ENV_FILE),
        }), 500


# ============================================================
# API - DISPOSITIVOS
# ============================================================

@app.route("/api/dispositivos")
def dispositivos():
    try:
        datos = llamar_tracksolid(
            "jimi.user.device.list",
            {
                "target": ACCOUNT
            }
        )

        return jsonify(datos)

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


# ============================================================
# API - UBICACIONES
# ============================================================

@app.route("/api/ubicaciones")
def ubicaciones():
    try:
        datos = llamar_tracksolid(
            "jimi.user.device.location.list",
            {
                "target": ACCOUNT,
                "map_type": "GOOGLE",
            }
        )

        return jsonify(datos)

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


@app.route("/api/dispositivo/<imei>")
def detalle_dispositivo(imei):
    try:
        datos = llamar_tracksolid(
            "jimi.track.device.detail",
            {
                "imei": imei
            }
        )

        return jsonify(datos)

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


@app.route("/api/ubicacion/<imei>")
def ubicacion_dispositivo(imei):
    try:
        datos = llamar_tracksolid(
            "jimi.device.location.get",
            {
                "imeis": imei,
                "map_type": "GOOGLE",
            }
        )

        return jsonify(datos)

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


# ============================================================
# API - COMANDOS
# ============================================================

@app.route("/api/comandos/<imei>")
def comandos_dispositivo(imei):
    try:
        datos = llamar_tracksolid(
            "jimi.open.instruction.list",
            {
                "imei": imei
            }
        )

        return jsonify(datos)

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


@app.route(
    "/api/enviar-comando/<imei>",
    methods=["POST"]
)
def enviar_comando(imei):
    try:
        cuerpo = (
            request.get_json(
                silent=True
            )
            or {}
        )

        inst_id = str(
            cuerpo.get(
                "inst_id",
                ""
            )
        ).strip()

        inst_template = str(
            cuerpo.get(
                "inst_template",
                ""
            )
        ).strip()

        params = cuerpo.get(
            "params",
            []
        )

        is_cover = bool(
            cuerpo.get(
                "is_cover",
                True
            )
        )

        if (
            not inst_id
            or
            not inst_template
        ):
            return jsonify({
                "code": -1,
                "message":
                    "Falta inst_id o inst_template",
            }), 400

        if not isinstance(
            params,
            list
        ):
            return jsonify({
                "code": -1,
                "message":
                    "params debe ser una lista",
            }), 400

        # Validar contra la lista oficial de comandos que
        # Tracksolid reporta como soportados por ese IMEI.
        soportados = llamar_tracksolid(
            "jimi.open.instruction.list",
            {
                "imei": imei
            }
        )

        if not resultado_ok(
            soportados
        ):
            return jsonify({
                "code": -1,
                "message":
                    "No fue posible validar los comandos soportados.",
                "tracksolid":
                    soportados,
            }), 400

        lista = soportados.get(
            "result"
        ) or []

        comando = next(
            (
                item
                for item in lista
                if str(
                    item.get("id")
                ) == inst_id
            ),
            None
        )

        if not comando:
            return jsonify({
                "code": -1,
                "message":
                    "Ese comando no aparece como soportado por el dispositivo.",
            }), 400

        plantilla_oficial = str(
            comando.get(
                "orderContent",
                ""
            )
        ).strip()

        if (
            plantilla_oficial
            and
            plantilla_oficial
            != inst_template
        ):
            return jsonify({
                "code": -1,
                "message":
                    "La plantilla enviada no coincide con la devuelta por Tracksolid.",
                "plantilla_oficial":
                    plantilla_oficial,
            }), 400

        inst_param_json = {
            "inst_id":
                inst_id,
            "inst_template":
                inst_template,
            "params":
                [
                    str(x)
                    for x in params
                ],
            "is_cover":
                is_cover,
        }

        datos = llamar_tracksolid(
            "jimi.open.instruction.send",
            {
                "imei":
                    imei,
                "inst_param_json":
                    json.dumps(
                        inst_param_json,
                        ensure_ascii=False,
                        separators=(",", ":")
                    ),
            }
        )

        return jsonify({
            "enviado":
                resultado_ok(datos),
            "solicitud":
                inst_param_json,
            "tracksolid":
                datos,
        })

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


@app.route(
    "/api/resultados-comandos/<imei>"
)
def resultados_comandos(imei):
    try:
        datos = llamar_tracksolid(
            "jimi.open.instruction.result",
            {
                "imei": imei
            }
        )

        return jsonify(datos)

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


# ============================================================
# API - ALARMAS
# ============================================================

@app.route("/api/alarmas/<imei>")
def alarmas(imei):
    try:
        datos = llamar_tracksolid(
            "jimi.device.alarm.list",
            {
                "imei": imei,
                "page_no": "1",
                "page_size": "50",
            }
        )

        return jsonify(datos)

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


# ============================================================
# API - KILOMETRAJE DIARIO DE TODA LA FLOTA
# ============================================================

@app.route("/api/kilometraje-dia")
def kilometraje_dia():
    fecha = request.args.get(
        "fecha"
    )

    if not fecha:
        return jsonify({
            "error":
                "Debes indicar fecha=YYYY-MM-DD",
        }), 400

    try:
        inicio, fin = rango_recorrido_api(
            fecha, request.args.get("hora_inicio", "00:00:00"),
            request.args.get("hora_fin", "23:59:59"), request.args.get("fecha_fin", fecha),
        )

        dispositivos_map = (
            mapa_nombres_dispositivos()
        )

        flota_id = request.args.get("flota_id")
        if flota_id:
            miembros = miembros_flota(flota_id)
            dispositivos_map = {imei: info for imei, info in dispositivos_map.items() if (imei not in miembros if flota_id == "sin-flota" else imei in miembros)}

        imeis = list(
            dispositivos_map.keys()
        )

        if not imeis:
            return jsonify({
                "code": 0,
                "message": "success",
                "fecha": fecha,
                "resumen": [],
                "viajes": [],
            })

        # La API acepta IMEIs separados por coma.
        # Agrupamos por bloques prudentes para cuentas grandes.
        lotes = [
            imeis[i:i + 100]
            for i in range(
                0,
                len(imeis),
                100
            )
        ]

        resumen_raw = []
        viajes_raw = []

        for lote in lotes:
            datos = consultar_kilometraje_intervalo(
                ",".join(lote), inicio, fin
            )

            if not resultado_ok(
                datos
            ):
                raise RuntimeError(
                    f"Error consultando kilometraje: {datos}"
                )

            if isinstance(
                datos.get("data"),
                list
            ):
                resumen_raw.extend(
                    datos["data"]
                )

            if isinstance(
                datos.get("result"),
                list
            ):
                viajes_raw.extend(
                    datos["result"]
                )

        # Indexar resumen de kilometraje por IMEI.
        total_por_imei = {}

        for item in resumen_raw:
            imei = str(
                item.get("imei", "")
            )

            if imei:
                total_por_imei[imei] = (
                    valor_float(
                        item.get(
                            "totalMileage"
                        )
                    )
                )

        viajes_por_imei = {}

        for viaje in viajes_raw:
            imei = str(
                viaje.get("imei", "")
            )

            if not imei:
                continue

            viajes_por_imei.setdefault(
                imei,
                []
            ).append(viaje)

        resumen = []

        for imei, info in dispositivos_map.items():
            viajes = viajes_por_imei.get(
                imei,
                []
            )

            total_metros = total_por_imei.get(
                imei,
                sum(
                    valor_float(
                        v.get("distance")
                    )
                    for v in viajes
                )
            )

            tiempo_movimiento = sum(
                valor_int(
                    v.get(
                        "runTimeSecond",
                        v.get(
                            "elapsed",
                            0
                        )
                    )
                )
                for v in viajes
            )

            velocidades = [
                valor_float(
                    v.get("avgSpeed")
                )
                for v in viajes
                if v.get("avgSpeed") is not None
            ]

            primer_inicio = (
                min(
                    (
                        v.get("startTime")
                        for v in viajes
                        if v.get("startTime")
                    ),
                    default=None
                )
            )

            ultimo_fin = (
                max(
                    (
                        v.get("endTime")
                        for v in viajes
                        if v.get("endTime")
                    ),
                    default=None
                )
            )

            resumen.append({
                "imei":
                    imei,
                "deviceName":
                    info["deviceName"],
                "model":
                    info["model"],
                "kilometros":
                    round(
                        total_metros / 1000.0,
                        2
                    ),
                "metros":
                    round(
                        total_metros,
                        2
                    ),
                "viajes":
                    len(viajes),
                "tiempoMovimientoSeg":
                    tiempo_movimiento,
                "tiempoMovimiento":
                    segundos_a_hms(
                        tiempo_movimiento
                    ),
                "velocidadPromedioViajes":
                    round(
                        sum(velocidades)
                        /
                        len(velocidades),
                        2
                    )
                    if velocidades
                    else 0,
                "primerInicio":
                    primer_inicio,
                "ultimoFin":
                    ultimo_fin,
            })

        resumen.sort(
            key=lambda x: x["kilometros"],
            reverse=True
        )

        return jsonify({
            "code": 0,
            "message": "success",
            "fechaLocal": fecha,
            "fechaFinLocal": request.args.get("fecha_fin", fecha),
            "zonaHoraria":
                LOCAL_TZ_NAME,
            "inicioUTC":
                inicio,
            "finUTC":
                fin,
            "resumen":
                resumen,
            "viajes":
                viajes_raw,
            "rawSummary":
                resumen_raw,
        })

    except ValueError as exc:
        return jsonify({"code": -1, "error": str(exc)}), 400

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


# ============================================================
# API - RUTA DE UN GPS EN UN DIA
# ============================================================

@app.route("/api/ruta-dia/<imei>")
def ruta_dia(imei):
    fecha = request.args.get(
        "fecha"
    )

    if not fecha:
        return jsonify({
            "error":
                "Debes indicar fecha=YYYY-MM-DD",
        }), 400

    try:
        inicio, fin = rango_recorrido_api(
            fecha,
            request.args.get("hora_inicio", "00:00:00"),
            request.args.get("hora_fin", "23:59:59"),
            request.args.get("fecha_fin", fecha),
        )

        track = consultar_puntos_intervalo(imei, inicio, fin)

        if not resultado_ok(
            track
        ):
            return jsonify(
                track
            ), 400

        puntos = (
            track.get("result")
            if isinstance(
                track.get("result"),
                list
            )
            else []
        )

        # Consultar tambien kilometraje del mismo GPS para
        # obtener los viajes oficiales de Tracksolid.
        mileage = consultar_kilometraje_intervalo(imei, inicio, fin)

        viajes = []
        total_metros = 0.0

        if resultado_ok(
            mileage
        ):
            viajes = (
                mileage.get("result")
                if isinstance(
                    mileage.get("result"),
                    list
                )
                else []
            )

            data_resumen = (
                mileage.get("data")
                if isinstance(
                    mileage.get("data"),
                    list
                )
                else []
            )

            if data_resumen:
                total_metros = valor_float(
                    data_resumen[0].get(
                        "totalMileage"
                    )
                )

        if (
            not total_metros
            and viajes
        ):
            total_metros = sum(
                valor_float(
                    v.get("distance")
                )
                for v in viajes
            )

        velocidades = [
            valor_float(
                p.get("gpsSpeed")
            )
            for p in puntos
            if p.get("gpsSpeed") is not None
            and valor_float(
                p.get("gpsSpeed")
            ) >= 0
        ]

        max_velocidad = (
            max(velocidades)
            if velocidades
            else 0
        )

        promedio_velocidad = (
            sum(velocidades)
            /
            len(velocidades)
            if velocidades
            else 0
        )

        # Distancia geometrica de respaldo basada en puntos.
        distancia_haversine = 0.0
        ultimo = None

        for punto in puntos:
            lat = valor_float(
                punto.get("lat"),
                None
            )

            lng = valor_float(
                punto.get("lng"),
                None
            )

            if (
                lat is None
                or lng is None
            ):
                continue

            if ultimo:
                distancia_haversine += haversine_m(
                    ultimo[0],
                    ultimo[1],
                    lat,
                    lng
                )

            ultimo = (
                lat,
                lng
            )

        return jsonify({
            "code": 0,
            "message": "success",
            "imei": imei,
            "fechaLocal": fecha,
            "fechaFinLocal": request.args.get("fecha_fin", fecha),
            "zonaHoraria":
                LOCAL_TZ_NAME,
            "inicioUTC":
                inicio,
            "finUTC":
                fin,
            "fuenteKilometraje": "tracksolid" if resultado_ok(mileage) else "geometrica",
            "advertencias": [] if resultado_ok(mileage) else [
                "Tracksolid no devolvió el kilometraje oficial; se muestra la distancia geométrica estimada."
            ],
            "kilometros":
                round(
                    total_metros / 1000.0,
                    2
                ),
            "kilometrosGeometricos":
                round(
                    distancia_haversine / 1000.0,
                    2
                ),
            "puntos":
                puntos,
            "viajes":
                viajes,
            "maxVelocidad":
                round(
                    max_velocidad,
                    2
                ),
            "velocidadPromedioPuntos":
                round(
                    promedio_velocidad,
                    2
                ),
            "trackRaw":
                track,
            "mileageRaw":
                mileage,
        })

    except ValueError as exc:
        return jsonify({"code": -1, "error": str(exc)}), 400

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


# ============================================================
# API - COMPATIBILIDAD CON RUTAS ANTERIORES
# ============================================================

@app.route("/api/recorrido/<imei>")
def recorrido(imei):
    inicio = request.args.get(
        "inicio"
    )

    fin = request.args.get(
        "fin"
    )

    if not inicio or not fin:
        return jsonify({
            "error":
                "Debes indicar inicio y fin",
        }), 400

    try:
        datos = llamar_tracksolid(
            "jimi.device.track.list",
            {
                "imei": imei,
                "begin_time": inicio,
                "end_time": fin,
                "map_type": "GOOGLE",
            }
        )

        return jsonify(datos)

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


@app.route("/api/kilometraje/<imei>")
def kilometraje(imei):
    inicio = request.args.get(
        "inicio"
    )

    fin = request.args.get(
        "fin"
    )

    if not inicio or not fin:
        return jsonify({
            "error":
                "Debes indicar inicio y fin",
        }), 400

    try:
        datos = llamar_tracksolid(
            "jimi.device.track.mileage",
            {
                "imeis": imei,
                "begin_time": inicio,
                "end_time": fin,
                "start_row": "0",
                "page_size": "1000",
            }
        )

        return jsonify(datos)

    except Exception as exc:
        return jsonify({
            "code": -1,
            "error": str(exc),
        }), 500


@app.route("/api/actividad-hoy/<imei>")
def actividad_hoy(imei):
    """Kilometraje oficial del día local, sin descargar todo el recorrido."""
    try:
        fecha = datetime.now(LOCAL_TZ).date().isoformat()
        inicio, fin = rango_dia_api(fecha)
        datos = consultar_kilometraje_intervalo(imei, inicio, fin)
        if not resultado_ok(datos):
            return jsonify(error="Tracksolid no pudo devolver el kilometraje de hoy."), 502
        resumen = datos.get("data") or []
        metros = valor_float(resumen[0].get("totalMileage")) if resumen else sum(valor_float(v.get("distance")) for v in datos.get("result") or [])
        return jsonify(code=0, fechaLocal=fecha, zonaHoraria=LOCAL_TZ_NAME, kilometros=round(metros / 1000, 2))
    except Exception:
        return jsonify(error="No se pudo consultar el kilometraje de hoy."), 502


from flotas import register_fleets, miembros_flota
register_fleets(app, lambda: obtener_lista_dispositivos())


# ============================================================
# EJECUTAR
# ============================================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False,
    )

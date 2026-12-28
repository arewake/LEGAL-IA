import sqlite3
import hashlib
import os
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "legalia.db")

# Planes por nivel de acceso
PRO_PLANS = {"pro_mensual", "estudio_pro"}
PREMIUM_PLANS = {"premium_mensual", "estudio_premium", "pro_ilimitado"}

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def hash_password(password: str, salt: str = "legal_ia_secret_salt") -> str:
    """Genera un hash seguro para contraseñas usando SHA-256 con salt."""
    return hashlib.sha256((password + salt).encode('utf-8')).hexdigest()

def init_db():
    """Inicializa las tablas de usuarios, suscripciones y logs de uso si no existen."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        nombre_completo TEXT NOT NULL,
        estudio_juridico TEXT,
        telefono TEXT,
        rol TEXT DEFAULT 'abogado',
        plan TEXT DEFAULT 'trial_gratis',
        fecha_alta TEXT NOT NULL,
        fecha_vencimiento TEXT NOT NULL,
        consultas_realizadas INTEGER DEFAULT 0,
        consultas_limite INTEGER DEFAULT 10,
        activo INTEGER DEFAULT 1,
        precio_especial TEXT DEFAULT NULL,
        nota_admin TEXT DEFAULT NULL
    );
    """)
    # Migración: agregar columnas si la tabla ya existe y no las tiene
    try:
        cursor.execute("ALTER TABLE usuarios ADD COLUMN precio_especial TEXT DEFAULT NULL")
    except Exception:
        pass
    try:
        cursor.execute("ALTER TABLE usuarios ADD COLUMN nota_admin TEXT DEFAULT NULL")
    except Exception:
        pass

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS logs_consultas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER,
        tipo_accion TEXT,
        termino_buscado TEXT,
        fecha TEXT NOT NULL,
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    );
    """)
    conn.commit()

    # Sembrar usuarios de prueba iniciales si la tabla está vacía
    cursor.execute("SELECT COUNT(*) as count FROM usuarios")
    if cursor.fetchone()["count"] == 0:
        hoy = datetime.now()
        vence_en_30_dias = (hoy + timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
        vence_en_7_dias = (hoy + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
        vencido_ayer = (hoy - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        hoy_str = hoy.strftime("%Y-%m-%d %H:%M:%S")

        # 1. Administrador general
        cursor.execute("""
        INSERT INTO usuarios (email, password_hash, nombre_completo, estudio_juridico, rol, plan, fecha_alta, fecha_vencimiento, consultas_realizadas, consultas_limite, activo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "admin@legalia.com.ar",
            hash_password("admin123"),
            "Administrador del Sistema",
            "LEGAL IA Tech",
            "admin",
            "pro_ilimitado",
            hoy_str,
            vence_en_30_dias,
            0,
            999999,
            1
        ))

        # 2. Abogado con Plan PRO Activo
        cursor.execute("""
        INSERT INTO usuarios (email, password_hash, nombre_completo, estudio_juridico, rol, plan, fecha_alta, fecha_vencimiento, consultas_realizadas, consultas_limite, activo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "abogado@estudio.com.ar",
            hash_password("pro123"),
            "Dr. Martín Benítez",
            "Estudio Jurídico Benítez & Asoc.",
            "abogado",
            "pro_mensual",
            hoy_str,
            vence_en_30_dias,
            14,
            999999,
            1
        ))

        # 3. Abogado con Prueba Gratuita (Trial)
        cursor.execute("""
        INSERT INTO usuarios (email, password_hash, nombre_completo, estudio_juridico, rol, plan, fecha_alta, fecha_vencimiento, consultas_realizadas, consultas_limite, activo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "trial@estudio.com.ar",
            hash_password("trial123"),
            "Dra. Laura Morales",
            "Morales Litigios",
            "abogado",
            "trial_gratis",
            hoy_str,
            vence_en_7_dias,
            2,
            5,
            1
        ))

        # 4. Abogado con Suscripción Vencida (para probar Paywall)
        cursor.execute("""
        INSERT INTO usuarios (email, password_hash, nombre_completo, estudio_juridico, rol, plan, fecha_alta, fecha_vencimiento, consultas_realizadas, consultas_limite, activo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "vencido@estudio.com.ar",
            hash_password("vencido123"),
            "Dr. Carlos Aguirre",
            "Aguirre & Hnos.",
            "abogado",
            "vencido",
            hoy_str,
            vencido_ayer,
            10,
            10,
            1
        ))

        conn.commit()

    # Asegurar que exista cuenta demo PREMIUM para pruebas internas
    cursor.execute("SELECT id FROM usuarios WHERE email = ?", ("premium@estudio.com.ar",))
    if not cursor.fetchone():
        hoy = datetime.now()
        vence_en_30_dias = (hoy + timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
        hoy_str = hoy.strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("""
        INSERT INTO usuarios (email, password_hash, nombre_completo, estudio_juridico, rol, plan, fecha_alta, fecha_vencimiento, consultas_realizadas, consultas_limite, activo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "premium@estudio.com.ar",
            hash_password("premium123"),
            "Dra. Sofía Navarro",
            "Navarro & Asoc. Litigios Nacionales",
            "abogado",
            "premium_mensual",
            hoy_str,
            vence_en_30_dias,
            5,
            999999,
            1
        ))
        conn.commit()

    conn.close()

def register_user(
    email: str,
    password: str,
    nombre_completo: str,
    estudio_juridico: str = "",
    telefono: str = ""
) -> Dict[str, Any]:
    """Registra un nuevo usuario con 7 días de prueba gratis y 5 consultas con IA."""
    conn = get_db_connection()
    cursor = conn.cursor()

    email_clean = email.strip().lower()
    cursor.execute("SELECT id FROM usuarios WHERE email = ?", (email_clean,))
    if cursor.fetchone():
        conn.close()
        return {"success": False, "error": "El correo electrónico ya está registrado."}

    hoy = datetime.now()
    fecha_alta = hoy.strftime("%Y-%m-%d %H:%M:%S")
    fecha_vencimiento = (hoy + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")

    try:
        cursor.execute("""
        INSERT INTO usuarios (email, password_hash, nombre_completo, estudio_juridico, telefono, rol, plan, fecha_alta, fecha_vencimiento, consultas_realizadas, consultas_limite, activo)
        VALUES (?, ?, ?, ?, ?, 'abogado', 'trial_gratis', ?, ?, 0, 5, 1)
        """, (
            email_clean,
            hash_password(password),
            nombre_completo.strip(),
            estudio_juridico.strip(),
            telefono.strip(),
            fecha_alta,
            fecha_vencimiento
        ))
        conn.commit()
        user_id = cursor.lastrowid
        conn.close()
        return {"success": True, "user_id": user_id}
    except Exception as e:
        conn.close()
        return {"success": False, "error": str(e)}

def authenticate_user(email: str, password: str) -> Optional[Dict[str, Any]]:
    """Autentica un usuario por email y contraseña."""
    conn = get_db_connection()
    cursor = conn.cursor()
    email_clean = email.strip().lower()
    hashed = hash_password(password)

    cursor.execute("SELECT * FROM usuarios WHERE email = ? AND password_hash = ?", (email_clean, hashed))
    row = cursor.fetchone()
    conn.close()

    if row:
        return dict(row)
    return None

def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    """Obtiene el estado actualizado de un usuario por su ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM usuarios WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def check_subscription_status(user: Dict[str, Any]) -> Dict[str, Any]:
    """
    Verifica el estado de vigencia de la suscripción o período de prueba.
    Retorna si el usuario tiene acceso permitido al Copiloto de IA local (PRO)
    y si tiene acceso a la Suite Nacional CSJN + SAIJ (PREMIUM).
    """
    if not user.get("activo", 1):
        return {
            "has_access": False,
            "has_premium": False,
            "plan_tier": "bloqueado",
            "status_code": "bloqueado",
            "badge_color": "red",
            "status_label": "Cuenta Desactivada",
            "message": "Tu cuenta ha sido desactivada por el administrador."
        }

    if user.get("rol") == "admin":
        return {
            "has_access": True,
            "has_premium": True,
            "plan_tier": "admin",
            "status_code": "admin",
            "badge_color": "purple",
            "status_label": "Administrador General",
            "message": "Acceso total e irrestricto concedido (Local + CSJN + SAIJ)."
        }

    fecha_venc_str = user.get("fecha_vencimiento", "")
    try:
        fecha_venc = datetime.strptime(fecha_venc_str, "%Y-%m-%d %H:%M:%S")
    except Exception:
        fecha_venc = datetime.now() - timedelta(days=1)

    ahora = datetime.now()
    dias_restantes = (fecha_venc - ahora).days

    plan = user.get("plan", "trial_gratis")
    consultas_hechas = user.get("consultas_realizadas", 0)
    consultas_limite = user.get("consultas_limite", 5)

    if fecha_venc < ahora:
        return {
            "has_access": False,
            "has_premium": False,
            "plan_tier": "vencido",
            "status_code": "vencido",
            "badge_color": "red",
            "status_label": "Suscripción Vencida",
            "dias_restantes": 0,
            "message": "Tu período de suscripción ha expirado. Por favor renueva tu membresía para continuar."
        }

    if plan == "trial_gratis":
        if consultas_hechas >= consultas_limite:
            return {
                "has_access": False,
                "has_premium": False,
                "plan_tier": "trial_agotado",
                "status_code": "limite_alcanzado",
                "badge_color": "orange",
                "status_label": "Trial Agotado",
                "dias_restantes": max(0, dias_restantes),
                "consultas_restantes": 0,
                "message": f"Has utilizado tus {consultas_limite} consultas gratuitas de prueba. Suscríbete al Plan PRO o PREMIUM para acceso ilimitado."
            }
        else:
            consultas_restantes = consultas_limite - consultas_hechas
            return {
                "has_access": True,
                "has_premium": False,
                "plan_tier": "trial",
                "status_code": "trial",
                "badge_color": "blue",
                "status_label": f"Prueba Gratuita ({dias_restantes} días / {consultas_restantes} consultas)",
                "dias_restantes": dias_restantes,
                "consultas_restantes": consultas_restantes,
                "message": f"Disfrutas de tu prueba de cortesía (alcance Jujuy): te quedan {consultas_restantes} análisis con IA."
            }

    if plan in PREMIUM_PLANS:
        return {
            "has_access": True,
            "has_premium": True,
            "plan_tier": "premium",
            "status_code": "premium",
            "badge_color": "gold",
            "status_label": f"Membresía PREMIUM Nacional (Vence en {dias_restantes} días)",
            "dias_restantes": dias_restantes,
            "message": "Membresía PREMIUM activa: Jujuy + CSJN + SAIJ ilimitados."
        }

    # Plan PRO / Estudio PRO (acceso local Jujuy)
    return {
        "has_access": True,
        "has_premium": False,
        "plan_tier": "pro",
        "status_code": "pro",
        "badge_color": "green",
        "status_label": f"Membresía PRO Local Jujuy (Vence en {dias_restantes} días)",
        "dias_restantes": dias_restantes,
        "message": "Membresía PRO activa (jurisprudencia local de Jujuy). Actualiza a PREMIUM para CSJN y SAIJ."
    }

def record_user_query(user_id: int, tipo_accion: str, termino: str = ""):
    """Registra una consulta y suma al contador de uso del usuario."""
    conn = get_db_connection()
    cursor = conn.cursor()
    ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("""
    INSERT INTO logs_consultas (usuario_id, tipo_accion, termino_buscado, fecha)
    VALUES (?, ?, ?, ?)
    """, (user_id, tipo_accion, termino, ahora_str))

    cursor.execute("""
    UPDATE usuarios 
    SET consultas_realizadas = consultas_realizadas + 1 
    WHERE id = ?
    """, (user_id,))

    conn.commit()
    conn.close()

def get_all_users() -> List[Dict[str, Any]]:
    """Obtiene la lista de todos los usuarios para el panel de administración."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, email, nombre_completo, estudio_juridico, rol, plan, fecha_alta, fecha_vencimiento, consultas_realizadas, activo FROM usuarios ORDER BY id DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def admin_update_user(user_id: int, plan: str, dias_extension: int, activo: int = 1,
                      precio_especial: str = None, nota_admin: str = None) -> bool:
    """Permite al administrador renovar o extender la membresía de un cliente, con precio y nota opcionales."""
    conn = get_db_connection()
    cursor = conn.cursor()
    nueva_fecha_venc = (datetime.now() + timedelta(days=dias_extension)).strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("""
    UPDATE usuarios
    SET plan = ?, fecha_vencimiento = ?, activo = ?, precio_especial = ?, nota_admin = ?
    WHERE id = ?
    """, (plan, nueva_fecha_venc, activo, precio_especial, nota_admin, user_id))

    conn.commit()
    conn.close()
    return True

# Inicializar la base de datos al importar el módulo
init_db()

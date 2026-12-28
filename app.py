import streamlit as st
import json
import html
from typing import List, Dict, Any
from core.api_client import JujuyJudicialClient
from core.saij_client import CSJNClient, SAIJClient
from core.ai_assistant import LegalAIAssistant
from core.mercadopago_client import MercadoPagoClient
from core.auth import (
    authenticate_user,
    register_user,
    check_subscription_status,
    record_user_query,
    get_all_users,
    admin_update_user,
    get_user_by_id,
    get_recent_payments,
)
from config import GEMINI_API_KEY, DEFAULT_GEMINI_MODEL, PLANS_CATALOG

# Configuración general de la página
st.set_page_config(
    page_title="LEGAL IA | Plataforma de Inteligencia Jurídica",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Estilos CSS personalizados
st.markdown("""
<style>
    .main-header {
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
        color: #1E3A8A;
        font-weight: 700;
        margin-bottom: 0px;
    }
    .sub-header {
        color: #4B5563;
        font-size: 1.05rem;
        margin-top: 0px;
        margin-bottom: 25px;
    }
    .badge-organo {
        background-color: #EFF6FF;
        color: #1D4ED8;
        padding: 4px 8px;
        border-radius: 6px;
        font-size: 0.85rem;
        font-weight: 600;
        border: 1px solid #BFDBFE;
    }
    .badge-fecha {
        background-color: #F3F4F6;
        color: #374151;
        padding: 4px 8px;
        border-radius: 6px;
        font-size: 0.85rem;
        border: 1px solid #E5E7EB;
    }
    .badge-tesauro {
        background-color: #FEF3C7;
        color: #92400E;
        padding: 3px 7px;
        border-radius: 4px;
        font-size: 0.8rem;
        font-weight: 500;
        margin-right: 4px;
        display: inline-block;
        margin-bottom: 4px;
    }
    .badge-fuente-jujuy {
        background-color: #DBEAFE;
        color: #1E40AF;
        padding: 2px 8px;
        border-radius: 10px;
        font-size: 0.78rem;
        font-weight: 600;
        white-space: nowrap;
    }
    .badge-fuente-csjn {
        background-color: #F3E8FF;
        color: #6B21A8;
        padding: 2px 8px;
        border-radius: 10px;
        font-size: 0.78rem;
        font-weight: 600;
        white-space: nowrap;
    }
    .badge-fuente-saij {
        background-color: #D1FAE5;
        color: #065F46;
        padding: 2px 8px;
        border-radius: 10px;
        font-size: 0.78rem;
        font-weight: 600;
        white-space: nowrap;
    }
    .legal-card {
        background-color: #FAFAFA;
        border-radius: 8px;
        border-left: 4px solid #2563EB;
        padding: 16px 20px;
        margin-bottom: 16px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    .paywall-box {
        background: linear-gradient(135deg, #EFF6FF 0%, #DBEAFE 100%);
        border: 2px solid #3B82F6;
        border-radius: 12px;
        padding: 24px;
        margin-top: 20px;
        margin-bottom: 20px;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
    }
    .pricing-card {
        background-color: white;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 16px;
        text-align: center;
        box-shadow: 0 2px 4px rgba(0,0,0,0.04);
    }
</style>
""", unsafe_allow_html=True)

# Inicializar sesión
if "current_user" not in st.session_state:
    st.session_state.current_user = None

if "api_client" not in st.session_state:
    st.session_state.api_client = JujuyJudicialClient()

if "csjn_client" not in st.session_state:
    st.session_state.csjn_client = CSJNClient()

if "saij_client" not in st.session_state:
    st.session_state.saij_client = SAIJClient()

if "mp_client" not in st.session_state:
    st.session_state.mp_client = MercadoPagoClient()

if "gemini_key" not in st.session_state:
    st.session_state.gemini_key = GEMINI_API_KEY

if "ai_assistant" not in st.session_state:
    st.session_state.ai_assistant = LegalAIAssistant(api_key=st.session_state.gemini_key)
elif not st.session_state.ai_assistant.is_configured() and GEMINI_API_KEY:
    st.session_state.gemini_key = GEMINI_API_KEY
    st.session_state.ai_assistant.set_api_key(GEMINI_API_KEY)

if "search_results" not in st.session_state:
    st.session_state.search_results = None

if "selected_doc" not in st.session_state:
    st.session_state.selected_doc = None

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

client: JujuyJudicialClient = st.session_state.api_client
csjn_client: CSJNClient = st.session_state.csjn_client
saij_client: SAIJClient = st.session_state.saij_client
mp_client: MercadoPagoClient = st.session_state.mp_client
ai: LegalAIAssistant = st.session_state.ai_assistant

# Función auxiliar para parsear tesauros de forma segura
def parsear_tesauros(valor) -> list:
    if not valor:
        return []
    if isinstance(valor, list):
        return valor
    try:
        resultado = json.loads(valor)
        return resultado if isinstance(resultado, list) else []
    except Exception:
        try:
            # Fallback: limpiar y splitear
            limpio = str(valor).strip("[]").replace("'", "").replace('"', "")
            return [t.strip() for t in limpio.split(",") if t.strip()]
        except Exception:
            return []

# Cache para el mapa de fueros (evita llamadas repetidas al servidor judicial)
@st.cache_data(ttl=3600, show_spinner=False)
def cargar_fueros_map():
    try:
        c = JujuyJudicialClient()
        return c.get_fueros_map()
    except Exception:
        return {"Todos los Fueros": []}


# ==============================================================================
# PANTALLA 1: ACCESO / LOGIN (SI NO ESTÁ AUTENTICADO)
# ==============================================================================
if st.session_state.current_user is None:
    col_logo, col_desc = st.columns([1, 3])
    with col_logo:
        st.image("assets/logo_working_ia.png", width=180)
    with col_desc:
        st.markdown("<h1 style='color: #1E3A8A; margin-bottom: 0px; margin-top: 20px;'>LEGAL IA</h1>", unsafe_allow_html=True)
        st.markdown("<h4 style='color: #4B5563; font-weight: 400;'>Plataforma Inteligente de Análisis Jurisprudencial y Redacción Forense</h4>", unsafe_allow_html=True)
        st.caption("by Working IA Company")

    st.markdown("---")

    col_form, col_info = st.columns([1, 1], gap="large")

    with col_form:
        tab_login, tab_registro = st.tabs(["🔑 **Iniciar Sesión**", "📝 **Crear Cuenta (Trial 7 Días)**"])

        with tab_login:
            st.markdown("##### Ingresa a tu cuenta")
            email_login = st.text_input("Correo Electrónico:", key="login_email")
            pass_login = st.text_input("Contraseña:", type="password", key="login_pass")

            if st.button("Ingresar a la Plataforma", type="primary", use_container_width=True):
                user = authenticate_user(email_login, pass_login)
                if user:
                    st.session_state.current_user = user
                    st.success(f"¡Bienvenido/a, {user['nombre_completo']}!")
                    st.rerun()
                else:
                    st.error("Credenciales inválidas. Revisa tu email y contraseña.")

            st.write("")
            # Accesos rápidos de demostración: solo visibles para el administrador
            # (se muestra un hint pequeño oculto para evitar confundir a abogados reales)
            with st.expander("🔧 Acceso de Administrador / Demo", expanded=False):
                st.caption("⚠️ Estos accesos son solo para pruebas internas.")
                col_d1, col_d2 = st.columns(2)
                with col_d1:
                    if st.button("🟢 Probar como Abogado PRO", use_container_width=True):
                        st.session_state.current_user = authenticate_user("abogado@estudio.com.ar", "pro123")
                        st.rerun()
                    if st.button("🔵 Probar como Trial Gratuito", use_container_width=True):
                        st.session_state.current_user = authenticate_user("trial@estudio.com.ar", "trial123")
                        st.rerun()
                with col_d2:
                    if st.button("👑 Probar como Abogado PREMIUM", use_container_width=True):
                        st.session_state.current_user = authenticate_user("premium@estudio.com.ar", "premium123")
                        st.rerun()
                    if st.button("🔴 Probar como Suscripción Vencida", use_container_width=True):
                        st.session_state.current_user = authenticate_user("vencido@estudio.com.ar", "vencido123")
                        st.rerun()
                if st.button("🛡️ Probar como Administrador", use_container_width=True):
                    st.session_state.current_user = authenticate_user("admin@legalia.com.ar", "admin123")
                    st.rerun()

        with tab_registro:
            st.markdown("##### Regístrate y comienza tu prueba sin cargo")
            nombre_reg = st.text_input("Nombre y Apellido:", key="reg_name")
            estudio_reg = st.text_input("Estudio Jurídico o Bufete:", key="reg_estudio")
            email_reg = st.text_input("Email Profesional:", key="reg_email")
            pass_reg = st.text_input("Contraseña:", type="password", key="reg_pass")

            if st.button("Crear Cuenta y Activar Trial", type="primary", use_container_width=True):
                if not email_reg or not pass_reg or not nombre_reg:
                    st.warning("Por favor completa los campos obligatorios.")
                else:
                    res_reg = register_user(email_reg, pass_reg, nombre_reg, estudio_reg)
                    if res_reg["success"]:
                        st.success("¡Cuenta creada con éxito! Ya puedes iniciar sesión.")
                        st.session_state.current_user = authenticate_user(email_reg, pass_reg)
                        st.rerun()
                    else:
                        st.error(res_reg["error"])

    with col_info:
        st.markdown("""
        ### ¿Por qué los estudios eligen LEGAL IA?
        
        * 🔍 **Conexión Directa**: Acceso oficial e instantáneo a más de **377.000 resoluciones** del Poder Judicial de Jujuy.
        * ⚡ **Ratio Decidendi en Segundos**: La IA sintetiza el principio abstracto de derecho que resolvió la causa.
        * 🎯 **Estrategia Personalizada**: Evalúa si el precedente favorece a la Parte Actora o Demandada y anticipa posibles objeciones.
        * ✍️ **Redacción Procesal Automática**: Capítulos de jurisprudencia redactados con citas textuales y formato forense argentino listos para insertar en tus escritos.
        * 🛡️ **Seguridad y Privacidad**: Tus consultas y casos no se comparten ni se utilizan para entrenar modelos públicos.
        """)
        st.info("💡 **Sin instalación:** Funciona directamente desde el navegador en cualquier computadora o tablet.")

    st.stop()


# ==============================================================================
# PANTALLA 2: USUARIO AUTENTICADO (DASHBOARD PRINCIPAL)
# ==============================================================================

# Refrescar datos del usuario actual desde la BD
current_user = get_user_by_id(st.session_state.current_user["id"])

# Procesar retorno automático desde Mercado Pago (ej. ?payment_id=... o ?collection_id=...)
q_params = st.query_params
mp_payment_ret = q_params.get("payment_id") or q_params.get("collection_id")
mp_return_flag = q_params.get("mp_return")
if mp_payment_ret and str(mp_payment_ret).lower() not in ("null", "none", ""):
    if mp_client.is_configured():
        res_mp = mp_client.process_payment_notification(str(mp_payment_ret), origen="redirect")
        if res_mp.get("activated"):
            st.session_state["mp_flash_ok"] = (
                f"🎉 ¡Pago aprobado! Se activó tu plan **{res_mp.get('plan')}** de forma instantánea."
            )
            current_user = get_user_by_id(current_user["id"])
        elif res_mp.get("payment_status") in ("pending", "in_process"):
            st.session_state["mp_flash_warn"] = "⏳ Tu pago está pendiente de acreditación. Se habilitará automáticamente al aprobarse."
        else:
            st.session_state["mp_flash_err"] = f"⚠️ No se pudo acreditar el pago ({res_mp.get('error') or res_mp.get('payment_status')})."
    st.query_params.clear()
elif mp_return_flag == "failure":
    st.session_state["mp_flash_err"] = "El pago en Mercado Pago fue cancelado o rechazado. Puedes intentarlo nuevamente cuando quieras."
    st.query_params.clear()

st.session_state.current_user = current_user
sub_status = check_subscription_status(current_user)

if st.session_state.get("mp_flash_ok"):
    st.success(st.session_state.pop("mp_flash_ok"))
if st.session_state.get("mp_flash_warn"):
    st.warning(st.session_state.pop("mp_flash_warn"))
if st.session_state.get("mp_flash_err"):
    st.error(st.session_state.pop("mp_flash_err"))

# --- SIDEBAR DE USUARIO Y FILTROS ---
with st.sidebar:
    st.image("assets/logo_working_ia.png", width=140)
    st.markdown("### **LEGAL IA**")
    st.caption("by Working IA Company")

    # Tarjeta de Perfil & Membresía
    st.markdown(f"👤 **{current_user['nombre_completo']}**")
    if current_user.get("estudio_juridico"):
        st.caption(f"🏛️ {current_user['estudio_juridico']}")

    # Badge de estado de suscripción
    es_premium = sub_status.get("has_premium", False)
    if sub_status["badge_color"] == "gold":
        st.markdown(
            f"<div style='background:#FEF3C7;color:#92400E;border:1px solid #F59E0B;"
            f"padding:8px 10px;border-radius:8px;font-weight:600;font-size:0.9rem;margin-bottom:8px;'>"
            f"👑 {html.escape(sub_status['status_label'])}</div>",
            unsafe_allow_html=True,
        )
    elif sub_status["badge_color"] == "green":
        st.success(f"🟢 {sub_status['status_label']}")
    elif sub_status["badge_color"] == "blue":
        st.info(f"🔵 {sub_status['status_label']}")
    elif sub_status["badge_color"] == "orange":
        st.warning(f"🟠 {sub_status['status_label']}")
    elif sub_status["badge_color"] == "purple":
        st.markdown(f"🟣 **{sub_status['status_label']}**")
    else:
        st.error(f"🔴 {sub_status['status_label']}")

    if current_user.get("precio_especial"):
        st.caption(f"🏷️ **Promo asignada:** {current_user['precio_especial']}")

    if st.button("🚪 Cerrar Sesión", use_container_width=True):
        st.session_state.current_user = None
        st.session_state.selected_doc = None
        st.session_state.search_results = None
        st.rerun()

    st.markdown("---")

    # Configuración de IA (Google Gemini)
    with st.expander("⚙️ **Motor de IA (Gemini)**", expanded=False):
        # Mostrar estado actual de la clave
        if ai.is_configured():
            st.success("✅ IA configurada y lista")
        else:
            st.warning("⚠️ API Key no cargada — ingresala aquí si persiste el problema")

        user_key = st.text_input(
            "API Key de Gemini (opcional, si ya está en Secrets):",
            value="",
            type="password",
            help="Solo necesaria si la IA no funciona. Obtenela gratis en aistudio.google.com"
        )
        if user_key and user_key.strip() and user_key != st.session_state.gemini_key:
            st.session_state.gemini_key = user_key.strip()
            ai.set_api_key(user_key.strip())
            st.success("✅ API Key actualizada para esta sesión")

        modelos_disponibles = [
            "gemini-3.5-flash-lite",
            "gemini-flash-lite-latest",
            "gemini-3.1-flash-lite",
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.5-flash",
            "gemini-flash-latest",
            "gemini-pro-latest",
        ]
        default_idx = modelos_disponibles.index(ai.model_name) if ai.model_name in modelos_disponibles else 0
        selected_model = st.selectbox(
            "Modelo Gemini:",
            modelos_disponibles,
            index=default_idx,
            help="Si el modelo elegido está saturado, el sistema cambia automáticamente a uno de respaldo."
        )
        if selected_model != ai.model_name:
            ai.model_name = selected_model

    st.markdown("#### 🔍 **Filtros de Búsqueda**")

    st.markdown("**Buscar en:**")
    src_jujuy = st.checkbox("🏛️ Poder Judicial de Jujuy", value=True, key="src_jujuy")
    saij_tipo = "Todos (Normativa, Doctrina y Fallos)"

    if es_premium:
        src_csjn = st.checkbox("⚖️ Corte Suprema de Justicia de la Nación (CSJN)", value=True, key="src_csjn")
        src_saij = st.checkbox("📚 Doctrina y Normativa SAIJ", value=False, key="src_saij")
        if src_saij:
            saij_tipo = st.selectbox(
                "Tipo de contenido SAIJ:",
                list(SAIJClient.FACET_MAP.keys()),
                index=0,
            )
    else:
        st.checkbox(
            "⚖️ CSJN — Corte Suprema de la Nación 🔒 (Solo PREMIUM)",
            value=False,
            disabled=True,
            key="src_csjn_locked",
            help="Disponible únicamente en la versión PREMIUM Nacional.",
        )
        st.checkbox(
            "📚 SAIJ — Doctrina y Normativa Nacional 🔒 (Solo PREMIUM)",
            value=False,
            disabled=True,
            key="src_saij_locked",
            help="Disponible únicamente en la versión PREMIUM Nacional.",
        )
        src_csjn = False
        src_saij = False
        st.caption("👑 *Actualiza a **PREMIUM** para buscar también en CSJN y SAIJ (ver pestaña 'Pasar a PREMIUM').*")

    palabras_input = st.text_input(
        "Términos jurídicos / Voces:",
        placeholder="Ej: despido injuria indemnizacion",
        help="Separa las palabras clave por espacio o coma."
    )

    modo_palabras = st.radio(
        "Criterio:",
        ["Contener TODAS (AND)", "Contener CUALQUIERA (OR)"],
        index=0
    )
    filtro_palabras_val = 1 if "TODAS" in modo_palabras else 2

    texto_libre = st.text_input(
        "Frase en texto:",
        placeholder="Ej: daño moral por discriminación"
    )

    fuero_seleccionado = "Todos los Fueros"
    organo_seleccionado = {"id": 0, "nombre": "Todos los Tribunales / Salas"}
    num_expte = ""
    if src_jujuy:
        with st.expander("🏛️ **Filtros específicos de Jujuy**", expanded=False):
            fueros_map = cargar_fueros_map()
            fuero_seleccionado = st.selectbox("Fuero / Jurisdicción:", list(fueros_map.keys()), index=0)

            organos_disponibles = [{"id": 0, "nombre": "Todos los Tribunales / Salas"}] + fueros_map[fuero_seleccionado]
            organo_seleccionado = st.selectbox(
                "Tribunal / Sala:",
                options=organos_disponibles,
                format_func=lambda x: x["nombre"],
                index=0
            )
            num_expte = st.text_input("Expte N°:", placeholder="Ej: 275639")
    else:
        num_expte = st.text_input("Expte / Causa N° (opcional):", placeholder="Ej: 2474")

    anio_val = st.text_input("Año (opcional):", placeholder="Ej: 2024")

    buscar_btn = st.button("🔎 Buscar Jurisprudencia", type="primary", use_container_width=True)

# --- EJECUCIÓN DE BÚSQUEDA MULTI-FUENTE ---
if buscar_btn:
    if not (src_jujuy or src_csjn or src_saij):
        st.sidebar.warning("⚠️ Selecciona al menos una fuente de búsqueda (Jujuy, CSJN o SAIJ).")
    else:
        keywords = [w.strip() for w in palabras_input.replace(",", " ").split() if w.strip()] if palabras_input else None
        id_organo = organo_seleccionado["id"] if organo_seleccionado["id"] > 0 else None
        anio_int = int(anio_val) if anio_val.strip().isdigit() else None

        fuentes_activas = sum([bool(src_jujuy), bool(src_csjn), bool(src_saij)])
        limite_por_fuente = 20 if fuentes_activas == 1 else 12

        listas_por_fuente: List[List[Dict[str, Any]]] = []
        desglose: Dict[str, int] = {}
        errores_fuentes: List[str] = []
        total_global = 0

        with st.spinner("Consultando fuentes jurídicas seleccionadas..."):
            if src_jujuy:
                res_j = client.search_sentencias(
                    keywords=keywords,
                    filtro_palabras=filtro_palabras_val,
                    texto=texto_libre,
                    id_organo=id_organo,
                    anio=anio_int,
                    numero_expediente=num_expte,
                    limit=limite_por_fuente
                )
                tot_j = res_j.get("total", 0)
                total_global += tot_j
                desglose["🏛️ Jujuy"] = tot_j
                if res_j.get("error"):
                    errores_fuentes.append(f"Jujuy: {res_j['error']}")
                j_items = []
                for it in res_j.get("items", []):
                    tes = parsear_tesauros(it.get("tesauros"))
                    j_items.append({
                        "fuente_id": "jujuy",
                        "fuente_badge": "Jujuy",
                        "id_documento": str(it.get("id_documento", "")),
                        "expediente": f"{it.get('serie', '')}-{it.get('numero_expediente', '')}/{it.get('anio', '')}",
                        "organo": str(it.get("organo") or "Poder Judicial de Jujuy"),
                        "titulo_breve": ", ".join(tes[:5]) if tes else str(it.get("organo") or "-"),
                        "fecha": (it.get("fecha") or "")[:10],
                        "tesauros": tes,
                        "url_oficial": "",
                        "raw": it,
                    })
                listas_por_fuente.append(j_items)

            if src_csjn:
                res_c = csjn_client.search(
                    keywords=keywords,
                    filtro_palabras=filtro_palabras_val,
                    texto=texto_libre,
                    anio=anio_int,
                    numero_expediente=num_expte,
                    limit=limite_por_fuente
                )
                tot_c = res_c.get("total", 0)
                total_global += tot_c
                desglose["⚖️ CSJN"] = tot_c
                if res_c.get("error"):
                    errores_fuentes.append(f"CSJN: {res_c['error']}")
                listas_por_fuente.append(res_c.get("items", []))

            if src_saij:
                res_s = saij_client.search(
                    keywords=keywords,
                    filtro_palabras=filtro_palabras_val,
                    texto=texto_libre,
                    tipo_contenido=saij_tipo,
                    anio=anio_int,
                    limit=limite_por_fuente
                )
                tot_s = res_s.get("total", 0)
                total_global += tot_s
                desglose["📚 SAIJ"] = tot_s
                if res_s.get("error"):
                    errores_fuentes.append(f"SAIJ: {res_s['error']}")
                listas_por_fuente.append(res_s.get("items", []))

            # Intercalar resultados de las fuentes seleccionadas para que todas tengan visibilidad
            items_combinados: List[Dict[str, Any]] = []
            max_len = max((len(lst) for lst in listas_por_fuente), default=0)
            for idx in range(max_len):
                for lst in listas_por_fuente:
                    if idx < len(lst):
                        items_combinados.append(lst[idx])

            st.session_state.search_results = {
                "total": total_global,
                "desglose": desglose,
                "items": items_combinados,
                "errores": errores_fuentes,
            }
            st.session_state.selected_doc = None
            st.session_state.chat_history = []


# --- FUNCIÓN AUXILIAR DE PAYWALL Y COMPARATIVA PRO vs PREMIUM ---
def _render_plan_checkout_button(plan_id: str, label: str, key_suffix: str, is_primary: bool = False):
    """Genera o muestra el enlace de pago en Mercado Pago vinculado al usuario actual."""
    static_url = (PLANS_CATALOG.get(plan_id, {}).get("static_link") or "").strip()
    cache_key = f"mp_checkout_url_{plan_id}"

    if not mp_client.is_configured() and static_url:
        st.link_button(
            label,
            static_url,
            type="primary" if is_primary else "secondary",
            use_container_width=True,
        )
        return

    btn_type = "primary" if is_primary else "secondary"
    if st.button(label, key=f"btn_{plan_id}_{key_suffix}", type=btn_type, use_container_width=True):
        if not mp_client.is_configured():
            st.info(
                "💳 Para habilitar el cobro automático con Mercado Pago, configura `MP_ACCESS_TOKEN` "
                "(o `MP_LINK_*`) en el archivo `.env` / Secrets."
            )
        else:
            with st.spinner("Generando enlace seguro de Mercado Pago..."):
                pref = mp_client.create_checkout_preference(current_user, plan_id)
            if pref.get("success") and pref.get("url"):
                st.session_state[cache_key] = pref["url"]
            else:
                st.error(f"No se pudo generar el link de pago: {pref.get('error')}")

    generated_url = st.session_state.get(cache_key)
    if generated_url:
        st.link_button(
            "🟢 Abrir Checkout de Mercado Pago →",
            generated_url,
            type="primary",
            use_container_width=True,
        )


def _render_tarjetas_planes(sufijo: str = ""):
    col_p1, col_p2, col_p3 = st.columns(3)
    with col_p1:
        st.markdown("""
        <div class='pricing-card'>
            <h4>👤 PRO Local (Jujuy)</h4>
            <h2 style='color: #2563EB;'>$38.000 <span style='font-size: 0.9rem;'>/ mes</span></h2>
            <p>Para litigio provincial en Jujuy.</p>
            <hr/>
            <p>✓ 377.000+ fallos de Jujuy</p>
            <p>✓ Copiloto IA ilimitado (local)</p>
            <p>✓ Holding, Estrategia y Redactor</p>
            <p style='color:#9CA3AF;'>✗ Sin CSJN ni SAIJ Nacional</p>
        </div>
        """, unsafe_allow_html=True)
        _render_plan_checkout_button("pro_mensual", "💳 Suscribirme PRO Local (MP)", sufijo)

    with col_p2:
        st.markdown("""
        <div class='pricing-card' style='border: 2px solid #D97706; background: linear-gradient(180deg, #FFFBEB 0%, #FFFFFF 35%);'>
            <span style='background: #D97706; color: white; padding: 2px 10px; border-radius: 4px; font-size: 0.75rem; font-weight:700;'>👑 SUITE NACIONAL RECOMENDADA</span>
            <h4>👑 PREMIUM Nacional</h4>
            <h2 style='color: #B45309;'>$69.000 <span style='font-size: 0.9rem;'>/ mes</span></h2>
            <p>Todo Jujuy + Corte Suprema + SAIJ.</p>
            <hr/>
            <p>✓ Todo lo del plan PRO Local</p>
            <p>✓ <b>Fallos PDF + Sumarios CSJN</b></p>
            <p>✓ <b>Leyes, Doctrina y Fallos SAIJ</b></p>
            <p>✓ Redactor con doctrina nacional</p>
        </div>
        """, unsafe_allow_html=True)
        _render_plan_checkout_button("premium_mensual", "👑 Actualizar a PREMIUM (Mercado Pago)", sufijo, is_primary=True)

    with col_p3:
        st.markdown("""
        <div class='pricing-card'>
            <h4>⚖️ Estudio PREMIUM</h4>
            <h2 style='color: #1E3A8A;'>$149.000 <span style='font-size: 0.9rem;'>/ mes</span></h2>
            <p>Para bufetes de hasta 5 abogados.</p>
            <hr/>
            <p>✓ Acceso total Jujuy + CSJN + SAIJ</p>
            <p>✓ Hasta 5 licencias simultáneas</p>
            <p>✓ Soporte prioritario por WhatsApp</p>
            <p>✓ Capacitación del equipo</p>
        </div>
        """, unsafe_allow_html=True)
        _render_plan_checkout_button("estudio_premium", "💳 Suscribir Estudio PREMIUM", sufijo)

    if mp_client.is_configured():
        with st.expander("🔄 ¿Ya abonaste y no volvió automático? Verificar por N° de operación MP", expanded=False):
            col_op, col_v = st.columns([3, 2])
            with col_op:
                op_id = st.text_input(
                    "N° de operación / Payment ID de Mercado Pago:",
                    placeholder="Ej: 1234567890",
                    key=f"mp_op_{sufijo}",
                )
            with col_v:
                st.write("")
                st.write("")
                if st.button("✅ Verificar y Activar Ahora", key=f"mp_ver_{sufijo}", use_container_width=True):
                    if op_id.strip().isdigit():
                        res_v = mp_client.process_payment_notification(op_id.strip(), origen="manual_verify")
                        if res_v.get("activated"):
                            st.success(f"🎉 ¡Pago verificado! Plan **{res_v.get('plan')}** activado.")
                            st.rerun()
                        else:
                            st.error(f"No se pudo activar: {res_v.get('error') or res_v.get('payment_status')}")
                    else:
                        st.warning("Ingresa solo el número de operación de Mercado Pago.")


def mostrar_paywall(motivo: str = "", sufijo: str = ""):
    st.markdown(f"""
    <div class='paywall-box'>
        <h3 style='color: #1E3A8A; margin-top: 0;'>🔒 Función Exclusiva de LEGAL IA PRO / PREMIUM</h3>
        <p style='font-size: 1.05rem; color: #374151;'>
            {motivo or 'Tu período de suscripción ha expirado. Por favor renueva tu membresía para continuar.'}
        </p>
        <p style='color: #1E3A8A; font-weight: 600; font-size: 1.05rem;'>
            ⚡ Actualiza tu plan <u>ahora</u> para desbloquear <b>de forma inmediata</b>:
            análisis doctrinal ilimitado, evaluación táctica de casos y redactor de escritos procesales.<br>
            <span style='color:#16A34A;'>✅ La activación es instantánea: una vez abonado, accedés en segundos.</span>
        </p>
    </div>
    """, unsafe_allow_html=True)
    _render_tarjetas_planes(sufijo=sufijo)


def mostrar_propuesta_premium():
    st.markdown("""
    <div class='paywall-box' style='border-color:#D97706; background: linear-gradient(135deg, #FFFBEB 0%, #FEF3C7 100%);'>
        <h2 style='color:#92400E; margin-top:0;'>👑 LEGAL IA PREMIUM — Suite Nacional (Jujuy + CSJN + SAIJ)</h2>
        <p style='font-size:1.05rem; color:#374151;'>
            Tu plan actual incluye el acceso local al <b>Poder Judicial de Jujuy</b>.
            Al pasar a <b>PREMIUM</b> desbloqueas en el acto las fuentes nacionales oficiales para
            fundamentar apelaciones, recursos extraordinarios y casos complejos con jerarquía constitucional.
        </p>
        <p style='color:#16A34A; font-weight:700;'>
            ⚡ Activación inmediata tras abonar: sin instalaciones ni demoras.
        </p>
    </div>
    """, unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("""
        ### ⚖️ Corte Suprema de Justicia de la Nación (CSJN)
        - **Fallos completos en PDF y sumarios oficiales:** lectura directa sin salir de la plataforma.
        - **Doctrina constitucional obligatoria:** cita exactamente el criterio del Máximo Tribunal en materia laboral, civil, penal y previsional.
        - **Ideal para instancias superiores:** fortalece expresiones de agravios, inconstitucionalidades y Recursos Extraordinarios.
        """)
    with c2:
        st.markdown("""
        ### 📚 Biblioteca Jurídica Nacional SAIJ
        - **Legislación Nacional vigente:** acceso instantáneo a leyes de fondo, decretos y resoluciones con su articulado.
        - **Doctrina de juristas argentinos:** artículos académicos listos para respaldar tus argumentos.
        - **Jurisprudencia Federal y de Cámaras:** antecedentes de todo el país en un único buscador.
        """)

    st.markdown("---")
    _render_tarjetas_planes(sufijo="tab_premium")


# --- NAVEGACIÓN PRINCIPAL ---
es_admin = (current_user.get("rol") == "admin")
tabs_titulos = ["📋 **Buscador & Copiloto**"]
idx_premium = None
idx_admin = None

if not es_premium:
    idx_premium = len(tabs_titulos)
    tabs_titulos.append("👑 **Pasar a PREMIUM (CSJN + SAIJ)**")

if es_admin:
    idx_admin = len(tabs_titulos)
    tabs_titulos.append("🛡️ **Panel de Administración (Suscripciones)**")

tabs_principales = st.tabs(tabs_titulos)

# ==============================================================================
# TAB 1: BUSCADOR & COPILOTO
# ==============================================================================
with tabs_principales[0]:
    results = st.session_state.search_results

    if results is None:
        if es_premium:
            st.markdown("<h2 class='main-header'>⚖️ LEGAL IA PREMIUM | Suite Nacional de Inteligencia Jurídica</h2>", unsafe_allow_html=True)
            st.markdown("<p class='sub-header'>Buscador integrado en tiempo real sobre Poder Judicial de Jujuy, Corte Suprema de Justicia de la Nación (CSJN) y SAIJ.</p>", unsafe_allow_html=True)
            st.info("💡 **Marca en el panel izquierdo las fuentes que deseas consultar (Jujuy, CSJN y/o SAIJ), ingresa términos jurídicos y haz clic en 'Buscar Jurisprudencia'.**")
        else:
            st.markdown("<h2 class='main-header'>⚖️ LEGAL IA | Análisis Jurisprudencial de Jujuy</h2>", unsafe_allow_html=True)
            st.markdown("<p class='sub-header'>Tu copiloto de investigación y redacción jurídica conectado en tiempo real al Poder Judicial de Jujuy.</p>", unsafe_allow_html=True)
            st.info("💡 **Ingresa términos jurídicos en el panel izquierdo y haz clic en 'Buscar Jurisprudencia'.** *(¿Necesitas fallos de la CSJN y leyes/doctrina SAIJ? Mira la pestaña **👑 Pasar a PREMIUM**.)*")

        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown("""
            **1. Búsqueda Oficial en Vivo**
            - 🏛️ **Jujuy**: 377.000+ resoluciones provinciales.
            - ⚖️ **CSJN** *(PREMIUM)*: Fallos PDF y sumarios de la Corte Suprema.
            - 📚 **SAIJ** *(PREMIUM)*: Leyes nacionales, doctrina y fallos federales.
            """)
        with col2:
            st.markdown("""
            **2. Criterio del Juez**
            - Extracción de la regla jurídica (*Ratio Decidendi*).
            - Evaluación táctica según representes a actora o demandada.
            """)
        with col3:
            st.markdown("""
            **3. Redacción Forense**
            - Capítulos de jurisprudencia redactados a medida.
            - Citas formales con Expte., Sala y Fecha exactas.
            """)
    else:
        total = results.get("total", 0)
        items = results.get("items", [])
        desglose = results.get("desglose", {})
        errores_res = results.get("errores", [])

        st.markdown(f"#### Se encontraron **{total:,}** documentos vinculados")
        if desglose:
            cols_des = st.columns(len(desglose))
            for idx_d, (nombre_f, cant_f) in enumerate(desglose.items()):
                cols_des[idx_d].metric(nombre_f, f"{cant_f:,}")

        for err_msg in errores_res:
            st.warning(f"⚠️ Aviso de conexión ({err_msg})")

        if not items:
            st.warning("No se encontraron resultados con los filtros ingresados. Intenta ampliar los términos de búsqueda o probar otra fuente.")
        else:
            tab_listado, tab_detalle = st.tabs(["📋 **Resultados Encontrados**", "📖 **Documento Seleccionado & Copiloto IA**"])

            with tab_listado:
                try:
                    rows = []
                    for it in items:
                        fuente_id = it.get("fuente_id", "jujuy")
                        fuente_badge = it.get("fuente_badge", "Jujuy")
                        fecha_raw = (it.get("fecha") or "")[:10]
                        titulo_o_voces = it.get("titulo_breve") or "-"
                        rows.append({
                            "FuenteID": fuente_id,
                            "Fuente": fuente_badge,
                            "ID": str(it.get("id_documento", "")),
                            "Expediente": str(it.get("expediente") or "-"),
                            "Tribunal / Autor": str(it.get("organo") or "-"),
                            "Fecha": fecha_raw or "-",
                            "Carátula / Voces": str(titulo_o_voces),
                        })

                    # Mostrar tabla HTML segura con insignia por fuente
                    if rows:
                        tabla_html = """
                        <style>
                        .tabla-fallos { width:100%; border-collapse:collapse; font-size:0.86rem; }
                        .tabla-fallos th { background:#1E3A8A; color:white; padding:8px 10px; text-align:left; }
                        .tabla-fallos td { padding:7px 10px; border-bottom:1px solid #E5E7EB; vertical-align:top; }
                        .tabla-fallos tr:hover td { background:#EFF6FF; }
                        </style>
                        <table class='tabla-fallos'>
                        <tr><th>#</th><th>Fuente</th><th>Expediente / Norma</th><th>Tribunal / Autor / Emisor</th><th>Fecha</th><th>Carátula / Voces</th></tr>
                        """
                        for i, r in enumerate(rows, 1):
                            if r["FuenteID"] == "csjn":
                                badge_cls = "badge-fuente-csjn"
                            elif r["FuenteID"] == "saij":
                                badge_cls = "badge-fuente-saij"
                            else:
                                badge_cls = "badge-fuente-jujuy"

                            tabla_html += f"""<tr>
                            <td>{i}</td>
                            <td><span class='{badge_cls}'>{html.escape(r['Fuente'])}</span></td>
                            <td><b>{html.escape(r['Expediente'])}</b></td>
                            <td>{html.escape(r['Tribunal / Autor'])}</td>
                            <td style='white-space:nowrap'>{html.escape(r['Fecha'])}</td>
                            <td style='color:#475569;font-size:0.82rem'>{html.escape(r['Carátula / Voces'][:180])}</td>
                            </tr>"""
                        tabla_html += "</table>"
                        st.markdown(tabla_html, unsafe_allow_html=True)
                except Exception as e:
                    st.error(f"Error al mostrar resultados: {e}")
                    rows = []

                st.markdown("##### **Seleccionar un documento para abrir y analizar:**")
                opciones_sentencias = {
                    f"[{r['Fuente']}] [{r['Expediente']}] - {r['Tribunal / Autor'][:45]} ({r['Fecha']})": (r["FuenteID"], r["ID"])
                    for r in rows
                }

                if not opciones_sentencias:
                    st.warning("No se pudieron listar los resultados. Intentá buscar nuevamente.")
                else:
                    selected_label = st.selectbox(
                        "Elige la resolución, norma o doctrina a examinar:",
                        options=list(opciones_sentencias.keys()),
                        index=0
                    )

                    col_btn, _ = st.columns([2, 5])
                    with col_btn:
                        if st.button("🚀 Abrir en Copiloto Legal", type="primary", use_container_width=True):
                            fuente_sel, id_sel = opciones_sentencias[selected_label]
                            with st.spinner("Descargando texto completo oficial..."):
                                if fuente_sel == "jujuy":
                                    full_doc = client.get_sentencia(id_sel)
                                    if full_doc:
                                        full_doc["fuente_id"] = "jujuy"
                                        full_doc["fuente_badge"] = "Poder Judicial de Jujuy"
                                else:
                                    full_doc = saij_client.get_documento(id_sel, fuente_id=fuente_sel)

                                if full_doc:
                                    st.session_state.selected_doc = full_doc
                                    st.session_state.chat_history = []
                                    st.rerun()
                                else:
                                    st.error("No se pudo obtener el texto íntegro del documento seleccionado.")


            with tab_detalle:
                doc = st.session_state.selected_doc

                def _titulo_documento(d: Dict[str, Any]) -> str:
                    if d.get("fuente_id", "jujuy") == "jujuy":
                        return f"Expediente N° {d.get('serie', '')}-{d.get('numero_expediente', '')}/{d.get('anio', '')}"
                    return str(d.get("cita_oficial") or f"{d.get('serie', '')} {d.get('numero_expediente', '')}").strip()

                def _render_doc_card(d: Dict[str, Any], locked: bool = False):
                    fuente_lbl = html.escape(str(d.get("fuente_badge") or "Poder Judicial de Jujuy"))
                    organo_lbl = html.escape(str(d.get("organo") or "Poder Judicial de Jujuy"))
                    fecha_lbl = html.escape(str(d.get("fecha", "")[:10]))
                    titulo_lbl = html.escape(_titulo_documento(d))
                    lock_html = (
                        "<p style='color:#6B7280; font-style:italic;'>"
                        "🔒 El texto completo, el análisis doctrinal y la redacción de escritos están bloqueados. "
                        "Renueva tu membresía para acceder.</p>"
                        if locked else ""
                    )
                    st.markdown(f"""
                    <div class='legal-card'>
                        <div style='display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;'>
                            <div>
                                <span class='badge-tesauro'>{fuente_lbl}</span>
                                <span class='badge-organo'>{organo_lbl}</span>
                            </div>
                            <span class='badge-fecha'>📅 {fecha_lbl}</span>
                        </div>
                        <h3 style='margin-top: 10px; margin-bottom: 6px; color: #1E293B;'>
                            {titulo_lbl}
                        </h3>
                        {lock_html}
                    </div>
                    """, unsafe_allow_html=True)

                if not doc:
                    st.info("👈 Por favor selecciona un documento en la pestaña anterior y haz clic en **'Abrir en Copiloto Legal'**.")
                elif not sub_status["has_access"]:
                    _render_doc_card(doc, locked=True)
                    mostrar_paywall(sub_status["message"], sufijo="detalle")
                else:
                    _render_doc_card(doc, locked=False)

                    sub_texto, sub_holding, sub_estrategia, sub_redactor, sub_chat = st.tabs([
                        "📄 **Texto Íntegro**",
                        "⚖️ **Holding & Ratio Decidendi**",
                        "🎯 **Análisis Estratégico (Mi Caso)**",
                        "✍️ **Redactor de Citas Procesales**",
                        "💬 **Chat con el Documento**"
                    ])

                    # 1. TEXTO COMPLETO (Permitido siempre para leer)
                    with sub_texto:
                        st.markdown("**Cita oficial / Referencia formal:**")
                        st.code(doc.get("cita_oficial", ""), language="text")

                        if doc.get("url_oficial"):
                            st.link_button("🔗 Ver documento original en SAIJ / Portal Oficial", doc["url_oficial"])

                        tesauros_list = parsear_tesauros(doc.get("tesauros"))
                        if tesauros_list:
                            st.markdown("**Descriptores temáticos:**")
                            badges_html = "".join([f"<span class='badge-tesauro'>{html.escape(str(t))}</span>" for t in tesauros_list])
                            st.markdown(badges_html, unsafe_allow_html=True)
                            st.write("")

                        st.text_area(
                            "Texto Completo de la Sentencia (Autos, Vistos, Considerandos y Resuelve):",
                            value=doc.get("texto_limpio", ""),
                            height=480
                        )

                    # 2. HOLDING & RATIO DECIDENDI
                    with sub_holding:
                        st.markdown("#### Síntesis Doctrinal y Regla de Derecho")
                        if not sub_status["has_access"]:
                            mostrar_paywall(sub_status["message"], sufijo="holding")
                        else:
                            if st.button("⚡ Generar Análisis Doctrinal y Holding", key="btn_holding", type="primary"):
                                with st.spinner("Analizando considerandos y ratio decidendi con Gemini..."):
                                    analisis = ai.sintetizar_holding(doc)
                                    if analisis.startswith(("❌", "⚠️")):
                                        st.session_state["holding_err_" + str(doc.get("id_documento"))] = analisis
                                    else:
                                        st.session_state.pop("holding_err_" + str(doc.get("id_documento")), None)
                                        record_user_query(current_user["id"], "holding", str(doc.get("id_documento")))
                                        st.session_state["holding_cache_" + str(doc.get("id_documento"))] = analisis
                                    st.rerun()

                            err_holding = st.session_state.get("holding_err_" + str(doc.get("id_documento")))
                            if err_holding:
                                st.error(err_holding)
                            cache_holding = st.session_state.get("holding_cache_" + str(doc.get("id_documento")))
                            if cache_holding:
                                st.markdown(cache_holding)

                    # 3. ANÁLISIS ESTRATÉGICO
                    with sub_estrategia:
                        st.markdown("#### Evaluación Táctica frente a tu Caso")
                        if not sub_status["has_access"]:
                            mostrar_paywall(sub_status["message"], sufijo="estrategia")
                        else:
                            col_rol, _ = st.columns([2, 3])
                            with col_rol:
                                rol_abogado = st.selectbox("Parte que representas:", ["Parte Actora / Demandante", "Parte Demandada", "Parte Recurrente / Apelante", "Parte Recurrida"], index=0)

                            caso_abogado_input = st.text_area(
                                "Describe brevemente los hechos y pretensión de tu cliente:",
                                placeholder="Ej: Empleado despedido con justa causa por ausencias reiteradas...",
                                height=120
                            )

                            if st.button("🎯 Evaluar Impacto en mi Caso", key="btn_estrategia", type="primary"):
                                if not caso_abogado_input.strip():
                                    st.warning("Por favor describe los hechos de tu caso antes de analizar.")
                                else:
                                    with st.spinner("Evaluando viabilidad jurídica con Gemini..."):
                                        est_resp = ai.analizar_postura_estratégica(doc, caso_abogado_input, rol_abogado)
                                        if est_resp.startswith(("❌", "⚠️")):
                                            st.session_state["estrategia_err_" + str(doc.get("id_documento"))] = est_resp
                                        else:
                                            st.session_state.pop("estrategia_err_" + str(doc.get("id_documento")), None)
                                            record_user_query(current_user["id"], "estrategia", str(doc.get("id_documento")))
                                            st.session_state["estrategia_cache_" + str(doc.get("id_documento"))] = est_resp
                                        st.rerun()

                            err_est = st.session_state.get("estrategia_err_" + str(doc.get("id_documento")))
                            if err_est:
                                st.error(err_est)
                            cache_est = st.session_state.get("estrategia_cache_" + str(doc.get("id_documento")))
                            if cache_est:
                                st.markdown(cache_est)

                    # 4. REDACTOR DE CITAS
                    with sub_redactor:
                        st.markdown("#### Generador de Capítulos de Jurisprudencia")
                        if not sub_status["has_access"]:
                            mostrar_paywall(sub_status["message"], sufijo="redactor")
                        else:
                            col_tipo, col_tesis = st.columns([1, 2])
                            with col_tipo:
                                tipo_escrito = st.selectbox(
                                    "Tipo de presentación:",
                                    ["Demanda", "Contestación de Demanda", "Expresión de Agravios / Apelación", "Alegato de Bien Probado", "Recurso Extraordinario"]
                                )
                            with col_tesis:
                                tesis_input = st.text_input(
                                    "Tesis a sustentar:",
                                    placeholder="Ej: Inadmisibilidad de la injuria laboral invocada"
                                )

                            if st.button("✍️ Redactar Capítulo Procesal", key="btn_redactar", type="primary"):
                                with st.spinner("Redactando texto forense con citas judiciales exactas..."):
                                    redaccion = ai.redactar_escrito_juridico(doc, tipo_escrito, tesis_input or "Aplicación de jurisprudencia")
                                    if redaccion.startswith(("❌", "⚠️")):
                                        st.session_state["redactor_err_" + str(doc.get("id_documento"))] = redaccion
                                    else:
                                        st.session_state.pop("redactor_err_" + str(doc.get("id_documento")), None)
                                        record_user_query(current_user["id"], "redaccion", str(doc.get("id_documento")))
                                        st.session_state["redactor_cache_" + str(doc.get("id_documento"))] = redaccion
                                    st.rerun()

                            err_red = st.session_state.get("redactor_err_" + str(doc.get("id_documento")))
                            if err_red:
                                st.error(err_red)
                            cache_red = st.session_state.get("redactor_cache_" + str(doc.get("id_documento")))
                            if cache_red:
                                st.markdown(cache_red)
                                st.download_button(
                                    "📥 Descargar fragmento procesal (.txt)",
                                    data=cache_red,
                                    file_name=f"jurisprudencia_{doc.get('numero_expediente', 'fallo')}.txt",
                                    mime="text/plain"
                                )

                    # 5. CHAT CON LA SENTENCIA
                    with sub_chat:
                        st.markdown("#### Preguntas y Respuestas sobre el Fallo")
                        if not sub_status["has_access"]:
                            mostrar_paywall(sub_status["message"], sufijo="chat")
                        else:
                            for msg in st.session_state.chat_history:
                                with st.chat_message(msg["role"]):
                                    st.markdown(msg["content"])

                            pregunta_user = st.chat_input("Escribe tu consulta sobre la sentencia...")
                            if pregunta_user:
                                st.session_state.chat_history.append({"role": "user", "content": pregunta_user})
                                with st.chat_message("user"):
                                    st.markdown(pregunta_user)

                                with st.chat_message("assistant"):
                                    with st.spinner("Consultando los considerandos del fallo..."):
                                        resp_chat = ai.chat_con_sentencia(doc, pregunta_user, st.session_state.chat_history)
                                        if resp_chat.startswith(("❌", "⚠️")):
                                            st.error(resp_chat)
                                        else:
                                            record_user_query(current_user["id"], "chat", str(doc.get("id_documento")))
                                            st.markdown(resp_chat)
                                            st.session_state.chat_history.append({"role": "assistant", "content": resp_chat})


# ==============================================================================
# TAB EXTRA: PROPUESTA PREMIUM (SOLO PARA NO-PREMIUM)
# ==============================================================================
if idx_premium is not None:
    with tabs_principales[idx_premium]:
        mostrar_propuesta_premium()


# ==============================================================================
# TAB ADMIN: PANEL DE ADMINISTRACIÓN (SOLO PARA ADMINS)
# ==============================================================================
if es_admin and idx_admin is not None:
    with tabs_principales[idx_admin]:
        st.markdown("### 🛡️ Centro de Control de Suscripciones y Clientes")
        st.caption("Administra las altas, vencimientos, renovaciones y estado de los estudios jurídicos matriculados.")

        usuarios = get_all_users()
        total_users = len(usuarios)
        pro_users = sum(1 for u in usuarios if u["plan"] in ["pro_mensual", "estudio_pro"])
        premium_users = sum(1 for u in usuarios if u["plan"] in ["premium_mensual", "estudio_premium", "pro_ilimitado"])
        trial_users = sum(1 for u in usuarios if u["plan"] == "trial_gratis")
        vencidos_users = sum(1 for u in usuarios if u["plan"] == "vencido")

        col_m1, col_m2, col_m3, col_m4, col_m5 = st.columns(5)
        col_m1.metric("Total Registrados", total_users)
        col_m2.metric("PRO Local (Jujuy)", pro_users)
        col_m3.metric("👑 PREMIUM Nacional", premium_users)
        col_m4.metric("Trial Gratuito", trial_users)
        col_m5.metric("Vencidos", vencidos_users)

        st.markdown("---")
        st.markdown("#### Lista de Clientes Registrados")

        # Tabla HTML para mejor visualización en admin
        tabla_adm = """
        <style>
        .tabla-admin { width:100%; border-collapse:collapse; font-size:0.82rem; }
        .tabla-admin th { background:#1E3A8A; color:white; padding:7px 10px; text-align:left; white-space:nowrap; }
        .tabla-admin td { padding:6px 10px; border-bottom:1px solid #E5E7EB; vertical-align:middle; }
        .tabla-admin tr:hover td { background:#F0F9FF; }
        .badge-pro { background:#D1FAE5; color:#065F46; padding:2px 7px; border-radius:10px; font-size:0.78rem; font-weight:600; }
        .badge-premium { background:#FEF3C7; color:#92400E; border:1px solid #F59E0B; padding:2px 7px; border-radius:10px; font-size:0.78rem; font-weight:700; }
        .badge-trial { background:#DBEAFE; color:#1E40AF; padding:2px 7px; border-radius:10px; font-size:0.78rem; }
        .badge-vencido { background:#FEE2E2; color:#991B1B; padding:2px 7px; border-radius:10px; font-size:0.78rem; }
        .badge-promo { background:#FEF3C7; color:#92400E; padding:2px 7px; border-radius:10px; font-size:0.78rem; font-weight:600; }
        </style>
        <table class='tabla-admin'>
        <tr><th>#</th><th>Nombre</th><th>Estudio</th><th>Email</th><th>Plan</th><th>Vencimiento</th><th>Consultas</th><th>Precio Especial</th><th>Nota</th><th>Activo</th></tr>
        """
        for u in usuarios:
            plan_val = str(u.get("plan", ""))
            if "premium" in plan_val or plan_val == "pro_ilimitado":
                plan_badge = f"<span class='badge-premium'>👑 {html.escape(plan_val)}</span>"
            elif "pro" in plan_val:
                plan_badge = f"<span class='badge-pro'>{html.escape(plan_val)}</span>"
            elif "vencido" in plan_val:
                plan_badge = f"<span class='badge-vencido'>{html.escape(plan_val)}</span>"
            else:
                plan_badge = f"<span class='badge-trial'>{html.escape(plan_val)}</span>"
            precio = u.get("precio_especial") or ""
            precio_html = f"<span class='badge-promo'>{html.escape(str(precio))}</span>" if precio else "-"
            nota = html.escape(str(u.get("nota_admin") or "-"))
            activo_txt = "✅" if u.get("activo") else "🚫"
            venc = html.escape(str((u.get("fecha_vencimiento") or "")[:10]))
            tabla_adm += f"""<tr>
            <td>{html.escape(str(u.get('id','')))}</td>
            <td><b>{html.escape(str(u.get('nombre_completo','')))}</b></td>
            <td>{html.escape(str(u.get('estudio_juridico','') or '-'))}</td>
            <td style='font-size:0.78rem'>{html.escape(str(u.get('email','')))}</td>
            <td>{plan_badge}</td>
            <td>{venc}</td>
            <td style='text-align:center'>{u.get('consultas_realizadas',0)}</td>
            <td>{precio_html}</td>
            <td style='font-size:0.78rem;color:#6B7280'>{nota}</td>
            <td style='text-align:center'>{activo_txt}</td>
            </tr>"""
        tabla_adm += "</table>"
        st.markdown(tabla_adm, unsafe_allow_html=True)

        st.markdown("---")
        st.markdown("#### Gestión y Renovación Manual de Membresía")

        col_u, col_plan, col_dias = st.columns([3, 2, 2])
        with col_u:
            opciones_u = {f"{u['nombre_completo']} ({u['email']})": u["id"] for u in usuarios if u["rol"] != "admin"}
            if opciones_u:
                user_sel_label = st.selectbox("Seleccionar Abogado:", list(opciones_u.keys()))
                user_id_sel = opciones_u[user_sel_label]
            else:
                user_id_sel = None
        with col_plan:
            nuevo_plan = st.selectbox(
                "Asignar Plan:",
                ["pro_mensual", "estudio_pro", "premium_mensual", "estudio_premium", "trial_gratis", "vencido"],
            )
        with col_dias:
            dias_ext = st.number_input("Días de Vigencia:", min_value=1, max_value=365, value=30)

        # Fila de promoción
        col_promo, col_nota = st.columns([2, 3])
        with col_promo:
            precio_esp = st.text_input(
                "💰 Precio Especial / Promoción:",
                placeholder="Ej: Lanzamiento 50% → $19.000",
                help="Texto libre que quedará visible en el perfil del cliente (ej: 'Precio lanzamiento 50% primer mes')"
            )
        with col_nota:
            nota_adm = st.text_input(
                "📝 Nota interna (solo la ve el admin):",
                placeholder="Ej: Referido por Estudio López, acordar renovación en dic."
            )

        col_act, col_btn_adm = st.columns([1, 2])
        with col_act:
            desactivar = st.checkbox("Desactivar cuenta (bloquear acceso)", value=False)
        with col_btn_adm:
            st.write("")
            if st.button("💾 Guardar Cambios de Membresía", type="primary", use_container_width=True):
                if user_id_sel:
                    admin_update_user(
                        user_id_sel, nuevo_plan, dias_ext,
                        activo=0 if desactivar else 1,
                        precio_especial=precio_esp.strip() or None,
                        nota_admin=nota_adm.strip() or None
                    )
                    st.success("✅ Membresía actualizada con éxito.")
                    st.rerun()

        st.markdown("---")
        st.markdown("#### 💳 Pagos Automáticos (Mercado Pago)")

        if mp_client.is_configured():
            modo_mp = "🧪 Sandbox / Prueba (TEST-)" if mp_client.is_sandbox() else "🟢 Producción (APP_USR-)"
            st.success(f"Mercado Pago conectado — Modo: **{modo_mp}**")
        else:
            st.info(
                "ℹ️ `MP_ACCESS_TOKEN` aún no configurado en `.env` / Secrets. "
                "Mientras tanto podés operar con links estáticos (`MP_LINK_*`) o activar pagos manuales arriba."
            )

        pagos = get_recent_payments(30)
        if not pagos:
            st.caption("Todavía no hay pagos automáticos registrados en `pagos_mp`.")
        else:
            tabla_pagos = """
            <table class='tabla-admin'>
            <tr><th>Fecha</th><th>ID Pago MP</th><th>Abogado / Email</th><th>Plan</th><th>Monto</th><th>Estado</th><th>Origen</th></tr>
            """
            for pg in pagos:
                titular = pg.get("nombre_completo") or pg.get("usuario_email") or pg.get("email_pagador") or "-"
                estado_pg = str(pg.get("estado") or "")
                est_cls = "badge-pro" if estado_pg == "approved" else "badge-vencido"
                tabla_pagos += f"""<tr>
                <td>{html.escape(str(pg.get('fecha_registro','')))}</td>
                <td><b>{html.escape(str(pg.get('mp_payment_id','')))}</b></td>
                <td>{html.escape(str(titular))}</td>
                <td>{html.escape(str(pg.get('plan_asignado','')))}</td>
                <td>${float(pg.get('monto') or 0):,.0f} {html.escape(str(pg.get('moneda','ARS')))}</td>
                <td><span class='{est_cls}'>{html.escape(estado_pg)}</span></td>
                <td>{html.escape(str(pg.get('origen','')))}</td>
                </tr>"""
            tabla_pagos += "</table>"
            st.markdown(tabla_pagos, unsafe_allow_html=True)

import os
from dotenv import load_dotenv

# Cargar variables de entorno desde .env si existe (uso local)
load_dotenv()

# Intentar leer desde Streamlit Secrets (Streamlit Cloud) o .env (local)
def _get_secret(key: str, default: str = "") -> str:
    """Lee un valor desde Streamlit Secrets (cloud) o variable de entorno (local)."""
    try:
        import streamlit as st
        if key in st.secrets and st.secrets[key]:
            return str(st.secrets[key])
        if "secrets" in st.secrets and key in st.secrets["secrets"] and st.secrets["secrets"][key]:
            return str(st.secrets["secrets"][key])
    except Exception:
        pass
    return os.getenv(key, default)

# URLs del Sistema Judicial de Jujuy
JUJUY_API_BASE = "https://jurisprudencia.justiciajujuy.gov.ar/endpoints/jurisprudencia/"
SEARCH_DOCUMENTS_URL = JUJUY_API_BASE + "search/documentos"
GET_SENTENCIA_URL    = JUJUY_API_BASE + "documentos/documento-sentencia/"
GET_REFERENCIAS_URL  = JUJUY_API_BASE + "documentos/documento-referencias/"
GET_ORGANOS_URL      = JUJUY_API_BASE + "search/organos?permisos=1"
GET_COMPETENCIAS_URL = JUJUY_API_BASE + "competencias/public/getAllPublic"
GET_TIPOS_DOC_URL    = JUJUY_API_BASE + "tipos_documento/public/getAllPublic"

# URLs del Sistema Argentino de Información Jurídica (SAIJ) y CSJN
SAIJ_BASE_URL        = "https://www.saij.gob.ar"
SAIJ_SEARCH_URL      = SAIJ_BASE_URL + "/busqueda"
SAIJ_DOCUMENT_URL    = SAIJ_BASE_URL + "/view-document"
SAIJ_DOWNLOAD_URL    = SAIJ_BASE_URL + "/descarga-archivo"

# Configuración de IA (Google Gemini)
GEMINI_API_KEY      = _get_secret("GEMINI_API_KEY")
DEFAULT_GEMINI_MODEL = _get_secret("GEMINI_MODEL", "gemini-3.5-flash-lite")

# Headers HTTP estándar para simular peticiones legítimas del navegador
DEFAULT_HEADERS = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept":          "application/json, text/plain, */*",
    "Accept-Language": "es-419,es;q=0.9,en;q=0.8",
    "Content-Type":    "application/json"
}

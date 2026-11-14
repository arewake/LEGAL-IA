import re
import html
import requests
from typing import Dict, List, Optional, Any
from config import (
    SEARCH_DOCUMENTS_URL,
    GET_SENTENCIA_URL,
    GET_REFERENCIAS_URL,
    GET_ORGANOS_URL,
    DEFAULT_HEADERS
)

class JujuyJudicialClient:
    """
    Cliente para la API REST del Sistema de Jurisprudencia del Poder Judicial de Jujuy.
    Permite buscar entre más de 370.000 resoluciones y recuperar el texto completo.
    """
    def __init__(self, timeout: int = 15):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self._organos_cache: Optional[List[Dict[str, Any]]] = None

    def get_organos(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """
        Obtiene la lista de los 133 órganos judiciales (Tribunales, Juzgados, Salas).
        """
        if self._organos_cache is not None and not force_refresh:
            return self._organos_cache

        try:
            res = self.session.get(GET_ORGANOS_URL, timeout=self.timeout)
            if res.status_code == 200:
                data = res.json()
                self._organos_cache = data.get("response", [])
                return self._organos_cache
        except Exception as e:
            print(f"Error al obtener órganos judiciales: {e}")
        return []

    def get_fueros_map(self) -> Dict[str, List[Dict[str, Any]]]:
        """
        Agrupa los órganos judiciales por Fuero para facilitar el filtrado visual.
        """
        organos = self.get_organos()
        fueros: Dict[str, List[Dict[str, Any]]] = {
            "Todos los Fueros": [],
            "Laboral": [],
            "Civil y Comercial": [],
            "Familia": [],
            "Penal": [],
            "Contencioso Administrativo": [],
            "Suprema Corte de Justicia (S.T.J.)": [],
            "Otros": []
        }

        for org in organos:
            nombre = org.get("nombre", "").strip()
            if not nombre:
                continue

            item = {"id": org.get("id_organo"), "nombre": nombre}
            fueros["Todos los Fueros"].append(item)

            nom_lower = nombre.lower()
            if "trabajo" in nom_lower or "laboral" in nom_lower:
                fueros["Laboral"].append(item)
            elif "civil" in nom_lower or "comercial" in nom_lower:
                fueros["Civil y Comercial"].append(item)
            elif "familia" in nom_lower or "menores" in nom_lower:
                fueros["Familia"].append(item)
            elif "penal" in nom_lower or "criminal" in nom_lower or "control" in nom_lower or "casaci" in nom_lower:
                fueros["Penal"].append(item)
            elif "contencioso" in nom_lower or "administrativo" in nom_lower:
                fueros["Contencioso Administrativo"].append(item)
            elif "suprema" in nom_lower or "superior" in nom_lower or "stj" in nom_lower:
                fueros["Suprema Corte de Justicia (S.T.J.)"].append(item)
            else:
                fueros["Otros"].append(item)

        return fueros

    def search_sentencias(
        self,
        keywords: Optional[List[str]] = None,
        filtro_palabras: int = 1,  # 1 = TODAS las palabras (AND), 2 = CUALQUIERA (OR)
        texto: Optional[str] = None,
        sumario: Optional[str] = None,
        id_organo: Optional[int] = None,
        anio: Optional[int] = None,
        numero_expediente: Optional[str] = None,
        serie: Optional[str] = None,
        fecha_desde: Optional[str] = None,
        fecha_hasta: Optional[str] = None,
        offset: int = 1,
        limit: int = 15,
        order_by: str = "fecha",
        order_by_direction: str = "DESC"
    ) -> Dict[str, Any]:
        """
        Realiza una búsqueda avanzada de sentencias en el backend de Jujuy.
        """
        url = f"{SEARCH_DOCUMENTS_URL}?offset={offset}&limit={limit}"
        
        payload: Dict[str, Any] = {
            "nueva_busqueda": True,
            "id_tipo_documento": 2,  # 2 = SENTENCIAS
            "orderBy": order_by,
            "orderByDirection": order_by_direction
        }

        if keywords:
            # Lista limpia de palabras clave
            clean_words = [w.strip() for w in keywords if w and w.strip()]
            if clean_words:
                payload["palabras"] = clean_words
                payload["filtroPalabras"] = filtro_palabras

        if texto and texto.strip():
            payload["texto"] = texto.strip()

        if sumario and sumario.strip():
            payload["sumario"] = sumario.strip()

        if id_organo and id_organo > 0:
            payload["id_organo"] = id_organo

        if anio and anio > 0:
            payload["anio"] = anio

        if numero_expediente and numero_expediente.strip():
            payload["numero_expediente"] = numero_expediente.strip()

        if serie and serie.strip():
            payload["serie"] = serie.strip().upper()

        if fecha_desde:
            payload["fechaDesde"] = f"{fecha_desde} 00:00:00"

        if fecha_hasta:
            payload["fechaHasta"] = f"{fecha_hasta} 23:59:59"

        try:
            res = self.session.post(url, json=payload, timeout=self.timeout)
            if res.status_code == 200:
                data = res.json()
                return {
                    "total": data.get("results", 0),
                    "items": data.get("response", []),
                    "offset": offset,
                    "limit": limit
                }
            else:
                return {"total": 0, "items": [], "error": f"Error HTTP {res.status_code}"}
        except Exception as e:
            return {"total": 0, "items": [], "error": str(e)}

    def get_sentencia(self, id_documento: int) -> Optional[Dict[str, Any]]:
        """
        Recupera el expediente y el texto completo de una sentencia por su id_documento.
        """
        url = f"{GET_SENTENCIA_URL}{id_documento}"
        try:
            res = self.session.get(url, timeout=self.timeout)
            if res.status_code == 200:
                doc = res.json()
                if isinstance(doc, dict) and "texto" in doc:
                    doc["texto_limpio"] = self.clean_legal_html(doc.get("texto", ""))
                    doc["cita_oficial"] = self.format_citation(doc)
                    return doc
        except Exception as e:
            print(f"Error al obtener sentencia {id_documento}: {e}")
        return None

    def get_referencias(self, id_documento: int) -> List[Dict[str, Any]]:
        """
        Obtiene normas y antecedentes citados en el documento judicial.
        """
        url = f"{GET_REFERENCIAS_URL}{id_documento}"
        try:
            res = self.session.get(url, timeout=self.timeout)
            if res.status_code == 200:
                data = res.json()
                return data.get("response", []) if isinstance(data, dict) else []
        except Exception:
            pass
        return []

    @staticmethod
    def clean_legal_html(raw_html: str) -> str:
        """
        Convierte el HTML judicial con estilos en texto jurídico legible y estructurado.
        """
        if not raw_html:
            return ""

        # Decodificar entidades HTML (&oacute;, &nbsp;, etc.)
        text = html.unescape(raw_html)

        # Reemplazar saltos de línea y párrafos
        text = re.sub(r'</?(?:p|div|br)[^>]*>', '\n', text, flags=re.I)
        
        # Eliminar cualquier otra etiqueta HTML restante
        text = re.sub(r'<[^>]+>', '', text)
        
        # Normalizar espacios en blanco repetitivos
        lines = [line.strip() for line in text.split('\n')]
        clean_lines = []
        consecutive_empty = 0
        for l in lines:
            if not l:
                consecutive_empty += 1
                if consecutive_empty <= 1:
                    clean_lines.append("")
            else:
                consecutive_empty = 0
                clean_lines.append(l)

        return '\n'.join(clean_lines).strip()

    @staticmethod
    def format_citation(doc: Dict[str, Any]) -> str:
        """
        Genera la cita jurisprudencial formal para incorporar en escritos judiciales.
        Ej: "Cám. Civ. y Com. Jujuy, Sala I, Expte. C-12345/2023, '...', 15/05/2024"
        """
        organo = doc.get("organo") or "Poder Judicial de Jujuy"
        serie = doc.get("serie") or ""
        num = doc.get("numero_expediente") or ""
        anio = doc.get("anio") or ""
        
        expte_str = ""
        if num:
            expte_str = f"Expte. N° {serie + '-' if serie else ''}{num}/{anio}"

        fecha = doc.get("fecha", "")
        fecha_str = ""
        if fecha:
            # Formato YYYY-MM-DD
            fecha_str = fecha[:10]
            try:
                parts = fecha_str.split("-")
                if len(parts) == 3:
                    fecha_str = f"{parts[2]}/{parts[1]}/{parts[0]}"
            except Exception:
                pass

        parts = [p for p in [organo, expte_str, f"Fecha: {fecha_str}" if fecha_str else ""] if p]
        return ", ".join(parts)

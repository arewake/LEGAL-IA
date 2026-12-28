import io
import re
import json
import html
import requests
from typing import Dict, List, Optional, Any
from config import (
    SAIJ_BASE_URL,
    SAIJ_SEARCH_URL,
    SAIJ_DOCUMENT_URL,
    SAIJ_DOWNLOAD_URL,
    DEFAULT_HEADERS,
)


class BaseSAIJClient:
    """
    Cliente base para el Sistema Argentino de Información Jurídica (SAIJ)
    del Ministerio de Justicia de la Nación.
    Provee búsqueda Lucene sobre facetas oficiales y recuperación de textos completos
    (fallos PDF, sumarios, legislación nacional y artículos de doctrina).
    """

    def __init__(self, timeout: int = 18):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": DEFAULT_HEADERS["User-Agent"],
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": DEFAULT_HEADERS["Accept-Language"],
            "Referer": f"{SAIJ_BASE_URL}/buscador/jurisprudencia",
            "Origin": SAIJ_BASE_URL,
            "X-Requested-With": "XMLHttpRequest",
        })
        self._warmed_up = False

    def _warmup_session(self):
        """Visita la portada de SAIJ una vez por sesión para obtener cookies de sesión estándar."""
        if self._warmed_up:
            return
        self._warmed_up = True
        try:
            self.session.get(
                f"{SAIJ_BASE_URL}/",
                headers={"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"},
                timeout=10,
            )
        except Exception:
            pass

    @staticmethod
    def _sanitize_tokens(raw: str) -> List[str]:
        """Limpia caracteres especiales de Lucene para evitar errores HTTP 500 en SAIJ."""
        if not raw:
            return []
        cleaned = re.sub(r'[+\-&|!(){}\[\]^"~*?:\\/]+', " ", str(raw))
        return [tok.strip() for tok in cleaned.split() if len(tok.strip()) >= 2]

    @staticmethod
    def _build_field_clause(tokens: List[str], field: str, filtro_palabras: int = 1) -> str:
        """Construye cláusula Lucene AND (+campo:t) u OR (campo:t)."""
        if not tokens:
            return ""
        prefix = "+" if filtro_palabras == 1 else ""
        return " ".join(f"{prefix}{field}:{tok}" for tok in tokens)

    @staticmethod
    def _clean_saij_markup(raw_text: str) -> str:
        """Convierte etiquetas internas de SAIJ ([[p]], [[/p]], etc.) y HTML a texto limpio."""
        if not raw_text:
            return ""
        text = html.unescape(str(raw_text))
        text = re.sub(r"\[\[/?p[^\]]*\]\]", "\n", text, flags=re.I)
        text = re.sub(r"\[\[/?br[^\]]*\]\]", "\n", text, flags=re.I)
        text = re.sub(r"\[\[[^\]]+\]\]", "", text)
        text = re.sub(r"</?(?:p|div|br|li|tr)[^>]*>", "\n", text, flags=re.I)
        text = re.sub(r"<[^>]+>", "", text)

        lines = [line.strip() for line in text.split("\n")]
        clean_lines: List[str] = []
        empty_count = 0
        for line in lines:
            if not line:
                empty_count += 1
                if empty_count <= 1:
                    clean_lines.append("")
            else:
                empty_count = 0
                clean_lines.append(line)
        return "\n".join(clean_lines).strip()

    @staticmethod
    def _parse_descriptores(content: Dict[str, Any]) -> List[str]:
        """Extrae descriptores temáticos (tesauros) de un documento SAIJ."""
        desc_raw = content.get("descriptores")
        if not desc_raw or desc_raw == "no procesado":
            return []
        if isinstance(desc_raw, dict):
            items = desc_raw.get("descriptor", [])
            if isinstance(items, dict):
                items = [items]
            out: List[str] = []
            for item in items:
                if isinstance(item, dict):
                    elegido = item.get("elegido", {})
                    term = elegido.get("termino") if isinstance(elegido, dict) else None
                    if term and term not in out:
                        out.append(str(term))
            return out
        if isinstance(desc_raw, list):
            return [str(x) for x in desc_raw if x]
        return []

    @staticmethod
    def _extract_label(val: Any, fallback: str = "") -> str:
        """Extrae texto legible cuando SAIJ devuelve dicts o listas (ej. autor, tipo-norma, organismo)."""
        if not val:
            return fallback
        if isinstance(val, str):
            return val.strip() or fallback
        if isinstance(val, list):
            parts = [BaseSAIJClient._extract_label(v) for v in val]
            joined = ", ".join(p for p in parts if p)
            return joined or fallback
        if isinstance(val, dict):
            for key in ("Texto", "texto", "autor", "descripcion", "organismo", "nombre", "titulo", "editorial"):
                if val.get(key):
                    return BaseSAIJClient._extract_label(val[key], fallback)
            # Último recurso: tomar el primer string que no parezca código corto
            str_vals = [str(v).strip() for v in val.values() if isinstance(v, str) and len(str(v).strip()) > 2]
            if str_vals:
                return max(str_vals, key=len)
        return str(val).strip() or fallback

    @staticmethod
    def _format_fecha_display(fecha: str) -> str:
        if not fecha:
            return ""
        f = str(fecha)[:10]
        parts = f.split("-")
        if len(parts) == 3:
            return f"{parts[2]}/{parts[1]}/{parts[0]}"
        return f

    @staticmethod
    def _build_official_url(meta: Dict[str, Any]) -> str:
        uuid = meta.get("uuid", "")
        furl = meta.get("friendly-url") or {}
        desc = furl.get("description", "") if isinstance(furl, dict) else ""
        if desc and uuid:
            return f"{SAIJ_BASE_URL}/{desc}-{uuid}/123456789-0abc-defg-{uuid.split('-')[-1]}"
        return SAIJ_BASE_URL

    def _search_raw(
        self,
        query: str,
        facet: str = "Total",
        offset: int = 0,
        limit: int = 15,
    ) -> Dict[str, Any]:
        """Ejecuta una consulta GET contra el buscador JSON oficial de SAIJ."""
        if not query or not query.strip():
            return {"total": 0, "items": []}

        self._warmup_session()
        params = {
            "r": query.strip(),
            "o": offset,
            "p": limit,
            "f": facet,
            "s": "",
            "v": "col",
        }
        try:
            res = self.session.get(SAIJ_SEARCH_URL, params=params, timeout=self.timeout)
            if res.status_code == 403:
                return {
                    "total": 0,
                    "items": [],
                    "error": (
                        "SAIJ rechazó la conexión (HTTP 403) desde la IP del servidor en la nube. "
                        "El portal saij.gob.ar suele restringir accesos desde servidores de EE. UU. (Streamlit Cloud); "
                        "para uso en producción con CSJN/SAIJ se requiere alojar el servidor en Argentina/Sudamérica o usar la app local."
                    ),
                }
            if res.status_code != 200:
                return {"total": 0, "items": [], "error": f"SAIJ HTTP {res.status_code}"}
            data = res.json()
            if data.get("success") is False:
                return {"total": 0, "items": [], "error": data.get("errors", "Error SAIJ")}
            sr = data.get("searchResults", {})
            return {
                "total": int(sr.get("totalSearchResults") or 0),
                "raw_docs": sr.get("documentResultList") or [],
            }
        except Exception as e:
            return {"total": 0, "items": [], "error": str(e)}

    def _normalize_search_doc(self, raw_doc: Dict[str, Any], fuente_override: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Convierte un elemento de documentResultList de SAIJ al esquema unificado de LEGAL IA."""
        try:
            abstract_str = raw_doc.get("documentAbstract", "")
            parsed = json.loads(abstract_str) if isinstance(abstract_str, str) else abstract_str
            doc = parsed.get("document", {})
        except Exception:
            return None

        meta = doc.get("metadata", {})
        content = doc.get("content", {})
        uuid = meta.get("uuid") or raw_doc.get("uuid", "")
        if not uuid:
            return None

        ctype = (meta.get("document-content-type") or "").lower()
        fecha = str(content.get("fecha") or content.get("fecha-publicacion") or "")[:10]
        tesauros = self._parse_descriptores(content)

        if ctype == "jurisprudencia":
            tribunal = str(content.get("tribunal") or "Jurisprudencia Nacional")
            es_csjn = "corte suprema de justicia de la nacion" in tribunal.lower() or content.get("tipo-tribunal") == "CS"
            fuente_id = fuente_override or ("csjn" if es_csjn else "saij")
            fuente_badge = "CSJN (Fallo)" if es_csjn else "SAIJ Jurisp."
            num_fallo = content.get("numero-fallo") or content.get("id-infojus") or ""
            expediente = f"Fallo {num_fallo}" if num_fallo else "Fallo SAIJ"
            organo = tribunal
            titulo = str(content.get("actor") or content.get("caratula") or "Sentencia Judicial")
        elif ctype == "sumario":
            fuente_trib = str(content.get("fuente") or "").replace("OFICIAL - ", "").strip()
            if not fuente_trib or fuente_trib.upper() == "OFICIAL":
                jur = self._extract_label(content.get("jurisdiccion"), "")
                fuente_trib = f"Jurisprudencia {jur}".strip() if jur else "SAIJ Jurisprudencia"
            es_csjn = content.get("tipo-tribunal") == "CS" or "corte suprema de justicia de la nacion" in str(content.get("fuente") or "").lower()
            fuente_id = fuente_override or ("csjn" if es_csjn else "saij")
            fuente_badge = "CSJN (Sumario)" if es_csjn else "SAIJ Sumario"
            num_sum = content.get("numero-sumario") or ""
            expediente = f"Sumario {num_sum}" if num_sum else "Sumario SAIJ"
            organo = "Corte Suprema de Justicia de la Nación" if es_csjn else fuente_trib
            titulo = str(content.get("titulo") or content.get("caratula") or self._clean_saij_markup(content.get("texto", ""))[:120])
        elif ctype == "legislacion":
            fuente_id = fuente_override or "saij"
            fuente_badge = "SAIJ Normativa"
            tipo_norma = self._extract_label(content.get("tipo-norma"), "Norma").title()
            numero = self._extract_label(content.get("numero"), "")
            expediente = f"{tipo_norma} {numero}".strip()
            organo = self._extract_label(content.get("organismo-emisor"), "Legislación Nacional / Provincial")
            titulo = self._extract_label(content.get("asunto") or content.get("standard-normativo"), expediente)
            if not tesauros and content.get("estado"):
                tesauros = [f"Estado: {self._extract_label(content.get('estado'))}"]
        elif ctype == "doctrina":
            fuente_id = fuente_override or "saij"
            fuente_badge = "SAIJ Doctrina"
            num_doc = self._extract_label(content.get("numero-doctrina"), "")
            expediente = f"Doctrina {num_doc}".strip()
            organo = self._extract_label(content.get("autor-doctrina") or content.get("editorial"), "Autor Jurídico")
            titulo = self._extract_label(content.get("titulo-doctrina"), "Artículo de Doctrina")
        else:
            fuente_id = fuente_override or "saij"
            fuente_badge = f"SAIJ ({ctype or 'Doc'})"
            expediente = self._extract_label(content.get("id-infojus"), uuid[:12])
            organo = self._extract_label(content.get("organismo-emisor") or content.get("tribunal"), "SAIJ")
            titulo = self._extract_label(content.get("titulo") or content.get("asunto"), expediente)

        if not tesauros and titulo:
            tesauros = [titulo[:140]]

        return {
            "fuente_id": fuente_id,
            "fuente_badge": fuente_badge,
            "id_documento": uuid,
            "expediente": expediente,
            "organo": organo,
            "titulo_breve": titulo,
            "fecha": fecha,
            "tesauros": tesauros,
            "url_oficial": self._build_official_url(meta),
            "raw": content,
        }

    def _extract_pdf_text(self, pdf_uuid: str, max_pages: int = 35) -> str:
        """Descarga un PDF oficial de SAIJ y extrae su texto usando pypdf."""
        if not pdf_uuid:
            return ""
        try:
            from pypdf import PdfReader
            res = self.session.get(
                SAIJ_DOWNLOAD_URL,
                params={"guid": pdf_uuid},
                timeout=max(self.timeout, 25),
            )
            if res.status_code != 200 or not res.content.startswith(b"%PDF"):
                return ""
            reader = PdfReader(io.BytesIO(res.content))
            pages_text: List[str] = []
            for page in reader.pages[:max_pages]:
                txt = page.extract_text() or ""
                if txt.strip():
                    pages_text.append(txt.strip())
            full_text = "\n\n".join(pages_text)
            if len(reader.pages) > max_pages:
                full_text += f"\n\n[... Documento completo de {len(reader.pages)} páginas; se muestran las primeras {max_pages} para análisis ...]"
            return full_text.strip()
        except Exception as e:
            print(f"Error extrayendo PDF SAIJ {pdf_uuid}: {e}")
            return ""

    def _fetch_related_sumarios(self, codes: List[str], limit: int = 5) -> str:
        """Recupera el texto de los sumarios doctrinales vinculados a un fallo."""
        if not codes:
            return ""
        bloques: List[str] = []
        for code in codes[:limit]:
            res = self._search_raw(f"+numero-sumario:{code}", facet="Total", limit=1)
            docs = res.get("raw_docs") or []
            if not docs:
                continue
            try:
                d = json.loads(docs[0]["documentAbstract"])["document"]
                c = d.get("content", {})
                tit = c.get("titulo", "")
                txt = self._clean_saij_markup(c.get("texto", ""))
                if txt:
                    bloques.append(f"• [{code}] {tit}\n{txt}")
            except Exception:
                continue
        return "\n\n".join(bloques)

    def get_documento(self, uuid: str, fuente_id: str = "saij") -> Optional[Dict[str, Any]]:
        """
        Recupera el documento completo desde SAIJ (`view-document?guid=...`),
        incluyendo extracción de texto PDF para fallos CSJN/federales o articulado completo de leyes.
        """
        try:
            res = self.session.get(
                SAIJ_DOCUMENT_URL,
                params={"guid": uuid},
                timeout=self.timeout,
            )
            if res.status_code != 200:
                return None
            payload = res.json()
            raw_data = payload.get("data")
            if not raw_data:
                return None
            doc = json.loads(raw_data).get("document", {})
        except Exception as e:
            print(f"Error recuperando documento SAIJ {uuid}: {e}")
            return None

        meta = doc.get("metadata", {})
        content = doc.get("content", {})
        ctype = (meta.get("document-content-type") or "").lower()
        fecha = str(content.get("fecha") or content.get("fecha-publicacion") or "")[:10]
        fecha_fmt = self._format_fecha_display(fecha)
        tesauros = self._parse_descriptores(content)

        partes_texto: List[str] = []
        organo = "SAIJ"
        serie = ""
        numero_exp = ""
        anio = fecha[:4] if len(fecha) >= 4 else ""
        cita_oficial = ""
        fuente_badge = "SAIJ"

        if ctype == "jurisprudencia":
            organo = str(content.get("tribunal") or "Tribunal Nacional")
            actor = str(content.get("actor") or content.get("caratula") or "Fallo Judicial")
            magistrados = str(content.get("magistrados") or "")
            num_fallo = str(content.get("numero-fallo") or content.get("id-infojus") or "")
            es_csjn = "corte suprema de justicia de la nacion" in organo.lower() or content.get("tipo-tribunal") == "CS"
            fuente_badge = "CSJN (Fallo)" if es_csjn else "SAIJ Jurisp."
            serie = "CSJN" if es_csjn else "SAIJ"
            numero_exp = num_fallo or uuid[:8]
            cita_oficial = f"{organo}, \"{actor}\"" + (f", Fecha: {fecha_fmt}" if fecha_fmt else "") + (f" (SAIJ {num_fallo})" if num_fallo else "")

            partes_texto.append(f"TRIBUNAL: {organo}")
            partes_texto.append(f"CARÁTULA: {actor}")
            if fecha_fmt:
                partes_texto.append(f"FECHA: {fecha_fmt}")
            if magistrados:
                partes_texto.append(f"MAGISTRADOS: {magistrados}")

            # Sumarios oficiales vinculados
            sum_rel = content.get("sumarios-relacionados", {})
            codigos = sum_rel.get("sumario-relacionado", []) if isinstance(sum_rel, dict) else []
            if isinstance(codigos, str):
                codigos = [codigos]
            if codigos:
                sum_txt = self._fetch_related_sumarios(codigos, limit=5)
                if sum_txt:
                    partes_texto.append("\n=== SUMARIOS OFICIALES DEL FALLO ===\n" + sum_txt)

            # Texto íntegro del PDF
            texto_doc = content.get("texto-doc")
            pdf_uuid = ""
            if isinstance(texto_doc, dict):
                pdf_uuid = texto_doc.get("uuid", "")
            elif isinstance(texto_doc, list) and texto_doc and isinstance(texto_doc[0], dict):
                pdf_uuid = texto_doc[0].get("uuid", "")

            if pdf_uuid:
                pdf_txt = self._extract_pdf_text(pdf_uuid)
                if pdf_txt:
                    partes_texto.append("\n=== TEXTO ÍNTEGRO DE LA SENTENCIA ===\n" + pdf_txt)
                else:
                    partes_texto.append("\n[El archivo PDF completo está disponible para descarga directa en el enlace oficial de SAIJ.]")

        elif ctype == "sumario":
            fuente_raw = str(content.get("fuente") or "")
            fuente_trib = fuente_raw.replace("OFICIAL - ", "").strip()
            if not fuente_trib or fuente_trib.upper() == "OFICIAL":
                jur = self._extract_label(content.get("jurisdiccion"), "")
                fuente_trib = f"Jurisprudencia {jur}".strip() if jur else "SAIJ Jurisprudencia"
            es_csjn = content.get("tipo-tribunal") == "CS" or "corte suprema" in fuente_raw.lower()
            fuente_badge = "CSJN (Sumario)" if es_csjn else "SAIJ Sumario"
            organo = "Corte Suprema de Justicia de la Nación" if es_csjn else fuente_trib
            caratula = str(content.get("caratula") or "")
            num_sum = str(content.get("numero-sumario") or "")
            titulo = str(content.get("titulo") or "")
            serie = "Sumario"
            numero_exp = num_sum or uuid[:8]
            cita_oficial = f"{organo}, \"{caratula or titulo}\"" + (f", Fecha: {fecha_fmt}" if fecha_fmt else "") + (f" (Sumario SAIJ {num_sum})" if num_sum else "")

            partes_texto.append(f"TRIBUNAL / FUENTE: {organo}")
            if caratula:
                partes_texto.append(f"CARÁTULA: {caratula}")
            if fecha_fmt:
                partes_texto.append(f"FECHA: {fecha_fmt}")
            if content.get("sumario"):
                partes_texto.append("VOCES: " + self._clean_saij_markup(content.get("sumario", "")))
            if content.get("texto"):
                partes_texto.append("\n=== DOCTRINA DEL SUMARIO ===\n" + self._clean_saij_markup(content.get("texto", "")))

        elif ctype == "legislacion":
            fuente_badge = "SAIJ Normativa"
            tipo_norma = self._extract_label(content.get("tipo-norma"), "Norma").title()
            numero = self._extract_label(content.get("numero"), "")
            estado = self._extract_label(content.get("estado"), "")
            organo = self._extract_label(content.get("organismo-emisor"), "Poder Legislativo / Ejecutivo")
            asunto = self._extract_label(content.get("asunto"), "")
            serie = tipo_norma
            numero_exp = numero
            cita_oficial = f"{tipo_norma} N° {numero}" + (f" ({fecha_fmt})" if fecha_fmt else "") + f" - {organo}"

            partes_texto.append(f"NORMA: {tipo_norma} N° {numero}")
            partes_texto.append(f"ORGANISMO EMISOR: {organo}")
            if fecha_fmt:
                partes_texto.append(f"FECHA: {fecha_fmt}")
            if estado:
                partes_texto.append(f"ESTADO: {estado}")
            if asunto:
                partes_texto.append(f"\nSÍNTESIS / ASUNTO:\n{asunto}")

            if content.get("visto"):
                partes_texto.append("\nVISTO:\n" + self._clean_saij_markup(self._extract_label(content["visto"])))
            if content.get("considerando"):
                partes_texto.append("\nCONSIDERANDO:\n" + self._clean_saij_markup(self._extract_label(content["considerando"])))

            articulos = content.get("articulo")
            if articulos:
                if isinstance(articulos, dict):
                    articulos = articulos.get("articulo", [articulos])
                if isinstance(articulos, list):
                    partes_texto.append("\n=== ARTICULADO ===")
                    for idx, art in enumerate(articulos[:150], 1):
                        if isinstance(art, dict):
                            nro = art.get("numero-articulo") or idx
                            txt_art = self._clean_saij_markup(self._extract_label(art.get("texto") or art.get("contenido") or ""))
                            if txt_art:
                                partes_texto.append(f"Art. {nro}: {txt_art}")
                        else:
                            txt_art = self._clean_saij_markup(str(art))
                            if txt_art:
                                partes_texto.append(txt_art)

        elif ctype == "doctrina":
            fuente_badge = "SAIJ Doctrina"
            titulo_doc = self._extract_label(content.get("titulo-doctrina"), "Artículo de Doctrina")
            organo = self._extract_label(content.get("autor-doctrina"), "Autor Jurídico")
            publicacion = self._extract_label(content.get("publicacion") or content.get("editorial"), "SAIJ")
            serie = "Doctrina"
            numero_exp = self._extract_label(content.get("numero-doctrina"), uuid[:8])
            cita_oficial = f"{organo}, \"{titulo_doc}\", {publicacion}" + (f" ({fecha_fmt})" if fecha_fmt else "")

            partes_texto.append(f"TÍTULO: {titulo_doc}")
            partes_texto.append(f"AUTOR: {organo}")
            partes_texto.append(f"PUBLICACIÓN: {publicacion}")
            if fecha_fmt:
                partes_texto.append(f"FECHA: {fecha_fmt}")
            if content.get("sumario"):
                partes_texto.append("\n=== SUMARIO ===\n" + self._clean_saij_markup(str(content["sumario"])))
            if content.get("texto"):
                partes_texto.append("\n=== TEXTO DOCTRINAL ===\n" + self._clean_saij_markup(str(content["texto"])))

        else:
            cita_oficial = f"SAIJ ({ctype}) - {uuid}"
            partes_texto.append(self._clean_saij_markup(json.dumps(content, ensure_ascii=False, indent=2)))

        texto_limpio = "\n".join(partes_texto).strip()
        if not texto_limpio:
            texto_limpio = "Sin texto disponible en el registro."

        return {
            "id_documento": uuid,
            "fuente_id": fuente_id,
            "fuente_badge": fuente_badge,
            "organo": organo,
            "fecha": fecha,
            "serie": serie,
            "numero_expediente": numero_exp,
            "anio": anio,
            "tesauros": tesauros,
            "texto_limpio": texto_limpio,
            "cita_oficial": cita_oficial,
            "url_oficial": self._build_official_url(meta),
        }


class CSJNClient(BaseSAIJClient):
    """
    Conector especializado en la Corte Suprema de Justicia de la Nación (CSJN),
    accediendo a fallos completos (PDF) y sumarios oficiales federales vía SAIJ.
    """

    def search(
        self,
        keywords: Optional[List[str]] = None,
        filtro_palabras: int = 1,
        texto: Optional[str] = None,
        anio: Optional[int] = None,
        numero_expediente: Optional[str] = None,
        limit: int = 15,
    ) -> Dict[str, Any]:
        terms: List[str] = []
        if keywords:
            for k in keywords:
                terms.extend(self._sanitize_tokens(k))
        if texto:
            terms.extend(self._sanitize_tokens(texto))
        if numero_expediente:
            terms.extend(self._sanitize_tokens(numero_expediente))

        if not terms:
            # Consulta general reciente de CSJN si no ingresaron palabras pero sí año/expediente
            terms = ["recurso"]

        items: List[Dict[str, Any]] = []
        seen_uuids = set()
        total_acum = 0
        errores: List[str] = []

        # 1) Fallos directos de Corte Suprema de Justicia de la Nación
        titulo_clause = self._build_field_clause(terms, "titulo", filtro_palabras)
        q_fallos = f"+tribunal:CORTE +tribunal:NACION ({titulo_clause})" if filtro_palabras == 2 else f"+tribunal:CORTE +tribunal:NACION {titulo_clause}"
        res_fallos = self._search_raw(
            q_fallos,
            facet="Total|Tipo de Documento/Jurisprudencia",
            limit=limit,
        )
        if res_fallos.get("error"):
            errores.append(res_fallos["error"])
        total_acum += res_fallos.get("total", 0)
        for rd in res_fallos.get("raw_docs", []):
            norm = self._normalize_search_doc(rd, fuente_override="csjn")
            if norm and norm["id_documento"] not in seen_uuids:
                if anio and norm["fecha"] and not norm["fecha"].startswith(str(anio)):
                    continue
                seen_uuids.add(norm["id_documento"])
                items.append(norm)

        # 2) Sumarios oficiales de Jurisdicción Federal / CSJN (permite búsqueda en texto completo doctrinal)
        texto_clause = self._build_field_clause(terms, "texto", filtro_palabras)
        res_sumarios = self._search_raw(
            texto_clause,
            facet="Total|Tipo de Documento/Jurisprudencia|Jurisdicción/Federal",
            limit=limit,
        )
        if res_sumarios.get("error"):
            errores.append(res_sumarios["error"])
        total_acum += res_sumarios.get("total", 0)
        for rd in res_sumarios.get("raw_docs", []):
            norm = self._normalize_search_doc(rd, fuente_override="csjn")
            if norm and norm["id_documento"] not in seen_uuids:
                if anio and norm["fecha"] and not norm["fecha"].startswith(str(anio)):
                    continue
                seen_uuids.add(norm["id_documento"])
                items.append(norm)

        result: Dict[str, Any] = {"total": total_acum, "items": items[:limit]}
        if errores and not items:
            result["error"] = " | ".join(errores)
        return result


class SAIJClient(BaseSAIJClient):
    """
    Conector para el Sistema Argentino de Información Jurídica (SAIJ):
    Doctrina jurídica, Legislación/Normativa nacional y Jurisprudencia nacional/federal.
    """

    FACET_MAP = {
        "Todos (Normativa, Doctrina y Fallos)": "Total",
        "Legislación / Normativa Nacional": "Total|Tipo de Documento/Legislación",
        "Doctrina Jurídica": "Total|Tipo de Documento/Doctrina",
        "Jurisprudencia Nacional": "Total|Tipo de Documento/Jurisprudencia",
    }

    def search(
        self,
        keywords: Optional[List[str]] = None,
        filtro_palabras: int = 1,
        texto: Optional[str] = None,
        tipo_contenido: str = "Todos (Normativa, Doctrina y Fallos)",
        anio: Optional[int] = None,
        limit: int = 15,
    ) -> Dict[str, Any]:
        terms: List[str] = []
        if keywords:
            for k in keywords:
                terms.extend(self._sanitize_tokens(k))
        if texto:
            terms.extend(self._sanitize_tokens(texto))

        if not terms:
            return {"total": 0, "items": []}

        facet = self.FACET_MAP.get(tipo_contenido, "Total")
        items: List[Dict[str, Any]] = []
        seen_uuids = set()

        # Consultar por texto y por título para cubrir leyes, doctrina y fallos
        clause_texto = self._build_field_clause(terms, "texto", filtro_palabras)
        clause_titulo = self._build_field_clause(terms, "titulo", filtro_palabras)

        res_txt = self._search_raw(clause_texto, facet=facet, limit=limit)
        res_tit = self._search_raw(clause_titulo, facet=facet, limit=max(5, limit // 2))

        total_hits = max(res_txt.get("total", 0), res_tit.get("total", 0))

        for rd in (res_tit.get("raw_docs", []) + res_txt.get("raw_docs", [])):
            norm = self._normalize_search_doc(rd, fuente_override="saij")
            if norm and norm["id_documento"] not in seen_uuids:
                if anio and norm["fecha"] and not norm["fecha"].startswith(str(anio)):
                    continue
                seen_uuids.add(norm["id_documento"])
                items.append(norm)

        result: Dict[str, Any] = {"total": total_hits, "items": items[:limit]}
        if res_txt.get("error") and res_tit.get("error") and not items:
            result["error"] = res_txt["error"]
        return result

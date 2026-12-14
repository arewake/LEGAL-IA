import os
import time
from typing import Dict, Any, List, Optional
from config import GEMINI_API_KEY, DEFAULT_GEMINI_MODEL

# Orden de respaldo automático si el modelo principal está saturado (503/504) o no disponible (404)
MODELOS_RESPALDO = [
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.5-flash",
    "gemini-flash-latest",
]

class LegalAIAssistant:
    """
    Asistente de Inteligencia Artificial especializado en Derecho argentino y análisis de jurisprudencia.
    Utiliza Google Gemini con amplia ventana de contexto para analizar sentencias íntegras.
    """
    def __init__(self, api_key: Optional[str] = None, model_name: str = DEFAULT_GEMINI_MODEL):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or GEMINI_API_KEY
        self.model_name = model_name
        self.client = None
        self._init_client()

    def _init_client(self):
        if self.api_key and self.api_key.strip():
            try:
                from google import genai
                # Timeout de 25s por intento para evitar esperas eternas si un modelo está saturado
                self.client = genai.Client(
                    api_key=self.api_key.strip(),
                    http_options={"timeout": 25000},
                )
            except Exception as e:
                print(f"Error inicializando Google GenAI Client: {e}")
                self.client = None

    def is_configured(self) -> bool:
        return self.client is not None

    def set_api_key(self, api_key: str):
        self.api_key = api_key.strip()
        self._init_client()

    def _call_gemini(self, system_instruction: str, prompt: str) -> str:
        if not self.is_configured():
            return (
                "⚠️ **API Key no configurada.**\n\n"
                "Para activar el Asistente de IA Legal:\n"
                "1. Ingresa tu **API Key de Google Gemini** en la barra lateral izquierda.\n"
                "2. Puedes obtenerla gratis en [Google AI Studio](https://aistudio.google.com/app/apikey) con tu cuenta de Google."
            )

        # Construir lista ordenada: primero el modelo elegido, luego respaldos sin duplicar
        candidatos = [self.model_name] + [m for m in MODELOS_RESPALDO if m != self.model_name]
        ultimo_error = ""

        for modelo in candidatos:
            # Hasta 2 intentos por modelo ante saturación temporal (503 / 429)
            for intento in range(2):
                try:
                    response = self.client.models.generate_content(
                        model=modelo,
                        contents=prompt,
                        config={
                            "system_instruction": system_instruction,
                            "temperature": 0.2, # Baja temperatura para máxima precisión jurídica y evitar alucinaciones
                        }
                    )
                    if response and response.text:
                        return response.text
                    ultimo_error = "Respuesta vacía del modelo."
                except Exception as e:
                    ultimo_error = str(e)
                    err_upper = ultimo_error.upper()
                    # Si el modelo no existe (404) o superó el tiempo límite (504), pasar directo al respaldo
                    if any(k in err_upper for k in ("404", "NOT_FOUND", "504", "DEADLINE_EXCEEDED")):
                        break
                    # Si es saturación temporal (503/429) y queda reintento en este modelo, esperar breve
                    if intento == 0 and any(k in err_upper for k in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")):
                        time.sleep(1.5)
                        continue
                    # Si falló también el segundo intento por saturación/cuota, probar siguiente modelo
                    if any(k in err_upper for k in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")):
                        break
                    # Otros errores (ej. API key inválida, permisos): no tiene sentido seguir probando modelos
                    return f"❌ **Error al consultar a Gemini**: {ultimo_error}"

        return (
            "❌ **Los servidores de Google Gemini están momentáneamente saturados (503).**\n\n"
            "Se reintentó automáticamente con los modelos de respaldo sin éxito. "
            "Por favor aguarda unos segundos y vuelve a intentarlo (esta consulta **no** se descontó de tu saldo).\n\n"
            f"*Detalle técnico:* `{ultimo_error[:300]}`"
        )

    def sintetizar_holding(self, doc: Dict[str, Any]) -> str:
        """
        Extrae el Holding (Ratio Decidendi), los hechos relevantes y la doctrina central del fallo.
        """
        texto = doc.get("texto_limpio", "")[:60000] # Permite sentencias muy extensas
        cita = doc.get("cita_oficial", "Sentencia judicial")
        tesauros = doc.get("tesauros", "")

        system_instruction = (
            "Eres un analista de jurisprudencia y doctrina procesal argentina de alto nivel para estudios jurídicos. "
            "Tu tarea es analizar la sentencia judicial provista y sintetizarla de manera concisa, rigurosa y estructurada, "
            "haciendo énfasis en la doctrina aplicable y la solución del caso."
        )

        prompt = f"""
Analiza la siguiente sentencia del Poder Judicial:

**Precedente**: {cita}
**Materias/Voces**: {tesauros}

--- TEXTO DE LA SENTENCIA ---
{texto}
-----------------------------

Genera un informe con la siguiente estructura profesional:

### 1. 📌 Objeto del Litigio y Hechos Relevantes
(En 1 o 2 párrafos concisos, qué se demandó y qué hechos se tuvieron por acreditados).

### 2. ⚖️ Doctrina Jurídica y Holding (Ratio Decidendi)
(El principio de derecho fundamental que sienta o reafirma este fallo. Debe ser la regla jurídica abstracta que los jueces aplicaron para resolver).

### 3. 🏛️ Criterio y Fundamentos del Tribunal / Juez
(Los 3 o 4 argumentos jurídicos determinantes, normas citadas y valoración probatoria).

### 4. 🔨 Decisión Final (Parte Dispositiva)
(¿Hizo lugar a la demanda? ¿Rechazó? ¿Hizo lugar parcial? ¿Modificó montos o rubros? ¿Costas?).

### 5. 💡 Utilidad Práctica para el Estudio Jurídico
(¿Para qué tipo de litigios futuros sirve citar este precedente y qué ventaja otorga?).
"""
        return self._call_gemini(system_instruction, prompt)

    def analizar_postura_estratégica(
        self,
        doc: Dict[str, Any],
        caso_cliente: str,
        rol_cliente: str = "Parte Actora"
    ) -> str:
        """
        Analiza si el fallo beneficia o perjudica la postura del cliente del abogado en un caso particular.
        """
        texto = doc.get("texto_limpio", "")[:60000]
        cita = doc.get("cita_oficial", "Sentencia judicial")

        system_instruction = (
            "Eres un estratega judicial y litigante experto. Tu objetivo es asesorar al abogado defensor "
            "sobre cómo usar tácticamente este precedente jurisprudencial a favor de su cliente o cómo defenderse de él."
        )

        prompt = f"""
**Precedente bajo análisis**: {cita}
**Rol que defendemos**: {rol_cliente}
**Hechos y postura de nuestro caso**:
{caso_cliente}

--- SENTENCIA JUDICIAL ---
{texto}
-------------------------

Por favor proporciona un análisis estratégico:

1. **¿Este fallo favorece o perjudica nuestra postura?** (Calificación: Muy Favorable / Favorable / Neutro / Desfavorable, con justificación).
2. **Argumentos y puntos de contacto exactos**: ¿Qué similitudes fácticas y normativas tiene con nuestro caso que podemos explotar?
3. **Puntos débiles o diferencias (Distinguishing)**: Si la contraparte cita este fallo o si no nos favorece, ¿cómo podemos neutralizarlo demostrando que los hechos son distintos?
4. **Párrafo modelo para incorporar en el escrito**: Redacta una cláusula jurídica contundente citando formalmente este precedente para respaldar nuestra posición.
"""
        return self._call_gemini(system_instruction, prompt)

    def redactar_escrito_juridico(
        self,
        doc: Dict[str, Any],
        tipo_escrito: str,
        argumento_especifico: str
    ) -> str:
        """
        Redacta una sección procesal (Capítulo de Jurisprudencia / Fundamentos) lista para insertar en el escrito.
        """
        texto = doc.get("texto_limpio", "")[:40000]
        cita = doc.get("cita_oficial", "Sentencia judicial")

        system_instruction = (
            "Eres un redactor jurídico de excelencia para presentaciones en tribunales argentinos. "
            "Escribes con lenguaje técnico procesal impecable, estilo forense persuasivo y citas formales precisas."
        )

        prompt = f"""
Precedente judicial: {cita}
Tipo de pieza procesal a redactar: {tipo_escrito} (ej. Demanda, Contestación, Expresión de Agravios, Alegato)
Tesis o argumento a sostener: {argumento_especifico}

--- TEXTO DE LA SENTENCIA ---
{texto}
-----------------------------

Redacta el capítulo procesal:
"**IV. JURISPRUDENCIA APLICABLE - CRITERIO DEL TRIBUNAL**" (o título afín al escrito).

Requisitos indispensables:
- Formato forense argentino (estilo "autos y vistos", "al respecto la Excma. Sala ha sostenido...", etc.).
- Incluir la cita textual más contundente de la sentencia entrecomillada.
- Explicar por qué el juez o tribunal del caso actual debe aplicar el mismo criterio que en {cita}.
- Cita formal al pie o al cierre del acápite.
"""
        return self._call_gemini(system_instruction, prompt)

    def chat_con_sentencia(
        self,
        doc: Dict[str, Any],
        pregunta: str,
        historial: Optional[List[Dict[str, str]]] = None
    ) -> str:
        """
        Permite al abogado dialogar interactivamente sobre los detalles de la sentencia.
        """
        texto = doc.get("texto_limpio", "")[:60000]
        cita = doc.get("cita_oficial", "Sentencia judicial")

        system_instruction = (
            f"Eres un asistente jurídico interactivo para un abogado. Tienes a la vista la sentencia judicial: '{cita}'. "
            "Responde con precisión apoyándote exclusivamente en el texto y doctrina de este fallo. "
            "Si la sentencia no menciona algún detalle, indícalo claramente con honestidad procesal."
        )

        contexto_chat = f"SENTENCIA JUDICIAL ({cita}):\n{texto}\n\nPREGUNTA DEL ABOGADO: {pregunta}"
        return self._call_gemini(system_instruction, contexto_chat)

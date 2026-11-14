# ⚖️ LEGAL IA | Plataforma de Inteligencia Jurídica

Pipeline SaaS inteligente diseñado para abogados y estudios jurídicos que automatiza la búsqueda de jurisprudencia, el análisis de criterios judiciales y la redacción de argumentos y citas para demandas, contestaciones, recursos y alegatos.

Conectado en tiempo real a la base de más de **377.000 resoluciones** del Poder Judicial de la Provincia de Jujuy.

---

## 🚀 Módulos y Funcionalidades Principales

1. **Sistema de Membresías y Autenticación**:
   - Registro con 7 días de prueba gratuita (*Trial*) y 5 consultas con IA sin costo.
   - Control de vencimientos y auditoría de uso por usuario en base de datos local SQLite.
   - **Paywall Inteligente**: Restringe el acceso a las funciones avanzadas de IA cuando el período vence o se alcanza el límite, mostrando planes y botones de suscripción con Mercado Pago.
   - **Panel de Administración**: Métricas globales de clientes, altas, vencimientos y panel de renovación manual de días y planes.

2. **Buscador Especializado de Jurisprudencia**:
   - Conexión directa a la API REST oficial de `justiciajujuy.gov.ar`.
   - Filtro por palabras clave (operadores booleanos AND / OR).
   - Filtrado por Fuero (Laboral, Civil y Comercial, Familia, Penal, Contencioso Administrativo, S.T.J.).
   - Filtrado por Juzgado, Tribunal o Vocalía específica entre los 133 órganos mapeados.
   - Búsqueda por número de expediente, serie o año.

3. **Visor de Sentencias con Texto Íntegro**:
   - Recupera la resolución completa (Autos y Vistos, Considerandos, Resuelve).
   - Genera automáticamente la cita jurisprudencial oficial formateada según uso forense argentino.

4. **Copiloto Legal con IA (Google Gemini)**:
   - **Síntesis Doctrinal & Holding (*Ratio Decidendi*)**: extrae los hechos y el principio abstracto de derecho que sienta el fallo.
   - **Análisis Estratégico ("Mi Caso")**: analiza si el precedente favorece o perjudica la postura de tu cliente (Actor vs. Demandado) y cómo neutralizar posibles defensas (*distinguishing*).
   - **Redactor de Citas Procesales**: genera capítulos completos de jurisprudencia con citas textuales para incorporar en Demandas, Contestaciones, Apelaciones o Alegatos.
   - **Chat Interactivo con la Sentencia**: responde preguntas específicas sobre montos, tasas de interés, agravios admitidos o valoraciones probatorias del fallo.

---

## 🛠️ Cómo Iniciar la Aplicación

1. Abre tu terminal en la carpeta del proyecto (`c:\LEGAL_IA`).
2. Ejecuta:
   ```bash
   streamlit run app.py
   ```
3. Se abrirá automáticamente en tu navegador (`http://localhost:8501`).

---

## 👥 Cuentas de Prueba Preconfiguradas

Para probar rápidamente los distintos roles y estados del sistema, puedes usar los botones de acceso rápido en la pantalla de inicio o estas credenciales:

| Rol | Correo Electrónico | Contraseña | Estado / Permisos |
| :--- | :--- | :--- | :--- |
| **Abogado PRO** | `abogado@estudio.com.ar` | `pro123` | Membresía activa ilimitada (30 días) |
| **Abogado en Trial** | `trial@estudio.com.ar` | `trial123` | Prueba de cortesía (3 consultas restantes) |
| **Suscripción Vencida** | `vencido@estudio.com.ar` | `vencido123` | Ver el **Paywall** y pantalla de cobro |
| **Administrador** | `admin@legalia.com.ar` | `admin123` | Acceso a gestión de clientes y métricas |

---

## 🔑 Configuración de la IA (Google Gemini)

Para activar el análisis inteligente:
1. Con tu cuenta de Google, ingresa a [Google AI Studio](https://aistudio.google.com/app/apikey).
2. Haz clic en **"Create API key"** (es 100% gratuita y no requiere tarjeta).
3. Pega la clave en la barra lateral de la aplicación o guárdala en el archivo `.env`:
   ```env
   GEMINI_API_KEY=tu_clave_aqui
   ```

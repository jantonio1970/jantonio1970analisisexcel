import streamlit as st
# Bloque de Seguridad para Clave de Acceso
# -----------------------------------------------------------------------------------
# Esta sección valida una clave de acceso antes de ejecutar el resto de la app.

# 1. Intentamos leer la clave maestra (que usted definió en Streamlit Secrets)
try:
    # Se detiene si la clave maestra no está definida por el administrador
    ADMIN_KEY = st.secrets["ADMIN_ACCESS_KEY"] 
    GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
except KeyError:
    st.error("Error de configuración de seguridad. Contacte con el administrador.")
    st.stop()

# 2. Pedir al usuario que ingrese su clave de acceso
st.title("💡 Consultor JACP")
st.markdown("---")

access_key_input = st.text_input("🔑 Ingresa tu Clave de Acceso:", type="password")
st.markdown("---")

# 3. Verificar si la clave es correcta
if access_key_input != ADMIN_KEY:
    # Si el usuario ha ingresado algo, mostramos el mensaje de error
    if access_key_input: 
        st.error("❌ Acceso denegado. La clave es incorrecta. Contacta con Antonio para que te autorice.")

    # Detiene la aplicación, mostrando solo el campo de la clave
    st.stop() 

# Si la ejecución llega aquí, la clave es correcta y la app continúa.
# -----------------------------------------------------------------------------------

# A partir de aquí, el código original de la aplicación:

# -----------------------------------------------------------------------------------

# 4. Configuración de la API (DEBE MOVER ESTO AQUÍ)
# Ya leímos la clave de la sección Secrets, ahora inicializamos Gemini.
genai.configure(api_key=GEMINI_API_KEY)

# ... El resto del código de su app continúa abajo ...
import pandas as pd
import os
import google.generativeai as genai
from google.generativeai.types import HarmCategory, HarmBlockThreshold
import matplotlib.pyplot as plt
import seaborn as sns 

# --- Configuración de Streamlit y Caché ---

st.set_page_config(
    page_title="Consultor Excell de AC",
    layout="wide",
    initial_sidebar_state="auto"
)

@st.cache_data
def load_data(uploaded_file, sheet_name):
    """Carga y limpia los datos del archivo Excel."""
    try:
        df = pd.read_excel(uploaded_file, sheet_name=sheet_name, engine='openpyxl')
        df.columns = df.columns.str.strip()
        df = df.loc[:, ~df.columns.str.contains('^Unnamed')]
        df.dropna(how='all', inplace=True)
        return df
    except Exception as e:
        st.error(f"❌ Error al cargar los datos de la hoja '{sheet_name}': {e}")
        return pd.DataFrame()

@st.cache_data
def get_sheet_names(uploaded_file):
    """Obtiene los nombres de las hojas del archivo Excel."""
    try:
        excel_file = pd.ExcelFile(uploaded_file, engine='openpyxl')
        return excel_file.sheet_names
    except Exception:
        return []

# --- Lógica de Gemini (Ingeniería de Prompt) ---

def generate_pandas_code(df: pd.DataFrame, user_prompt: str) -> str:
    """
    Genera un prompt detallado para que Gemini escriba código Pandas.
    """
    
    # 1. Descripción del DataFrame
    columns = ", ".join([f"'{col}' ({dtype})" for col, dtype in df.dtypes.items()])
    df_info = f"El DataFrame se llama 'df', tiene {len(df)} filas y las siguientes columnas: {columns}. Muestra las 5 primeras filas:\n{df.head().to_markdown()}"
    
    # 2. Instrucciones para la IA
    system_prompt = f"""
    Eres un experto analista de datos. Tu tarea es responder a las preguntas del usuario generando el código de Python necesario para manipular y analizar un DataFrame de Pandas llamado 'df'.

    - **NO** incluyas ninguna explicación, introducción o conclusión en tu respuesta.
    - **SOLO** debes devolver un bloque de código Python.
    - El código debe usar el DataFrame llamado 'df'.
    - El resultado final del análisis (sea un valor, una Serie, o un DataFrame) DEBE SER ASIGNADO a una variable llamada **result_output**.
    - Si la consulta requiere un gráfico, genera código Python usando Matplotlib o Seaborn (asegúrate de incluir `plt.figure(figsize=(10, 6))` al inicio).

    {df_info}

    Ejemplo de pregunta: 'Calcula la suma de la columna Cantidad para pedidos mayores a 100'.
    Ejemplo de respuesta (código):
    ```python
    result_output = df[df['Cantidad'] > 100]['Cantidad'].sum()
    ```
    """
    
    # 3. Solicitud Específica del Usuario
    full_prompt = f"Consulta del usuario: {user_prompt}. El resultado debe ser asignado a la variable 'result_output'."
    
    # 4. Inicializar el cliente del modelo
    try:
        model = genai.GenerativeModel('gemini-2.5-flash')
    except Exception:
        return "ERROR_API_INIT: No se pudo inicializar el modelo. ¿Clave API correcta?"

    # 5. Llamada a la API 
    safety_settings = [
        {"category": HarmCategory.HARM_CATEGORY_HARASSMENT, "threshold": HarmBlockThreshold.BLOCK_NONE},
        {"category": HarmCategory.HARM_CATEGORY_HATE_SPEECH, "threshold": HarmBlockThreshold.BLOCK_NONE},
        {"category": HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, "threshold": HarmBlockThreshold.BLOCK_NONE},
        {"category": HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT, "threshold": HarmBlockThreshold.BLOCK_NONE},
    ]

    response = model.generate_content(
        contents=[system_prompt, full_prompt],
        safety_settings=safety_settings
    )
    
    # Extraer el código del bloque
    code = response.text.strip()
    if code.startswith('```python'):
        code = code.replace('```python', '').replace('```', '').strip()
    
    return code

def execute_pandas_code(df: pd.DataFrame, code: str):
    """
    Ejecuta el código de Pandas generado por Gemini de forma segura.
    """
    # Importaciones necesarias para el código de la IA
    exec_globals = {
        'df': df, 
        'pd': pd, 
        'st': st, 
        'plt': plt, 
        'sns': sns,
        # Inicializamos la variable que esperamos que la IA use
        'result_output': None 
    }
    
    try:
        # Ejecutar el código. Usamos exec
        exec(code, exec_globals)
        
        # --- Lógica para determinar el resultado ---
        
        # 1. Comprobar si se generó un gráfico 
        if plt.get_fignums():
            return plt.gcf()
            
        # 2. Intentamos obtener el resultado de la variable forzada
        if exec_globals['result_output'] is not None:
             return exec_globals['result_output']
        
        # Si no hay gráfico y la variable forzada es None, puede ser que el código no la asignó
        return None 
        
    except Exception as e:
        return f"ERROR_EJECUCIÓN: {e}\nEl código generado fue:\n{code}"


# --- Interfaz de Streamlit ---

st.title("🧠 Consultor Excel de AC")
st.markdown("Esta herramienta utiliza la **API oficial de Gemini** para generar y ejecutar código Pandas de forma estable, sin dependencias inestables.")
st.markdown("---")

# 1. CONFIGURACIÓN EN LA BARRA LATERAL
st.sidebar.header("1. 🔑 Configuración y Carga")

api_key = st.sidebar.text_input("Clave API de Gemini:", type="password")

uploaded_file = st.sidebar.file_uploader(
    "Sube tu archivo Excel:", 
    type=['xlsx', 'xlsm']
)

if uploaded_file is None or not api_key:
    st.info("⬆️ Por favor, sube tu archivo y proporciona tu clave API de Gemini en la barra lateral.")
    st.stop()

# 2. SELECCIÓN DE HOJA Y CARGA
sheet_names = get_sheet_names(uploaded_file)
selected_sheet = st.sidebar.selectbox("2. 📑 Selecciona la Hoja de Datos", sheet_names)

df = load_data(uploaded_file, selected_sheet)

if df.empty:
    st.warning("La hoja seleccionada está vacía o hubo un error de carga.")
    st.stop()

# Inicialización de Gemini
try:
    genai.configure(api_key=api_key)
    st.success(f"✅ Datos cargados ({len(df)} filas). El modelo Gemini está listo para la consulta.")
    st.dataframe(df.head(), width=1000) 
    st.markdown("---")

except Exception as e:
    st.error(f"❌ Error al inicializar la API de Gemini. Verifica tu clave API. Detalle: {e}")
    st.stop()


# 3. INTERFAZ DE CONSULTA
st.header("💬 Haz tu Pregunta a los Datos")
prompt = st.text_area("Tu Pregunta en Lenguaje Natural:", height=100)

if st.button("Analizar Datos con IA") and prompt:
    # 1. Generar el Código
    with st.spinner("🧠 Generando código Python con Gemini..."):
        pandas_code = generate_pandas_code(df, prompt)

    st.markdown("### 📝 Código Pandas Generado (Verificación):")
    st.code(pandas_code, language='python')

    if pandas_code.startswith("ERROR_"):
        st.error(pandas_code)
    else:
        # 2. Ejecutar el Código
        with st.spinner("🚀 Ejecutando el código Pandas..."):
            analysis_result = execute_pandas_code(df, pandas_code)
        
        st.markdown("### 💡 Resultado del Análisis:")
        
        # Muestra el resultado
        if isinstance(analysis_result, (pd.DataFrame, pd.Series)):
            st.dataframe(analysis_result, width=1000)
        elif isinstance(analysis_result, plt.Figure):
            st.pyplot(analysis_result)
        elif isinstance(analysis_result, str) and analysis_result.startswith('ERROR_EJECUCIÓN'):
            st.error(analysis_result)
        elif analysis_result is not None:
            # Si el resultado es un valor simple
            st.success(f"Resultado: **{analysis_result}**")
        else:
            # Si el resultado es None, pero el código se ejecutó (como en el ejemplo anterior)
            st.warning("La IA ejecutó el código, pero el resultado no fue capturado o es nulo. Verifique la sintaxis del código generado.")

st.markdown("---")

st.caption("Esta herramienta genera código de Python para responder a su pregunta. Verifique siempre el código generado.")



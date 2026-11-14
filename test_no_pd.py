# Test script without pandas
import streamlit as st

st.title("Test App Without Pandas")
st.write("If you see this, Streamlit works without pandas!")

rows = [
    {"ID": 532780, "Expediente": "D-29323/2019", "Tribunal": "Tribunal del Trabajo - Sala II", "Fecha": "19/10/2026"}
]

for r in rows:
    st.markdown(f"**[{r['Expediente']}]** - {r['Tribunal']} (*{r['Fecha']}*)")

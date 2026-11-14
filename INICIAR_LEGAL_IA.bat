@echo off
title LEGAL IA - Servidor
color 0A
echo.
echo  ============================================
echo    LEGAL IA - Plataforma Juridica con IA
echo  ============================================
echo.
echo  Iniciando servidor... Por favor espera.
echo  Cuando veas la URL, abre tu navegador en:
echo.
echo     http://localhost:8501
echo.
echo  IMPORTANTE: No cierres esta ventana mientras
echo  uses la aplicacion.
echo.
cd /d "c:\LEGAL_IA"
python -m streamlit run app.py --server.port 8501
pause

@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo ============================================
echo   MedHeldt - Atualizando catalogo.json
echo ============================================
echo.
python "%~dp0atualizar_catalogo.py"
set "EXITCODE=%ERRORLEVEL%"
echo.
if "%EXITCODE%"=="0" (
  echo [OK] Tudo certo! Pode fazer Commit e Push no GitHub Desktop.
) else (
  echo [ERRO] A atualizacao falhou ^(codigo %EXITCODE%^). Corrija o erro acima e tente novamente.
)
echo.
pause
exit /b %EXITCODE%

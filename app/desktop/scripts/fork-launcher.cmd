@echo off
rem Strata (this fork): starts the App Host (the same Node server the desktop shell starts) and opens its page
rem in the default browser.  The desktop app's window is the Tauri shell, which is built on Windows; this
rem launcher is the browser form of the same host: identical server, identical UI, identical settings.
setlocal
if "%STRATA_PORT%"=="" set "STRATA_PORT=8791"
set "STRATA_PACKAGED=1"
set "STRATA_CONTROL_DIR=%~dp0control"
start "Strata host" /MIN "%~dp0node\node.exe" "%~dp0host\server\index.mjs" --dist "%~dp0host\dist"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p=$env:STRATA_PORT; for($i=0;$i -lt 120;$i++){ try { $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 ('http://127.0.0.1:'+$p+'/api/health'); if($r.StatusCode -eq 200){ break } } catch { Start-Sleep -Milliseconds 500 } }; Start-Process ('http://127.0.0.1:'+$p+'/')"
endlocal

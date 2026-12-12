@echo off
setlocal DisableDelayedExpansion
set "DATABUILD_AIRFLOW_URL=http://127.0.0.1:8080"

if not exist "%~dp0manage.sh" (
    echo manage.sh was not found next to "%~f0".
    goto :failed
)
set "DATABUILD_AIRFLOW_MANAGER="
for /f "delims=" %%I in ('wsl.exe -d Ubuntu-24.04 -u root --exec wslpath -a -u "%~dp0manage.sh"') do set "DATABUILD_AIRFLOW_MANAGER=%%I"
if not defined DATABUILD_AIRFLOW_MANAGER (
    echo WSL could not translate the Airflow script path.
    goto :failed
)

wsl.exe -d Ubuntu-24.04 -u root --exec bash "%DATABUILD_AIRFLOW_MANAGER%" start
if errorlevel 1 goto :failed

rem Keep a WSL session attached while the services are running.
powershell.exe -NoProfile -Command ^
    "$arguments = '-d Ubuntu-24.04 -u databuild_airflow --exec bash ' + [char]34 + $env:DATABUILD_AIRFLOW_MANAGER + [char]34 + ' hold';" ^
    "Start-Process -FilePath wsl.exe -ArgumentList $arguments -WindowStyle Hidden -ErrorAction Stop"
if errorlevel 1 goto :failed

echo Checking Airflow from Windows...
powershell.exe -NoProfile -Command ^
    "for ($i = 0; $i -lt 20; $i++) {" ^
    "  $body = curl.exe -4 -fsS --noproxy '*' --max-time 2 ($env:DATABUILD_AIRFLOW_URL + '/api/v2/monitor/health') 2>$null;" ^
    "  if ($LASTEXITCODE -eq 0) {" ^
    "    try {" ^
    "      $h = ConvertFrom-Json -InputObject ($body -join '') -ErrorAction Stop;" ^
    "      if ($h.metadatabase.status -eq 'healthy' -and $h.scheduler.status -eq 'healthy' -and $h.dag_processor.status -eq 'healthy') {" ^
    "        curl.exe -4 -fsSL --noproxy '*' --max-time 3 -o NUL ($env:DATABUILD_AIRFLOW_URL + '/') 2>$null;" ^
    "        if ($LASTEXITCODE -eq 0) { exit 0 }" ^
    "      }" ^
    "    } catch {}" ^
    "  }" ^
    "  Start-Sleep -Seconds 1;" ^
    "}; exit 1"
if errorlevel 1 (
    echo Airflow is not reachable from Windows at %DATABUILD_AIRFLOW_URL%.
    goto :failed
)

echo Opening Airflow at %DATABUILD_AIRFLOW_URL%...
start "" "%DATABUILD_AIRFLOW_URL%"
if errorlevel 1 goto :failed
exit /b 0

:failed
echo DataBuild Airflow could not finish starting. See the message above.
pause
exit /b 1

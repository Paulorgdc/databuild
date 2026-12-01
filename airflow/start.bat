@echo off
setlocal
pushd "%~dp0" || exit /b 1

wsl.exe -d Ubuntu-24.04 -u root --cd "%CD%" --exec bash ./manage.sh start
if errorlevel 1 goto :failed

rem Keep a WSL session attached while the services are running.
powershell.exe -NoProfile -Command ^
    "$directory = (Get-Location).Path;" ^
    "$arguments = '-d Ubuntu-24.04 -u databuild_airflow --cd ' + [char]34 + $directory + [char]34 + ' --exec bash ./manage.sh hold';" ^
    "Start-Process -FilePath wsl.exe -ArgumentList $arguments -WindowStyle Hidden -ErrorAction Stop"
if errorlevel 1 goto :failed

echo Checking Airflow from Windows...
powershell.exe -NoProfile -Command ^
    "for ($i = 0; $i -lt 20; $i++) {" ^
    "  $body = curl.exe -4 -fsS --noproxy '*' --max-time 2 http://localhost:8080/api/v2/monitor/health 2>$null;" ^
    "  if ($LASTEXITCODE -eq 0) {" ^
    "    try {" ^
    "      $h = ConvertFrom-Json -InputObject ($body -join '') -ErrorAction Stop;" ^
    "      if ($h.metadatabase.status -eq 'healthy' -and $h.scheduler.status -eq 'healthy' -and $h.dag_processor.status -eq 'healthy') {" ^
    "        curl.exe -4 -fsSL --noproxy '*' --max-time 3 -o NUL http://localhost:8080/ 2>$null;" ^
    "        if ($LASTEXITCODE -eq 0) { exit 0 }" ^
    "      }" ^
    "    } catch {}" ^
    "  }" ^
    "  Start-Sleep -Seconds 1;" ^
    "}; exit 1"
if errorlevel 1 (
    echo Airflow is not reachable from Windows at http://localhost:8080.
    goto :failed
)

start "" "http://localhost:8080"
if errorlevel 1 goto :failed
popd
exit /b 0

:failed
echo DataBuild Airflow could not finish starting. See the message above.
popd
pause
exit /b 1

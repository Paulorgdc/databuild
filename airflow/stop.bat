@echo off
setlocal DisableDelayedExpansion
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
wsl.exe -d Ubuntu-24.04 -u root --exec bash "%DATABUILD_AIRFLOW_MANAGER%" stop
if errorlevel 1 goto :failed
exit /b 0

:failed
echo DataBuild Airflow could not stop cleanly. See the message above.
pause
exit /b 1

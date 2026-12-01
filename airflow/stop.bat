@echo off
setlocal
pushd "%~dp0" || exit /b 1
wsl.exe -d Ubuntu-24.04 -u root --cd "%CD%" --exec bash ./manage.sh stop
if errorlevel 1 goto :failed
popd
exit /b 0

:failed
echo DataBuild Airflow could not stop cleanly. See the message above.
popd
pause
exit /b 1

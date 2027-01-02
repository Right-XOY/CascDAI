@echo off
setlocal
pushd "%~dp0" || exit /b 1
python package_deploy.py
set "result=%errorlevel%"
popd
if not "%result%"=="0" echo Packaging failed. Do not upload a previous deploy.zip.
exit /b %result%

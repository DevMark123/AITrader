@echo off
REM Configuration management script

echo ========================================
echo   NoFX Configuration Manager
echo ========================================
echo.

if "%1"=="" goto usage
if "%1"=="test" goto test
if "%1"=="validate" goto validate
if "%1"=="show" goto show
if "%1"=="help" goto help

:usage
echo.
echo Usage:
echo   config.bat test              - Test configuration
echo   config.bat validate         - Validate .env file
echo   config.bat show              - Show current configuration
echo   config.bat help              - Show this help
echo.
goto end

:test
echo [INFO] Testing configuration...
echo.
venv\Scripts\python.exe scripts\test_config.py
goto end

:validate
echo [INFO] Validating configuration...
echo.
venv\Scripts\python.exe -c "from app.config import settings; print('Configuration is valid')"
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Configuration validation failed
    echo Please check your .env file
)
goto end

:show
echo [INFO] Current configuration:
echo.
venv\Scripts\python.exe -c "from app.config import settings; import json; print(json.dumps(settings.model_dump_safe(), indent=2))"
goto end

:help
goto usage

:end
echo.
pause

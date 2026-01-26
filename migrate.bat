@echo off
REM NoFX 数据库迁移脚本
REM 使用 Alembic 运行数据库迁移

echo ========================================
echo   NoFX Database Migration
echo ========================================
echo.

REM 激活虚拟环境
echo [INFO] Activating virtual environment...
call venv\Scripts\activate.bat

REM 检查参数
if "%1"=="upgrade" goto upgrade
if "%1"=="downgrade" goto downgrade
if "%1"=="create" goto create
if "%1"=="status" goto status
if "%1"=="help" goto help

:usage
echo.
echo Usage:
echo   migrate.bat upgrade              - Apply all migrations
echo   migrate.bat downgrade [N]        - Rollback N migrations (default: 1)
echo   migrate.bat create "message"     - Create new migration
echo   migrate.bat status               - Show migration status
echo   migrate.bat help                 - Show this help
echo.
pause
exit /b 0

:upgrade
echo.
echo [INFO] Upgrading database to latest version...
alembic upgrade head
if %ERRORLEVEL% EQU 0 (
    echo [SUCCESS] Database upgraded successfully
) else (
    echo [ERROR] Migration failed
)
goto end

:downgrade
echo.
echo [INFO] Rolling back database...
if "%2"=="" set STEPS=1
if not "%2"=="" set STEPS=%2
alembic downgrade -%STEPS%
if %ERRORLEVEL% EQU 0 (
    echo [SUCCESS] Database rolled back %STEPS% step(s)
) else (
    echo [ERROR] Rollback failed
)
goto end

:create
echo.
echo [INFO] Creating new migration: %2
alembic revision --autogenerate -m "%2"
if %ERRORLEVEL% EQU 0 (
    echo [SUCCESS] Migration created successfully
    echo [INFO] Review the file in migrations/versions/
    echo [INFO] Apply it with: migrate.bat upgrade
) else (
    echo [ERROR] Migration creation failed
)
goto end

:status
echo.
echo [INFO] Migration status:
echo.
alembic current
echo.
echo History:
alembic history -r -10
goto end

:help
goto usage

:end
echo.
pause

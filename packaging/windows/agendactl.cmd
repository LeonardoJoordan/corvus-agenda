@echo off
rem Corvus Agenda pela linha de comando (e servidor MCP: "agendactl mcp").
rem Fica na pasta do programa; chama o próprio executável com "ctl".
"%~dp0CorvusAgenda.exe" ctl %*
exit /b %ERRORLEVEL%

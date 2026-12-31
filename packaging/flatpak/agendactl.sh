#!/bin/sh
# A linha de comando e o MCP: flatpak run --command=agendactl com.leobelisario.CorvusAgenda -h
exec /app/bin/corvus-agenda ctl "$@"

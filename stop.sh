#!/usr/bin/env bash
# Stop whatever is listening on the MCP server and UI ports.
for port in 8000 8501; do
    for pid in $(netstat -ano | grep ":$port " | grep LISTENING | awk '{print $NF}' | sort -u); do
        taskkill //PID "$pid" //T //F > /dev/null && echo "Stopped process $pid on port $port"
    done
done
rm -f "$(dirname "$0")"/logs/*.pid

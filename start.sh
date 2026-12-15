#!/usr/bin/env bash
# Start the MCP server (port 8000) and the Streamlit UI (port 8501) in the background.
cd "$(dirname "$0")"
mkdir -p logs

nohup uv run python src/server.py > logs/server.log 2>&1 &
echo $! > logs/server.pid

# Give the MCP server a moment before the UI connects to it
sleep 3

nohup uv run streamlit run src/app.py > logs/ui.log 2>&1 &
echo $! > logs/ui.pid

echo "MCP server: http://127.0.0.1:8000/mcp  (logs/server.log)"
echo "UI:         http://localhost:8501      (logs/ui.log)"
echo "Stop with ./stop.sh"

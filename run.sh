#!/bin/bash
# 一键启动 AI English Tutor 系统
# 用法: bash run.sh [backend|frontend|all]

set -e
cd "$(dirname "$0")"

activate_venv() {
    if [ -f ".venv/bin/activate" ]; then
        source .venv/bin/activate
    else
        echo "Creating virtual environment..."
        python3 -m venv .venv
        source .venv/bin/activate
        pip install -r requirements.txt
    fi
}

start_backend() {
    echo "🚀 Starting FastAPI backend on port ${BACKEND_PORT:-8000}..."
    cd backend
    uvicorn main:app --host 0.0.0.0 --port "${BACKEND_PORT:-8000}" --reload
    cd ..
}

start_frontend() {
    echo "🎤 Starting Streamlit frontend on port 8501..."
    streamlit run frontend/app.py --server.port 8501 --server.headless true
}

case "${1:-all}" in
    backend)
        activate_venv
        start_backend
        ;;
    frontend)
        activate_venv
        start_frontend
        ;;
    all)
        activate_venv
        echo "Starting both services..."
        start_backend &
        BACKEND_PID=$!
        sleep 2
        start_frontend &
        FRONTEND_PID=$!
        echo ""
        echo "✅ Backend:  http://localhost:${BACKEND_PORT:-8000}"
        echo "✅ Frontend: http://localhost:8501"
        echo ""
        echo "Press Ctrl+C to stop all services."
        trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM
        wait
        ;;
    *)
        echo "Usage: bash run.sh [backend|frontend|all]"
        exit 1
        ;;
esac

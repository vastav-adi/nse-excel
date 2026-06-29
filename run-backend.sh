#!/usr/bin/env bash
# Launcher for pm2: runs the FastAPI backend with the project-local Python deps.
set -e
cd /home/raptor/Desktop/Dev/excel-strike-price
export PYTHONPATH=/home/raptor/Desktop/Dev/excel-strike-price/.pylibs
exec python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000

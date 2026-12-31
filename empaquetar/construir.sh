#!/usr/bin/env bash
# Arma el ejecutable portable de un solo archivo para la plataforma actual: dist/lector-dni[.exe]
# Trae Python, OpenCV, zxing-cpp, la mini web y el modelo OCR-B. Tesseract lo busca en el sistema
# (o en LECTOR_DNI_TESSERACT); sin Tesseract igual lee el código PDF417.
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pip install -q ".[servidor,heic]" pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --name lector-dni \
  --collect-data lector_dni --collect-all zxingcpp --collect-all pillow_heif \
  --hidden-import uvicorn.logging --hidden-import uvicorn.loops.auto --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.websockets.auto --hidden-import uvicorn.lifespan.on \
  empaquetar/entrada.py
ls -la dist/

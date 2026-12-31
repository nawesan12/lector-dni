# Lector de DNI argentino: API en el puerto 8080.
FROM python:3.13-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY lector_dni ./lector_dni
RUN pip install --no-cache-dir ".[servidor,heic]"
COPY tests ./tests

RUN useradd --system --uid 10001 lector
USER lector
ENV PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/salud')"
CMD ["uvicorn", "lector_dni.servidor:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]

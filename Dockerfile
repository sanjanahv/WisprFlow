FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FLOWFILES_DATA=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 flowfiles
COPY scripts/prefetch_models.py ./scripts/prefetch_models.py
RUN python scripts/prefetch_models.py
COPY app ./app
RUN mkdir /data && chown -R flowfiles:flowfiles /data /app
USER flowfiles
EXPOSE 3000
HEALTHCHECK --interval=20s --timeout=3s --start-period=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/api/health')"
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-3000}"]

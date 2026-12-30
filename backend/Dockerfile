FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PORT=7860
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py neurosynth_store.py amygdala.gif ./
COPY data ./data

# 7860 is the port Hugging Face Spaces expects; override with $PORT elsewhere.
EXPOSE 7860
CMD gunicorn app:app --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 120

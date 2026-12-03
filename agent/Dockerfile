FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt waitress==3.0.2
COPY agent.py startup.py ./

# One process keeps the verified OCR roots shared across requests.
CMD ["waitress-serve", "--listen=0.0.0.0:9090", "agent:app"]

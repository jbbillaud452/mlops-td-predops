FROM python:3.12-slim

ARG WORKDIR=/app
WORKDIR ${WORKDIR}

# Copie des requirements
COPY docker/drift-detector/requirements.txt .

# Installation des dépendances Python
RUN pip install --no-cache-dir -r requirements.txt

# Copie du service
COPY docker/drift-detector/service.py .

# Exposition du port
EXPOSE 8003

# Commande de démarrage
CMD ["uvicorn", "service:app", "--host", "0.0.0.0", "--port", "8003"]

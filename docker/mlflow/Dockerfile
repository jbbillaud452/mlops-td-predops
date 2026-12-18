ARG VERSION=v3.18.1
FROM ghcr.io/mlflow/mlflow:${VERSION}

RUN pip install --no-cache-dir psycopg2-binary boto3==1.45.1

# Pas de CMD : c'est docker-compose qui décide.

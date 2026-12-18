FROM python:3.12-slim

COPY docker/dataprep/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/__init__.py /src/__init__.py
COPY src/data_module /src/data_module
COPY src/utils /src/utils
COPY src/pipeline_steps/__init__.py /src/pipeline_steps/__init__.py
COPY src/pipeline_steps/data /src/pipeline_steps/data

ENV PYTHONPATH="/" PYTHONUNBUFFERED=1 HOME=/tmp USER=predops

# Lancé par Airflow en ${AIRFLOW_UID}:0 : le groupe 0 doit pouvoir écrire dans WORKDIR
ARG WORKDIR=/app
RUN mkdir -p ${WORKDIR} && chmod 775 ${WORKDIR}
WORKDIR ${WORKDIR}
USER 1000:0

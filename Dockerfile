# One image for the whole lab: Airflow 3 + the ML stack in an isolated venv.
# Airflow and MLflow/BentoML/Evidently pin conflicting libraries, so they must not share an env.
# 3.3.2: last tag with gzip-only layers, so it also builds on older Docker Engines (< 23).
FROM apache/airflow:slim-3.3.2-python3.12
USER root
COPY requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/lab-venv \
 && /opt/lab-venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt
USER airflow

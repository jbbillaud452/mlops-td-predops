FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY docker/dvc/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/utils/generate_data_lineage.py /src/generate_data_lineage.py
COPY docker/dvc/*.sh /src/
RUN chmod +x /src/*.sh

# Les volumes appartiennent à l'utilisateur hôte, pas forcément à celui du conteneur
RUN git config --system --add safe.directory '*'
ENV HOME=/tmp USER=predops PYTHONUNBUFFERED=1 DVC_NO_ANALYTICS=1

ARG WORKDIR=/app
RUN mkdir -p ${WORKDIR} && chmod 775 ${WORKDIR}
WORKDIR ${WORKDIR}
USER 1000:0

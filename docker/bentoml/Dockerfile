FROM docker:29.1.1-cli AS docker-cli

# Base Debian plutôt qu'Alpine : wheels disponibles pour toute la stack scientifique
FROM python:3.12-slim
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins

COPY docker/bentoml/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/model_serving /model_serving
RUN chmod -R a+rwX /model_serving

ENV HOME=/tmp USER=predops BENTOML_HOME=/tmp/bentoml BENTOML_DO_NOT_TRACK=True GIT_PYTHON_REFRESH=quiet PYTHONUNBUFFERED=1

ARG WORKDIR=/app
WORKDIR ${WORKDIR}
USER 1000:0

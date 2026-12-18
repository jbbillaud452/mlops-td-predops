ARG AIRFLOW_IMAGE_NAME="apache/airflow:3.1.3"

FROM docker:29.1.1-cli AS docker-cli

FROM ${AIRFLOW_IMAGE_NAME}
# CLI docker + plugin compose : le DAG d'entraînement redéploie model-serving
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins

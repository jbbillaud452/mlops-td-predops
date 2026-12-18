FROM python:3.12-slim

COPY docker/trainer/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/__init__.py /src/__init__.py
COPY src/data_module /src/data_module
COPY src/models_module /src/models_module
COPY src/utils /src/utils
COPY src/pipeline_steps/__init__.py /src/pipeline_steps/__init__.py
COPY src/pipeline_steps/model_promotion_decision.py /src/pipeline_steps/model_promotion_decision.py
COPY src/pipeline_steps/register_champion.py /src/pipeline_steps/register_champion.py
COPY src/pipeline_steps/training /src/pipeline_steps/training
COPY src/pipeline_steps/monitoring /src/pipeline_steps/monitoring

ENV PYTHONPATH="/" PYTHONUNBUFFERED=1 HOME=/tmp USER=predops GIT_PYTHON_REFRESH=quiet

ARG WORKDIR=/app
RUN mkdir -p ${WORKDIR} && chmod 775 ${WORKDIR}
WORKDIR ${WORKDIR}
USER 1000:0

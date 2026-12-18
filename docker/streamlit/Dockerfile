FROM python:3.12-slim

WORKDIR /app

COPY docker/streamlit/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY deploy/streamlit/app.py .
COPY deploy/streamlit/.streamlit/ ./.streamlit/
COPY docker/streamlit/assets/ ./assets/

EXPOSE 8501

HEALTHCHECK CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health')"]

CMD ["streamlit", "run", "app.py"]

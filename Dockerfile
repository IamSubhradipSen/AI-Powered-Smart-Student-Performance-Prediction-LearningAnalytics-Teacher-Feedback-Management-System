# Smart Student Performance System - container image
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first (cached unless the requirement files change).
# If SHAP cannot be installed the app still works with its built-in fallback explanations.
COPY requirements.txt requirements-core.txt ./
RUN pip install -r requirements.txt || pip install -r requirements-core.txt

COPY . .
RUN sed -i 's/\r$//' docker/entrypoint.sh

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=3)" || exit 1

# The entrypoint prepares the database and models (first start only), then runs the command below.
ENTRYPOINT ["sh", "/app/docker/entrypoint.sh"]
CMD ["python", "-m", "streamlit", "run", "app/Home.py", "--server.address=0.0.0.0", "--server.port=8501"]

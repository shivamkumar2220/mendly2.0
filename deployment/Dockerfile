# Mendly container image (Member 6: Integration & Deployment)
#
# Build from the PROJECT folder (not this one):
#     docker build -f deployment/Dockerfile -t mendly .
#     docker run -p 8000:8000 -e SECRET_KEY=<long-random-string> -v mendly-data:/app/instance mendly
#
# The SQLite database lives in /app/instance, so mount a volume there to keep data.

FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

# CPU-only PyTorch keeps the image small (sentence-transformers needs it)
COPY requirements.txt requirements-ai.txt ./
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch \
 && pip install -r requirements-ai.txt waitress

COPY . .

# Train the category model and download the MiniLM model at build time,
# so the container starts fast and works without internet
RUN python ml/train.py \
 && python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

EXPOSE 8000
CMD ["python", "deployment/serve.py"]

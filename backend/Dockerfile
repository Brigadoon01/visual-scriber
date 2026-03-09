FROM python:3.11-slim

# System deps: ffmpeg (video processing) + build tools for whisperX/Moondream
# git is required for installing whisperX from github
RUN apt-get update && apt-get install -y \
    ffmpeg \
    gcc \
    g++ \
    libsndfile1 \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
# Disable SSL verification during build for pip if needed, though usually not required for PyPI
# But we need it for model downloads later
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download models at build time to avoid cold-start delay
# 1. Whisper large-v3
# 2. Moondream2 (via transformers)
# 3. WhisperX models (vad, alignment) - harder to pre-download easily without running pipeline, 
#    but we can at least download the base models.
RUN python -c "import ssl; ssl._create_default_https_context = ssl._create_unverified_context; \
    import whisper; whisper.load_model('large-v3'); \
    from transformers import AutoModelForCausalLM, AutoTokenizer; \
    MOONDREAM_ID = 'vikhyat/moondream2'; \
    MOONDREAM_REV = '2024-08-26'; \
    AutoModelForCausalLM.from_pretrained(MOONDREAM_ID, trust_remote_code=True, revision=MOONDREAM_REV); \
    AutoTokenizer.from_pretrained(MOONDREAM_ID, revision=MOONDREAM_REV)"

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

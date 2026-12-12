# StoryForge runtime + worker image (same image, different command). Cloud Run-ready:
# config via env (STORYFORGE_*), stateless API, state in DB + blob storage.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY storyforge/requirements.txt storyforge/requirements.txt
RUN pip install --no-cache-dir -r storyforge/requirements.txt "psycopg[binary]>=3.2"
COPY storyforge storyforge
ENV PYTHONUNBUFFERED=1 STORYFORGE_ROOT=/data STORYFORGE_API_HOST=0.0.0.0 STORYFORGE_API_PORT=8080
EXPOSE 8080
CMD ["python", "-m", "storyforge", "serve"]

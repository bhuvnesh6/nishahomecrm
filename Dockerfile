# Nisha Homes Backend Pack v13
# Build:  docker build -t nisha-homes-backend .
# Run:    docker run -d --name nisha-homes-backend --restart unless-stopped -p 7899:7899 -v "$(pwd)/../nisha-homes-data:/data" nisha-homes-backend
# Database /data volume mein hai - project folder aur container ke bahar.
# git pull / container dobara banne par data delete nahi hoga.
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py nisha_backend.py ./
COPY templates ./templates

ENV NISHA_DATA_DIR=/data \
    PORT=7899 \
    PYTHONUNBUFFERED=1

# Data yahan rahega - hamesha bahar wala folder/volume lagana hai.
VOLUME ["/data"]

# Sirf ek hi port: 7899
EXPOSE 7899

CMD ["gunicorn", "--bind", "0.0.0.0:7899", "--workers", "2", "--timeout", "120", "app:app"]

FROM python:3.12-slim
WORKDIR /app
COPY worker/requirements.txt ./worker-requirements.txt
RUN pip install --no-cache-dir -r worker-requirements.txt
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY interference/ ./interference/
COPY worker/ ./worker/
WORKDIR /app
ENV PYTHONUNBUFFERED=1
CMD ["python", "worker/main.py"]

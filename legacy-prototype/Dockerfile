FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY app.py features.py simulator.py ./
COPY static static
ENV PARKING_DB=/data/parking.db PORT=5000
VOLUME /data
EXPOSE 5000
# gunicorn serves the app; set INGEST_KEY, OPERATOR_PASSWORD and SECRET_KEY for any shared use
CMD ["sh", "-c", "mkdir -p /data && gunicorn -b 0.0.0.0:${PORT} -w 2 --threads 4 app:app"]

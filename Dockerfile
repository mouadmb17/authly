FROM python:3.12-slim
WORKDIR /app
RUN groupadd -g 10001 authly && useradd -u 10001 -g authly -M authly && mkdir /data && chown authly:authly /data
COPY --chown=authly:authly server.py main.py demo_data.py app.html demo.js ./
USER authly
ENV AUTHLY_DEMO=0 HOST=0.0.0.0 PORT=8000 AUTHLY_DB=/data/authly.db PYTHONUNBUFFERED=1
EXPOSE 8000
VOLUME ["/data"]
CMD ["python", "main.py"]

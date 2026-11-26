FROM python:3.12-slim
WORKDIR /app
COPY authly authly
COPY web web
COPY run.py .
EXPOSE 8000
CMD ["python", "run.py"]

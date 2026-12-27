# Solo para generar los graficos del informe; no se despliega en el cluster.
FROM python:3.12-slim
ENV MPLCONFIGDIR=/tmp PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir matplotlib==3.9.2
WORKDIR /srv
COPY graficar.py .
CMD ["python", "graficar.py"]

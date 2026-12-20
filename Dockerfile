FROM python:3.13-alpine
WORKDIR /app
COPY servidor/casa.py ./
COPY custom_components/homelauncher/web web/
ENV CASA_WEB=/app/web CASA_PORTA=8090 \
    PYTHONUNBUFFERED=1
ENV CASA_CONFIG=/config/casa.json
# Numero, e nao nome: o LarOS usa isto para dar a pasta /config ao dono certo.
USER 1000:1000
EXPOSE 8090
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=2s CMD wget -q -O /dev/null http://127.0.0.1:8090/ || exit 1
CMD ["python", "-I", "casa.py"]

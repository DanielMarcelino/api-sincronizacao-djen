# Estágio 1: Construção (Builder)
FROM python:3.12-alpine AS builder

WORKDIR /app

# Cria um ambiente virtual isolado para facilitar a cópia depois
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Instala dependências sem guardar cache local
COPY src/requirements/base.txt .
RUN pip install --no-cache-dir -r base.txt

# Estágio 2: Execução (Runtime final)
FROM python:3.12-alpine

ENV TZ=America/Sao_Paulo

# Instala o tzdata, configura o localtime e mantém a imagem enxuta
RUN apk add --no-cache tzdata && \
    cp /usr/share/zoneinfo/$TZ /etc/localtime && \
    echo $TZ > /etc/timezone

WORKDIR /app

# Copia apenas o ambiente virtual pronto do estágio anterior
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copia o código da aplicação
COPY ./src .


# Evita arquivos .pyc e ativa logs em tempo real no terminal
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

CMD ["python", "main.py"]
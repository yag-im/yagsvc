ARG PYTHON_VERSION=3.14
ARG DEBIAN_VER=trixie

FROM mcr.microsoft.com/devcontainers/python:${PYTHON_VERSION}-${DEBIAN_VER}

ARG DEBIAN_FRONTEND=noninteractive

# 7zip: unpacking app distros while preparing ports (ex-portsvc devcontainer)
RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        7zip \
    && rm -rf /var/lib/apt/lists/*

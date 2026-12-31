# syntax=docker/dockerfile:1

FROM ubuntu:24.04 AS builder

ARG BLOOD_VERSION=0.0.26

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    clang \
    curl \
    git \
    tar \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version "${BLOOD_VERSION}"
ENV PATH="/root/.blood/bin:${PATH}"

WORKDIR /build
COPY workspace.blood blood-lint.json package.lock ./
COPY apps ./apps

RUN mkdir -p /build/bin && blood pkg fetch && blood check && blood build bleeds.main -o /build/bin/bleeds

FROM ubuntu:24.04 AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    redis-tools \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /data

COPY --from=builder /build/bin/bleeds /usr/local/bin/bleeds

ENV HOST=0.0.0.0
ENV PORT=6379
ENV BLEEDS_AOF_PATH=/data/bleeds.aof

EXPOSE 6379

ENTRYPOINT ["/usr/local/bin/bleeds"]

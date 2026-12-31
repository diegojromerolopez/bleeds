# syntax=docker/dockerfile:1

FROM debian:bookworm-slim AS builder

ARG BLOOD_VERSION=0.0.26

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    clang \
    curl \
    tar \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version "${BLOOD_VERSION}"
ENV PATH="/root/.blood/bin:${PATH}"

WORKDIR /build
COPY package.blood blood-lint.json *.blood ./

RUN blood check && blood build bleeds.main -o /build/bleeds

FROM debian:bookworm-slim AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    redis-tools \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /data

COPY --from=builder /build/bleeds /usr/local/bin/bleeds

ENV HOST=0.0.0.0
ENV PORT=6379
ENV BLEEDS_AOF_PATH=/data/bleeds.aof

EXPOSE 6379

ENTRYPOINT ["/usr/local/bin/bleeds"]

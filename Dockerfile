# Almirah in one package: Python, Node, the PDF reader, llama.cpp and Claude Code (unused until you sign in to it). The model itself is 3.3 GB and is fetched
# separately (see compose.yaml). Everything is pinned, and what is downloaded is checked against its checksum.
FROM node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS node
WORKDIR /link
COPY app/link/package.json app/link/package-lock.json ./
RUN npm ci --ignore-scripts --omit=optional --no-audit --no-fund

FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv poppler-utils openssl ca-certificates curl libgomp1 libstdc++6 libatomic1 \
 && rm -rf /var/lib/apt/lists/*
ARG TARGETARCH
ARG LLAMA=b13708
RUN case "$TARGETARCH" in \
      amd64) a=x64 s=547db3d043ef0ceaebd7cd1712b47fdb7031659474bbc95c065efc0cba1a26b3 ;; \
      arm64) a=arm64 s=a1c524cb5a5f6e70d11b1ef64b70d0ae8fe227b4e7214158999a3ec8c80ac78a ;; \
      *) echo "Almirah needs an x64 or arm64 computer"; exit 1 ;; esac \
 && curl -fsSL -o /tmp/l.tgz "https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA/llama-$LLAMA-bin-ubuntu-$a.tar.gz" \
 && echo "$s  /tmp/l.tgz" | sha256sum -c - && mkdir /opt/llama && tar -xzf /tmp/l.tgz -C /opt/llama --strip-components=1 && rm /tmp/l.tgz \
 && /opt/llama/llama-server --version
# Straight from Anthropic, unchanged. The checksums are in the release's signed manifest.json.
ARG CLAUDE_CODE=2.1.358
RUN case "$TARGETARCH" in \
      amd64) a=x64 s=b4867406bbf4053e627d466a46dde08b509962e4f0cd240deefc08ed440617d5 ;; \
      arm64) a=arm64 s=8e28298e689f84b8fbe66f09ecf9acade601a50383a2bf4631bb33dd1c21c401 ;; esac \
 && curl -fsSL -o /usr/local/bin/claude "https://downloads.claude.ai/claude-code-releases/$CLAUDE_CODE/linux-$a/claude" \
 && echo "$s  /usr/local/bin/claude" | sha256sum -c - && chmod 755 /usr/local/bin/claude
COPY --from=node /usr/local/bin/node /usr/local/bin/node
WORKDIR /almirah
COPY requirements.lock ./
RUN python3 -m venv .venv && .venv/bin/pip install -q --no-cache-dir --require-hashes -r requirements.lock && node --version
COPY run.sh ./
COPY app app
COPY --from=node /link/node_modules app/link/node_modules
RUN .venv/bin/python -m compileall -q app \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin almirah && install -d -m 700 -o almirah -g almirah /data /models /claude
USER almirah
ENV HOME=/tmp VAULT_PRIVATE=/data LOCAL_MODEL_DIR=/models LLAMA_SERVER=/opt/llama/llama-server \
    CLAUDE_CONFIG_DIR=/claude DISABLE_UPDATES=1 IN_DOCKER=1 PYTHONDONTWRITEBYTECODE=1
VOLUME ["/data", "/models", "/claude"]
EXPOSE 8443
HEALTHCHECK --interval=60s --timeout=5s --start-period=60s CMD curl -fsk -o /dev/null https://127.0.0.1:8443/api/vault || exit 1
CMD ["./run.sh"]

# The demo only: Python and the packages. No WhatsApp connection, no model, no Claude Code.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
WORKDIR /almirah
COPY requirements.lock ./
RUN pip install -q --no-cache-dir --root-user-action=ignore --require-hashes -r requirements.lock
COPY app/*.py app/vault.html app/vault.js app/
COPY demo/demo.py demo/chat.html demo/chat.js demo/
USER 10001
ENV HOME=/tmp IN_DOCKER=1 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8500
CMD ["python", "demo/demo.py"]

FROM ghcr.io/google/osv-scanner@sha256:a70ffffc2bfd33482953e5d6b64c6fcdb30239717a07b0f0d3ab2859ce3e4cde AS scanner

FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391 AS python
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates python3 python3-venv libgomp1 && rm -rf /var/lib/apt/lists/*
ENV PATH="/opt/venv/bin:${PATH}" HF_HOME=/opt/model-cache PYTHONPATH=/opt/kev \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HUB_DISABLE_TELEMETRY=1 \
    OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 TORCH_FORCE_WEIGHTS_ONLY_LOAD=1

FROM python AS assets
WORKDIR /build
RUN python3 -m venv /opt/venv && python -m pip install --no-deps --no-cache-dir \
    'uv @ https://files.pythonhosted.org/packages/fa/b1/e01d6b8b1941530c1cac5553cbcfd3d28715afb18438032b7fe6a87f8dda/uv-0.13.14-py3-none-manylinux2014_x86_64.manylinux_2_17_x86_64.whl#sha256=85c4e2d5f0523ada5960ac12795462083e0b5a28a32498637563704d7bff4632'
COPY build/requirements.lock .
COPY build/audit_requirements.py .
COPY build/pip-audit-requirements.txt .
COPY --from=scanner /osv-scanner /usr/local/bin/osv-scanner
RUN python3 -m venv /opt/kev-audit && /opt/kev-audit/bin/python -m pip --isolated install \
    --disable-pip-version-check --no-cache-dir --require-hashes --only-binary=:all: --no-deps \
    -r pip-audit-requirements.txt
RUN python audit_requirements.py requirements.lock > requirements.txt && \
    /opt/kev-audit/bin/pip-audit --strict --no-deps --disable-pip --progress-spinner off -r requirements.txt && \
    osv-scanner scan source --no-resolve --lockfile=/build/requirements.txt
RUN uv pip sync --python /opt/venv/bin/python --no-cache --only-binary :all: --require-hashes requirements.lock
COPY build/assets.py .
RUN python assets.py && chmod -R a+rX /opt/kev /opt/model-cache

FROM python AS runtime
ENV HF_HUB_OFFLINE=1 PORT=8080 HOST=0.0.0.0
COPY --from=assets /opt/venv /opt/venv
COPY --from=assets /opt/kev /opt/kev
COPY --from=assets /opt/model-cache /opt/model-cache
COPY build/third-party-notices.txt /opt/kev/licenses/NOTICE.txt
WORKDIR /app
COPY src ./src
COPY tests ./tests
COPY build/inference_check.py ./inference_check.py
USER 65532:65532
RUN python -m unittest discover -s tests -v && python inference_check.py
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=300s \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ['PORT'], timeout=4).close()"]
CMD ["python", "-m", "src.server"]

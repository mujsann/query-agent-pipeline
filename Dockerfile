# Reviewer container. Prefer `task run evals` from the repo root (see Taskfile.yml).
#
#   docker build -t cloudnova .
#   docker run --rm cloudnova

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CLOUDNOVA_CSV="/app/uploads/cloudnova_invoices (1).csv"

WORKDIR /app
COPY . /app
RUN chmod +x /app/scripts/docker-entrypoint.sh \
    && pip install --no-cache-dir -r /app/sdd-harness/requirements.txt

WORKDIR /app/sdd-harness
CMD ["/app/scripts/docker-entrypoint.sh"]

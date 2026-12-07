FROM python:3.12-slim

# git is needed to audit GitHub URLs.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY reposarthi ./reposarthi
RUN pip install --no-cache-dir .

# Audit a mounted project:  docker run --rm -v "$PWD:/project:ro" reposarthi audit /project
ENTRYPOINT ["reposarthi"]
CMD ["--help"]
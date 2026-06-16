# Transcript Cleaner — static page + LLM proxy (Python stdlib, no deps)
FROM python:3.12-slim

WORKDIR /app
COPY server.py index.html ./

ENV PORT=8080 HOST=0.0.0.0
EXPOSE 8080

CMD ["python", "server.py"]

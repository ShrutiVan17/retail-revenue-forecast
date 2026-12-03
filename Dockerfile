FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml .
COPY src/ src/
ENV PYTHONPATH=/app/src

# Build outputs at image build time from the demo data so the API starts with something to serve.
# Mount a real outputs/ folder over /app/outputs to serve the real results.
RUN python -m revforecast.pipeline --demo

EXPOSE 8000
CMD ["uvicorn", "revforecast.api:app", "--host", "0.0.0.0", "--port", "8000"]

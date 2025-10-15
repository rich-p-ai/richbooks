FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY bookkeeper_agent.py .

# Expose port
EXPOSE 8000

# Run the FastAPI application
CMD ["uvicorn", "bookkeeper_agent:app", "--host", "0.0.0.0", "--port", "8000"]


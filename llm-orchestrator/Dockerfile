# Development Dockerfile for LLM Orchestrator (Python)
# Supports hot-reloading for local development
# Uses full Python image with all build tools and dependencies

FROM python:3.11

# Set working directory
WORKDIR /app

# Copy only dependency files first (for better caching)
COPY requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY . .

# Add src/ to Python path so imports like "from models import ..." resolve
# correctly without requiring a package __init__.py
ENV PYTHONPATH=/app/src

# Expose the port the orchestrator will run on
EXPOSE 8080

# Run with --reload so file changes are picked up automatically during development
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8080", "--reload"]

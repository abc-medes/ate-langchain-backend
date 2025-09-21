FROM python:3.12-slim

WORKDIR /app

# Copy requirements file
COPY requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application code
COPY . .

# Set Python path to include both the src directory and the root
ENV PYTHONPATH=/app:/app/src

# # Default Redis connectivity variables
# ENV REDIS_HOST=redis
# ENV REDIS_PORT=6379

# Production environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONFAULTHANDLER=1

# Expose the port
EXPOSE 8080

# Command to run the application, using the start function in main.py
CMD ["python", "-c", "from ai_backend.main import start; start()"] 
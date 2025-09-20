# Base image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Copy project files
COPY . /app

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt gunicorn

# Expose port
EXPOSE 8000

# Run the Flask app
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "app:app"]

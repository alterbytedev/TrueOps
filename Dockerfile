# Use Python 3.11 slim image
FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

# Create a non-root user
RUN groupadd -g 1000 appuser && \
    useradd -u 1000 -g appuser -m -s /bin/bash appuser

# Set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY --chown=appuser:appuser . .

# Create directory for uploads and logs
RUN mkdir -p uploads/attachments/docs /var/log/streamgatekeeper && \
    chown -R appuser:appuser uploads /var/log/streamgatekeeper

# Switch to non-root user
USER appuser

# Expose ports
# 5001: Flask/Gunicorn
# 8501: Streamlit
EXPOSE 5001 8501

# Run the application in production mode
# This starts both Flask (Gunicorn) and Streamlit
CMD ["python", "run.py", "--prod"]

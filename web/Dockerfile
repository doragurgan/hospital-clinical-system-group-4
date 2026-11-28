# Hospital Clinical Information System
# Group 4 - Flask Web Application

FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install Python dependencies
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Copy web application files
COPY . .

# Flask application port
EXPOSE 5000

# Start the web application
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "app:app"]
#!/bin/bash

set -e

echo "Starting ContractAI..."

if [ -z "$GROQ_API_KEY" ]; then
    echo "Warning: GROQ_API_KEY not set!"
    echo "Please set GROQ_API_KEY environment variable."
fi

if [ "$FLASK_ENV" = "production" ]; then
    echo "Starting production server..."
    exec gunicorn \
        --bind 0.0.0.0:$FLASK_PORT \
        --workers 4 \
        --worker-class sync \
        --worker-connections 1000 \
        --max-requests 1000 \
        --max-requests-jitter 100 \
        --timeout 120 \
        --access-logfile - \
        --error-logfile - \
        --log-level info \
        "app:app"
else
    echo "Starting development server..."
    exec python app.py
fi
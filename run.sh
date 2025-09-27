#!/bin/bash

# Ollama E-commerce Assistant Startup Script

echo "Starting Ollama E-commerce Assistant..."

# Activate virtual environment if it exists
if [ -d ".venv" ]; then
    echo "Activating virtual environment..."
    source .venv/bin/activate
else
    echo "Warning: Virtual environment not found. Please run: python3 -m venv .venv"
fi

# Check if MongoDB is running (if using Docker)
if command -v docker &> /dev/null; then
    if [ -f "docker-compose.yml" ]; then
        echo "Checking MongoDB status..."
        docker-compose ps | grep mongo
        if [ $? -ne 0 ]; then
            echo "MongoDB is not running. Starting..."
            docker-compose up -d mongo redis
            echo "Waiting for MongoDB to be ready..."
            sleep 5
        fi
    fi
fi

# Check if Ollama is available
if command -v ollama &> /dev/null; then
    echo "Checking Ollama models..."
    ollama list
else
    echo "Warning: Ollama not found. Please install Ollama first."
fi

# Start the application with uvicorn
echo "Starting FastAPI application with Uvicorn..."
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
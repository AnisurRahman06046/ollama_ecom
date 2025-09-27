# Quick Start Guide - Ollama E-commerce Assistant

## Overview
This project provides a natural language query interface for your e-commerce data. It uses the same MongoDB database as your `mcptestwithmodel` project and can sync data from your MySQL source database.

## Architecture

```
MySQL (Source) --> Data Sync Service --> MongoDB --> Query Processor --> Ollama Models
                                                           |
                                                     User Queries
```

## Prerequisites Checklist

- [x] Python 3.9+ installed
- [x] Virtual environment created
- [x] Dependencies installed
- [ ] Ollama installed and running
- [ ] Ollama models pulled

## Step 1: Install Ollama (if not already installed)

```bash
# On Linux
curl -fsSL https://ollama.ai/install.sh | sh

# On macOS
brew install ollama

# Start Ollama
ollama serve
```

## Step 2: Check Ollama Models

```bash
# Check available models
ollama list

# You already have llama3:latest installed (4.7 GB)
# This model will be used for all AI tasks:
# - Intent classification
# - Query generation
# - Conversations
```

## Step 3: Start the Server

```bash
# Using the startup script (recommended)
./run.sh

# Or manually with uvicorn
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Step 4: Sync Data from MySQL (First Time)

Since you're using data from your MySQL source database, you need to sync it first:

```bash
# Sync data from MySQL to MongoDB
curl -X POST "http://localhost:8000/api/sync"
```

This will pull data from your configured MySQL database and populate MongoDB.

## Step 5: Test the API

### Health Check
```bash
curl "http://localhost:8000/api/health"
```

### Process a Query
```bash
curl -X POST "http://localhost:8000/api/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "How many products do I have?"}'
```

## Available Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | API info and endpoints |
| `/api/health` | GET | System health status |
| `/api/models` | GET | List available Ollama models |
| `/api/sync` | POST | Sync data from MySQL |
| `/api/ask` | POST | Process natural language query |
| `/docs` | GET | Interactive API documentation |

## Example Queries You Can Try

### Basic Counts
- "How many orders do I have?"
- "Count active products"
- "Total number of customers"

### Top/Ranking Queries
- "Show me top 5 customers by revenue"
- "What are the best selling products?"
- "List top 10 orders by value"

### Search Queries
- "Find products under $50"
- "Show me electronics products"
- "List pending orders"

### Analytics
- "What's my total revenue this month?"
- "Show sales by category"
- "Average order value"

### Inventory
- "Which products are low in stock?"
- "Show products with stock less than 10"

## Configuration

The system uses environment variables from `.env`:

- **MongoDB**: Connected to your Atlas cluster (same as mcptestwithmodel)
- **MySQL**: Connected to your RDS source database
- **Ollama**: Local models for AI processing

## Troubleshooting

### Ollama Not Found
```bash
# Check if Ollama is running
ollama list

# Start Ollama if needed
ollama serve
```

### Model Not Available
```bash
# Pull the missing model
ollama pull mistral:7b-instruct
```

### MongoDB Connection Issues
- Check your internet connection (using Atlas)
- Verify credentials in `.env`

### MySQL Sync Failed
- Check MySQL credentials
- Ensure source database is accessible
- Check network connectivity to RDS

## Data Flow

1. **Source Data**: MySQL database (RDS) contains your e-commerce data
2. **Sync Service**: Pulls data from MySQL and transforms it for MongoDB
3. **MongoDB**: Stores denormalized data optimized for queries
4. **Query Processor**:
   - Classifies intent (rules or LLM)
   - Builds MongoDB pipeline (templates or LLM)
   - Executes query with validation
5. **Response**: Formatted results with summaries

## Development Tips

### View Logs
```bash
tail -f logs/app.log          # Application logs
tail -f logs/queries.log      # Query logs
tail -f logs/performance.log  # Performance metrics
```

### Debug Mode
Set in `.env`:
```
LOG_LEVEL=DEBUG
```

### Test with Custom Pipeline
```bash
curl -X POST "http://localhost:8000/api/query/advanced" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Test query",
    "collection": "products",
    "pipeline": "[{\"$limit\": 5}]"
  }'
```

## Next Steps

1. **Customize Templates**: Edit `app/services/templates.py` for your specific queries
2. **Add Intent Patterns**: Modify `app/services/intent_classifier.py`
3. **Optimize Models**: Try different Ollama models for better results
4. **Set up Monitoring**: Use the performance logs to track query times

## Support

- Check logs in `logs/` directory for debugging
- MongoDB data is in the same cluster as your mcptestwithmodel project
- The system falls back to CLI if Ollama HTTP API fails
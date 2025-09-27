# Ollama E-commerce Assistant

A clean, modular natural language query interface for e-commerce data using Ollama models and MongoDB.

## Features

- **Natural Language Queries**: Ask questions in plain English about your e-commerce data
- **Local AI Processing**: All inference runs locally using Ollama models
- **Hybrid Intent Classification**: Combines rule-based patterns with LLM for accurate query understanding
- **Optimized Templates**: Pre-built query templates for common operations
- **Security First**: Pipeline validation and input sanitization
- **HTTP/CLI Fallback**: Automatic fallback to CLI if Ollama HTTP API is unavailable

## Architecture

```
ollama_ecom/
├── app/
│   ├── core/           # Database connections
│   ├── services/       # Business logic
│   │   ├── ollama_client.py      # Ollama integration
│   │   ├── intent_classifier.py   # Query classification
│   │   ├── query_builder.py      # Pipeline generation
│   │   ├── query_processor.py    # Orchestration
│   │   ├── templates.py          # Query templates
│   │   └── validator.py          # Security validation
│   ├── utils/          # Logging and helpers
│   └── main.py         # FastAPI application
```

## Setup

### Prerequisites

- Python 3.9+
- MongoDB (local or Atlas)
- Ollama installed locally
- Docker (optional, for MongoDB)

### Installation

1. **Clone and setup environment**:
```bash
cd ollama_ecom
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

2. **Configure environment**:
```bash
cp .env.example .env
# Edit .env with your MongoDB connection string
```

3. **Start MongoDB** (if using Docker):
```bash
docker-compose up -d
```

4. **Pull Ollama models**:
```bash
ollama pull mistral:7b-instruct
ollama pull codellama:7b
```

5. **Run the application**:
```bash
python -m app.main
```

The API will be available at `http://localhost:8000`

## API Endpoints

### Query Processing
- `POST /api/ask` - Process natural language queries
```json
{
  "question": "Show me top 5 customers by revenue",
  "shop_id": 123
}
```

### Health Check
- `GET /api/health` - Check system status

### Model Management
- `GET /api/models` - List available models
- `POST /api/models/pull` - Pull new models

## Example Queries

### Basic Queries
- "How many orders do I have?"
- "Show me products under $50"
- "List top 10 customers"
- "What's my total revenue this month?"

### Analytics
- "Compare sales between last month and this month"
- "Show me sales trends by category"
- "What's the average order value?"
- "Which products are low in stock?"

### Complex Queries
- "Find customers who haven't ordered in 30 days"
- "Show me best-selling products in electronics category"
- "What's the order fulfillment rate this week?"

## Query Processing Flow

1. **Input Sanitization**: Clean and validate user input
2. **Intent Classification**: Identify query type using patterns or LLM
3. **Template Matching**: Try to use optimized templates first
4. **LLM Generation**: Fall back to LLM for complex queries
5. **Pipeline Validation**: Ensure security and correctness
6. **Execution**: Run against MongoDB with timeouts
7. **Response Formatting**: Return results with summaries

## Configuration

Key settings in `.env`:

```env
# Models
INTENT_MODEL=mistral:7b-instruct    # For intent classification
PIPELINE_MODEL=codellama:7b         # For pipeline generation

# Features
USE_TEMPLATES_FIRST=true            # Prefer templates over LLM
USE_HYBRID_INTENT=true              # Use hybrid classification
ENABLE_QUERY_LOGGING=true           # Log all queries

# Limits
MAX_QUERY_TIMEOUT=30                # Query timeout in seconds
MAX_RESULT_LIMIT=1000               # Maximum results
```

## Security

- **Input Validation**: All user inputs are sanitized
- **Pipeline Validation**: Forbidden operations blocked
- **Rate Limiting**: Configurable timeouts
- **Result Limiting**: Automatic result set limits

## Using Existing MongoDB Data

This system is designed to work with your existing MongoDB database from the `mcptestwithmodel` project. It reads from the same collections:

- `products` - Product catalog
- `customers` - Customer information
- `orders` - Order transactions
- `inventory` - Stock levels

No data migration needed - just point to your existing MongoDB instance in the `.env` file.

## Development

### Running Tests
```bash
pytest tests/
```

### Adding New Templates
Edit `app/services/templates.py` to add optimized query templates.

### Custom Intent Patterns
Modify `app/services/intent_classifier.py` to add new pattern matching rules.

## Troubleshooting

### Ollama Connection Issues
- Ensure Ollama is running: `ollama serve`
- Check if models are downloaded: `ollama list`
- The system will automatically fall back to CLI if HTTP fails

### MongoDB Connection
- Verify connection string in `.env`
- Check if MongoDB is running: `docker-compose ps`
- Ensure database and collections exist

### Slow Queries
- Reduce `MAX_QUERY_TIMEOUT` for faster failures
- Add indexes to frequently queried fields
- Use templates instead of LLM when possible

## License

MIT
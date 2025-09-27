# Production Optimization Plan: Current vs Target Implementation

## 🔴 CRITICAL GAPS IN CURRENT IMPLEMENTATION

### 1. **System Prompt Not Used** ❌
**Current:** Schema passed in every user prompt
```python
# Current (inefficient)
prompt = f"SCHEMA: {schema}... Query: {question}"
```

**Target:** System prompt with persistent schema
```python
# Should be
system_prompt = "You are MongoDB expert. Schema: {schema}"
user_prompt = "Query: {question}"  # Much smaller!
```

### 2. **Two LLM Calls** ❌
**Current Flow:**
1. Call 1: Generate pipeline (20s)
2. Call 2: Generate natural language (20s)
Total: 40-60s

**Target:** Single LLM call
```json
{
  "pipeline": [...],
  "natural_answer_template": "Your sales were {total_sales}"
}
```
Total: 10-15s

### 3. **No Template Bypass** ❌
**Current:** Every query goes to LLM
**Target:** Common queries use templates directly (instant response)

### 4. **Full Schema Always Sent** ❌
**Current:** All 103 collections sent every time
**Target:** Only relevant collections based on intent

### 5. **No Caching** ❌
**Current:** Same query = full reprocessing
**Target:** Cache results for repeated queries

## 📋 IMPLEMENTATION ROADMAP

### Phase 1: System Prompt Implementation
```python
class QueryBuilder:
    def __init__(self):
        self.system_prompt = self._build_system_prompt()

    def _build_system_prompt(self):
        schema = schema_manager.get_formatted_schema()
        return f"""
        You are a MongoDB analytics expert.
        Database schema: {schema}

        For each query, return JSON:
        {{
          "pipeline": [...],
          "answer_template": "Natural language with {placeholders}"
        }}
        """
```

### Phase 2: Single LLM Call
```python
async def generate_query_and_answer(question: str, shop_id: int):
    # One call, two outputs
    response = await llm.generate(
        system=self.system_prompt,
        user=f"Shop {shop_id}: {question}"
    )

    result = json.loads(response)
    pipeline = result["pipeline"]
    template = result["answer_template"]

    # Execute and fill template
    data = await mongodb.execute(pipeline)
    answer = template.format(**data)

    return answer  # <15s total
```

### Phase 3: Template Registry
```python
TEMPLATE_QUERIES = {
    "total_sales_yesterday": {
        "patterns": ["total sales yesterday", "yesterday's revenue"],
        "pipeline": [
            {"$match": {"shop_id": "{shop_id}", "date": "{yesterday}"}},
            {"$group": {"_id": None, "total": {"$sum": "$amount"}}}
        ],
        "answer": "Your total sales yesterday were ${total}"
    },
    "active_products_count": {
        "patterns": ["total active products", "how many active products"],
        "pipeline": [
            {"$match": {"shop_id": "{shop_id}", "status": "active"}},
            {"$count": "count"}
        ],
        "answer": "You have {count} active products"
    }
}

def check_template_match(question):
    for key, template in TEMPLATE_QUERIES.items():
        if any(pattern in question.lower() for pattern in template["patterns"]):
            return template
    return None
```

### Phase 4: Smart Schema Context
```python
INTENT_TO_COLLECTIONS = {
    "sales": ["orders", "order_items"],
    "products": ["products", "inventory"],
    "customers": ["customers", "orders"],
    "inventory": ["inventory", "products"]
}

def get_relevant_schema(intent):
    collections = INTENT_TO_COLLECTIONS.get(intent, [])
    return extract_schema_for_collections(collections)
```

### Phase 5: Caching Layer
```python
import hashlib
from datetime import datetime, timedelta

class QueryCache:
    def __init__(self):
        self.cache = {}  # In production, use Redis

    def get_cache_key(self, shop_id, question, date=None):
        # Include date for time-sensitive queries
        if not date:
            date = datetime.now().date()

        key = f"{shop_id}_{question}_{date}"
        return hashlib.md5(key.encode()).hexdigest()

    def get(self, shop_id, question):
        key = self.get_cache_key(shop_id, question)
        if key in self.cache:
            entry = self.cache[key]
            if entry['expires'] > datetime.now():
                return entry['answer']
        return None

    def set(self, shop_id, question, answer, ttl=3600):
        key = self.get_cache_key(shop_id, question)
        self.cache[key] = {
            'answer': answer,
            'expires': datetime.now() + timedelta(seconds=ttl)
        }
```

## 🚀 OPTIMIZED PRODUCTION FLOW

```python
async def handle_chat_query(shop_id: int, question: str):
    # 1. Check cache
    cached = cache.get(shop_id, question)
    if cached:
        return cached  # <100ms

    # 2. Check templates
    template = check_template_match(question)
    if template:
        answer = await execute_template(template, shop_id)
        cache.set(shop_id, question, answer)
        return answer  # <1s

    # 3. Classify intent (lightweight)
    intent = classify_intent(question)  # <500ms

    # 4. Get relevant schema only
    relevant_schema = get_relevant_schema(intent)

    # 5. Single LLM call with system prompt
    result = await llm_generate_with_system(
        system_prompt=build_system_prompt(relevant_schema),
        user_prompt=question,
        shop_id=shop_id
    )

    # 6. Validate, execute, format
    pipeline = validate_pipeline(result['pipeline'])
    data = await mongodb.execute(pipeline)
    answer = result['template'].format(**data)

    # 7. Cache and return
    cache.set(shop_id, question, answer)
    return answer  # <15s for complex queries
```

## 📈 PERFORMANCE COMPARISON

| Query Type | Current | Optimized | Improvement |
|------------|---------|-----------|-------------|
| Cached/Repeat | 50-60s | <100ms | 600x faster |
| Template Match | 50-60s | <1s | 50x faster |
| Simple Query | 50-60s | 5-10s | 5-10x faster |
| Complex Query | 50-60s | 10-15s | 3-4x faster |

## 🎯 PRIORITY IMPLEMENTATION ORDER

1. **Day 1:** System prompt (immediate 30% improvement)
2. **Day 2:** Single LLM call (reduce to <20s)
3. **Day 3:** Template registry (instant for common queries)
4. **Day 4:** Caching layer (instant for repeats)
5. **Day 5:** Smart schema context (further optimization)

## 💡 KEY INSIGHTS

### Why Current Implementation is Slow:
- Schema in every prompt (huge context)
- Two separate LLM calls
- No caching
- No template shortcuts
- Full schema even for simple queries

### Production Requirements Met:
✅ Multi-tenant safety (shop_id filtering)
✅ Natural language responses
✅ Schema accuracy
❌ Speed (<5s for common queries)
❌ Scalability (caching)
❌ Cost efficiency (too many LLM calls)

## 🔧 QUICK WINS (Can implement now)

1. **Add system prompt** - 1 hour work, 30% speed gain
2. **Template for top 10 queries** - 2 hours, instant response
3. **Simple in-memory cache** - 1 hour, huge impact
4. **Reduce schema size** - 30 min, 20% speed gain

## CONCLUSION

Current implementation: **Proof of Concept** ✅
Production readiness: **Needs optimization** ⚠️

The architecture is correct but needs these optimizations for production scale.
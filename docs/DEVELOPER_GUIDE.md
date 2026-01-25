# Developer Guide

Quick reference for developers arbejder med Randers News systemet.

## Getting Started

### Setup

```bash
npm run setup          # One-time setup
npm run dev            # Daily development
```

### Verify It Works

1. Open http://localhost:5173 - Frontend should load
2. Open http://localhost:8000/docs - Swagger API docs
3. Click "Start Scraping" button or call API endpoint
4. Select an article and try generating backlinks

---

## Common Tasks

### 1. Generate Backlinks for an Article

**Via Frontend:**
1. Click article card to open modal
2. Click "🤖 OpenAI" or "✨ Gemini"
3. Wait for generation
4. See results in modal

**Via API:**
```bash
curl -X POST http://localhost:8000/api/news/2025/12/article-slug.json/backlinks?provider=openai
```

**Via Python:**
```python
import requests

response = requests.post(
    'http://localhost:8000/api/news/2025/12/article-slug.json/backlinks',
    params={'provider': 'openai'}
)
backlinks = response.json()['backlinks']
```

### 2. List All News

**Via API:**
```bash
# All articles
curl http://localhost:8000/api/news

# Specific year
curl http://localhost:8000/api/news?year=2025

# Specific year and month
curl http://localhost:8000/api/news?year=2025&month=12
```

### 3. Get Article Stats

```bash
curl http://localhost:8000/api/news/stats
```

Returns total articles and breakdown by year/month.

### 4. Read a Specific Article

```bash
curl http://localhost:8000/api/news/2025/12/article-slug.json
```

### 5. Test Backlink Generation Locally

```python
# backend/test_backlinks.py
from backend.openai_service import OpenAIBacklinkService
from backend.models import NewsArticle

service = OpenAIBacklinkService()

# Test with sample article
backlinks = service.generate_backlinks(
    article_title="Test Article",
    article_teaser="Test teaser",
    article_content="# Test content\n\nThis is a test article about sports in Randers."
)

for bl in backlinks:
    print(f"- {bl.anchor_text}: {bl.url}")
```

---

## File Structure Quick Reference

```
backend/
├── main.py                    ← API endpoints
├── models.py                  ← Data structures
├── config.py                  ← Environment variables
├── openai_service.py          ← OpenAI integration
├── gemini_service.py          ← Gemini integration
├── scraper.py, page_scraper.py, sitemap_scraper.py
├── prompts/
│   └── backlink_generation.md ← AI prompt
└── requirements.txt           ← Python dependencies

frontend/
├── src/
│   ├── App.jsx                ← Main component
│   ├── App.css                ← Styles
│   └── main.jsx, index.css
├── index.html
├── vite.config.js
└── package.json

data/
├── news/
│   ├── 2025/
│   │   ├── 01/
│   │   │   ├── article1.json
│   │   │   └── article2.json
│   │   └── 12/
│   │       └── article3.json
│   └── 2026/
│       └── 01/
│           └── article4.json
└── pages/                     ← Scraped pages

docs/
├── BACKLINKS.md               ← Backlink guide
├── API.md                     ← API reference
└── ARCHITECTURE.md            ← System design
```

---

## Key Concepts

### Backlink Generation Process

1. **Extract Article Data**
   - Read `content_markdown` from JSON file
   - Get `title` and `teaser`

2. **Format Prompt**
   - Load template from `backend/prompts/backlink_generation.md`
   - Replace placeholders with article data

3. **Call AI**
   - OpenAI: Direct API call to GPT-5.1
   - Gemini: API call with Google Search tool enabled

4. **Parse Response**
   - Extract JSON from AI response
   - Look for `backlinks` array

5. **Validate**
   - Check all URLs are on *.randers.dk domain
   - Filter out invalid entries

6. **Save**
   - Update article JSON with backlinks
   - Add timestamp and provider name

### Frontend State Management

```javascript
// Main states
const [articles, setArticles] = useState([])        // All articles
const [selectedArticle, setSelectedArticle] = useState(null) // In modal
const [selectedYear, setSelectedYear] = useState(null)      // Filter
const [selectedMonth, setSelectedMonth] = useState(null)    // Filter

// Backlink-specific
const [backlinkLoading, setBacklinkLoading] = useState({})  // { articleId: ['openai', 'gemini'] }
const [comparisonResults, setComparisonResults] = useState({}) // { articleId: { openai: {...}, gemini: {...} } }
```

### Backend Services

```python
# OpenAI Service
service = OpenAIBacklinkService()
backlinks = service.generate_backlinks(title, teaser, content)
service.save_backlinks_to_article(year, month, filename, backlinks)

# Gemini Service (with Google Search)
service = GeminiBacklinkService()
backlinks = service.generate_backlinks(title, teaser, content)
service.save_backlinks_to_article(year, month, filename, backlinks)
```

---

## Debugging

### Check Logs

**Terminal 1 (Frontend):**
```
Browser console (F12)
- Check for API errors
- Check React warnings
```

**Terminal 2 (Backend):**
```
npm run dev output
- Check for API errors
- Check for backlink generation errors
- Check for file I/O errors
```

### Test Endpoints

```bash
# Check if backend is running
curl http://localhost:8000/docs

# Test backlink generation
curl -X POST http://localhost:8000/api/news/2025/12/artikel.json/backlinks \
  -H "Content-Type: application/json"

# If error, check:
# 1. File exists: data/news/2025/12/artikel.json
# 2. Environment variables: OPENAI_API_KEY, GEMINI_API_KEY
# 3. Article has content_markdown field
```

### Common Issues

| Problem | Solution |
|---------|----------|
| "Article not found" | Verify file exists in `data/news/YYYY/MM/` |
| "OPENAI_API_KEY not found" | Add to `.env` file |
| "Invalid response format" | Check API key is valid, try again |
| Slow Gemini generation | Normal - uses Google Search, can be 2-5x slower |
| Backlinks missing URLs | Some might be filtered out if not *.randers.dk |

---

## Making Changes

### Add a New API Endpoint

**1. Add to backend/main.py:**
```python
@app.get("/api/new-endpoint")
def new_endpoint():
    """Description of what this does."""
    return {"status": "success"}
```

**2. Frontend calls it:**
```javascript
const response = await fetch('http://localhost:8000/api/new-endpoint')
const data = await response.json()
```

### Modify Backlink Prompt

**1. Edit backend/prompts/backlink_generation.md**
- Add new instructions
- Change quality criteria
- Update examples

**2. Backlinks will reflect changes on next generation**

### Add a New Article Field

**1. Update data model in backend/models.py:**
```python
class NewsArticle(BaseModel):
    # ... existing fields ...
    new_field: Optional[str] = None
```

**2. Update JSON files to include the field**

**3. Update frontend to display (if needed)**

---

## Testing Backlinks

### Manual Verification

1. Generate backlinks for an article
2. For each backlink:
   - Click the URL - does it load?
   - Is it on randers.dk domain?
   - Is the anchor text readable?
   - Does the description make sense?

### Batch Testing

```python
# Test backlinks on multiple articles
import os
import json
from backend.openai_service import OpenAIBacklinkService

service = OpenAIBacklinkService()
data_dir = Path('data/news')

for year_dir in data_dir.iterdir():
    for month_dir in year_dir.iterdir():
        for article_file in month_dir.glob('*.json'):
            with open(article_file) as f:
                article = json.load(f)
            
            # Skip if already has backlinks
            if article.get('backlinks'):
                continue
            
            try:
                backlinks = service.generate_backlinks(
                    article['title'],
                    article.get('teaser', ''),
                    article['content_markdown']
                )
                print(f"✓ {article['title']}: {len(backlinks)} backlinks")
            except Exception as e:
                print(f"✗ {article['title']}: {e}")
```

---

## Performance Tips

### Frontend

- Filter by year/month to reduce articles shown
- Backlinks render in modal, not inline
- Use browser DevTools to check for warnings

### Backend

- Backlink generation is on-demand (fast after first call)
- Gemini will be slower than OpenAI
- File I/O is direct (simple but slower than DB at scale)

### Scaling

If performance becomes an issue:
- [ ] Add database (SQLite → PostgreSQL)
- [ ] Add caching layer (Redis)
- [ ] Use background jobs (Celery)
- [ ] Implement pagination
- [ ] Add search index (Elasticsearch)

---

## Environment & Config

### Required Environment Variables

```env
OPENAI_API_KEY=sk-proj-...     # Get from https://platform.openai.com/api-keys
GEMINI_API_KEY=AIzaSy...       # Get from https://aistudio.google.com/app/apikey
```

### Optional

```env
OPENAI_MODEL=gpt-5.1                      # Default model
GEMINI_MODEL=gemini-3-pro-preview         # Default model
BACKLINK_PROVIDER=openai                  # Default provider
```

---

## Resources

- [API Reference](API.md)
- [Backlink Guide](BACKLINKS.md)
- [Architecture](ARCHITECTURE.md)
- [OpenAI API Docs](https://platform.openai.com/docs)
- [Google Genai Docs](https://ai.google.dev/tutorials/python_quickstart)

---

## Contributing

### Code Style

- **Python:** Follow PEP 8
- **JavaScript:** Use modern ES6+
- **Comments:** Add docstrings/comments for complex logic

### Testing

- Test backlinks manually before committing
- Verify API endpoints work
- Check file I/O operations

### Commit Messages

```
feat: Add new backlink provider
fix: Resolve URL validation issue
docs: Update backlink guide
```

---

## Quick Checklist

- [ ] `.env` file created with API keys
- [ ] `npm run setup` completed
- [ ] `npm run dev` running both servers
- [ ] Frontend loads at http://localhost:5173
- [ ] Backend docs at http://localhost:8000/docs
- [ ] Can generate backlinks successfully
- [ ] Comparison view shows both providers

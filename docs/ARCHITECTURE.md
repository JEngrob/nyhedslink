# System Architecture

Komplet dokumentation af Randers News systemets arkitektur, data flow, og komponenter.

## High Level Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                         Frontend (React + Vite)                     │
│  - Browse nyheder                                                   │
│  - Filter efter år/måned                                            │
│  - Læs artikel i modal                                              │
│  - Generer backlinks (OpenAI/Gemini)                                │
│  - Sammenlign backlinks side-by-side                                │
│  Port: 5173                                                         │
└──────────────────────────────┬──────────────────────────────────────┘
                               │
                    REST API (JSON over HTTP)
                               │
┌──────────────────────────────┴──────────────────────────────────────┐
│                  Backend (FastAPI - Python)                          │
│  - API endpoints                                                     │
│  - File I/O                                                          │
│  - Backlink generation services                                      │
│  - Validation & filtering                                            │
│  Port: 8000                                                          │
└──────────────────────────────┬──────────────────────────────────────┘
                               │
              ┌────────────────┼────────────────┐
              │                │                │
        ┌─────┴──────┐  ┌──────┴──────┐  ┌─────┴──────┐
        │ OpenAI API │  │ Gemini API  │  │ File System│
        │  (GPT-5.1) │  │ (w/ Search) │  │ (JSON)     │
        └────────────┘  └─────────────┘  └────────────┘
```

---

## Directory Structure

```
nyhedslink/
├── backend/
│   ├── __init__.py
│   ├── main.py                           # FastAPI app + endpoints
│   ├── models.py                         # Data models (Pydantic)
│   ├── config.py                         # Configuration
│   ├── requirements.txt                  # Python dependencies
│   ├── scraper.py                        # News scraper (sitemap)
│   ├── page_scraper.py                   # Page crawler
│   ├── sitemap_scraper.py                # Sitemap parser
│   ├── openai_service.py                 # OpenAI backlink service
│   ├── gemini_service.py                 # Gemini backlink service
│   └── prompts/
│       └── backlink_generation.md        # AI prompt template
│
├── frontend/
│   ├── package.json
│   ├── vite.config.js
│   ├── index.html
│   └── src/
│       ├── main.jsx                      # Entry point
│       ├── App.jsx                       # Main React component
│       ├── App.css                       # Styling
│       └── index.css                     # Global styles
│
├── data/
│   ├── news/                             # Scraped articles
│   │   └── YYYY/MM/{slug}.json
│   ├── pages/                            # Scraped pages
│   │   └── {category}/{slug}.json
│   └── pages_old/                        # Archived pages
│
├── docs/                                 # Documentation
│   ├── BACKLINKS.md                      # Backlink generation guide
│   ├── API.md                            # API reference
│   └── ARCHITECTURE.md                   # This file
│
├── scripts/
│   ├── reorganize_pages.py               # Utility scripts
│   └── update_news_metadata.py
│
├── package.json                          # Root npm config
├── README.md                             # Main readme
├── start-dev.js                          # Dev server launcher
├── start-prod.js                         # Prod server launcher
└── setup-python.js                       # Python setup
```

---

## Data Flow

### 1. Article Display Flow

```
User opens app
       ↓
React mounted → fetch /api/news/stats
       ↓
Display available years/months
       ↓
User selects year/month → fetch /api/news?year=2025&month=12
       ↓
Parse articles (sort by date)
       ↓
Display article list (card view)
       ↓
User clicks article → set selectedArticle state
       ↓
Modal opens with full article content
```

**Key State Variables:**
```javascript
const [articles, setArticles] = useState([])
const [stats, setStats] = useState(null)
const [selectedYear, setSelectedYear] = useState(null)
const [selectedMonth, setSelectedMonth] = useState(null)
const [selectedArticle, setSelectedArticle] = useState(null)
```

---

### 2. Backlink Generation Flow

```
User clicks "🤖 OpenAI" button
       ↓
Extract article ID (year/month/filename)
       ↓
POST /api/news/{year}/{month}/{filename}/backlinks?provider=openai
       ↓
Backend receives request
       ↓
Read article JSON from file system
       ↓
Extract: title, teaser, content_markdown
       ↓
Instantiate OpenAIBacklinkService
       ↓
service.generate_backlinks(title, teaser, content)
       ├─ Load prompt template
       ├─ Format with article data
       ├─ Call OpenAI API
       ├─ Parse JSON response
       ├─ Validate domain (*.randers.dk)
       └─ Return List[BacklinkSuggestion]
       ↓
service.save_backlinks_to_article(year, month, filename, backlinks)
       ├─ Read article JSON
       ├─ Add backlinks + timestamp
       └─ Write back to file
       ↓
Return backlinks in response
       ↓
Frontend receives response
       ↓
Store in comparisonResults state
       ↓
Refresh article data via fetchNews()
       ↓
Display backlinks in modal
```

**Key Frontend State:**
```javascript
const [backlinkLoading, setBacklinkLoading] = useState({})
// { articleId: ['openai'] } or { articleId: ['openai', 'gemini'] }

const [comparisonResults, setComparisonResults] = useState({})
// { articleId: { openai: { backlinks: [...], generatedAt: ... } } }
```

---

### 3. Backlink Comparison Flow

```
User clicks "🔄 Sammenlign begge"
       ↓
Simultaneously call:
  - POST /api/.../backlinks?provider=openai
  - POST /api/.../backlinks?provider=gemini
       ↓
Both services generate backlinks in parallel
       ↓
Responses come back at different times
       ↓
Frontend updates state as each arrives
       ↓
Modal shows comparison view:
  ┌────────────────┬────────────────┐
  │ 🤖 OpenAI      │ ✨ Gemini      │
  ├────────────────┼────────────────┤
  │ 3 backlinks    │ 3 backlinks    │
  │ ...            │ ...            │
  └────────────────┴────────────────┘
```

---

## Component Architecture

### Frontend

```
App (main component)
├── Header
│   ├── Title "Randers Nyheder"
│   └── Button "Start Scraping"
│
├── Sidebar
│   ├── Filter section
│   │   ├── Year selector
│   │   └── Month selector
│   └── Stats section
│       └── Total article count
│
├── Main Content
│   ├── Article list (cards)
│   │   └── For each article:
│   │       ├── Title
│   │       ├── Teaser
│   │       ├── Meta (dates)
│   │       ├── Buttons (backlinks, providers)
│   │       └── Link to original
│   │
│   └── Empty state (if no articles)
│
└── Modal (when article selected)
    ├── Article title + link
    ├── Teaser
    ├── Publication date
    ├── Full content (Markdown rendered)
    ├── Backlinks section
    │   ├── Generate buttons
    │   ├── Comparison view (if both generated)
    │   └── Saved backlinks (if exists)
    └── Meta footer (URL, dates)
```

### Backend

```
FastAPI Application
│
├── Middleware
│   ├── CORS (allow localhost)
│   └── UTF-8 charset header
│
├── Endpoints
│   ├── GET /api/news
│   │   └── ArticleService.list_news()
│   ├── GET /api/news/stats
│   │   └── ArticleService.get_stats()
│   ├── GET /api/news/{year}/{month}/{filename}
│   │   └── ArticleService.get_article()
│   ├── POST /api/news/{year}/{month}/{filename}/backlinks
│   │   ├── if provider == "gemini"
│   │   │   └── GeminiBacklinkService.generate_backlinks()
│   │   └── else
│   │       └── OpenAIBacklinkService.generate_backlinks()
│   ├── POST /api/scrape
│   │   └── NewsScraper.scrape_all()
│   ├── POST /api/scrape-pages
│   │   └── PageScraper.crawl_site()
│   └── POST /api/scrape-sitemap-pages
│       └── SitemapPageScraper.scrape_all_from_sitemap()
│
└── Services
    ├── OpenAIBacklinkService
    │   ├── load_prompt_template()
    │   ├── format_prompt()
    │   ├── generate_backlinks()
    │   ├── validate_randers_domain()
    │   ├── extract_json_from_response()
    │   └── save_backlinks_to_article()
    │
    ├── GeminiBacklinkService
    │   ├── (same methods as OpenAI)
    │   ├── (with Google Search integration)
    │   └── (with extended thinking)
    │
    ├── NewsScraper
    │   └── scrape_all(years)
    │
    ├── PageScraper
    │   └── crawl_site(max_pages)
    │
    └── SitemapPageScraper
        └── scrape_all_from_sitemap(max_pages, skip_news)
```

---

## Data Models

### Pydantic Models (backend/models.py)

```python
class BacklinkSuggestion(BaseModel):
    url: str
    description: str
    anchor_text: str

class NewsArticle(BaseModel):
    url: str
    title: str
    publication_date: Optional[str]
    teaser: Optional[str]
    content_markdown: str
    last_modified: Optional[str]
    scraped_at: str
    year: int
    month: int
    backlinks: Optional[List[BacklinkSuggestion]]
    backlinks_generated_at: Optional[str]
```

### JSON File Format (data/news/YYYY/MM/{slug}.json)

```json
{
  "url": "https://www.randers.dk/nyheder/...",
  "title": "Article title",
  "publication_date": "2025-12-15T10:30:00.000+01:00",
  "teaser": "Teaser text...",
  "content_html": "<h1>...</h1>",
  "content_markdown": "# Article\n...",
  "last_modified": "2025-12-15",
  "scraped_at": "2025-12-25T10:41:47.716008",
  "year": 2025,
  "month": 12,
  "backlinks": [
    {
      "url": "https://randers.dk/...",
      "description": "...",
      "anchor_text": "..."
    }
  ],
  "backlinks_generated_at": "2025-12-25T11:30:45.123456",
  "backlinks_provider": "openai"
}
```

---

## File I/O Operations

### Reading Article

```python
filepath = DATA_DIR / "2025" / "12" / "article-slug.json"
with open(filepath, 'r', encoding='utf-8') as f:
    article_data = json.load(f)
```

**Path resolution:**
- `DATA_DIR` = `{project_root}/data/news`
- Full path = `{project_root}/data/news/2025/12/article-slug.json`

### Writing Backlinks

```python
# Read existing
with open(filepath, 'r', encoding='utf-8') as f:
    article_data = json.load(f)

# Modify
article_data["backlinks"] = [bl.dict() for bl in backlinks]
article_data["backlinks_generated_at"] = datetime.now().isoformat()

# Write back
with open(filepath, 'w', encoding='utf-8') as f:
    json.dump(article_data, f, ensure_ascii=False, indent=2)
```

---

## API Flow Sequences

### Sequence 1: Load Homepage

```
┌─────────┐                              ┌─────────┐
│Frontend │                              │Backend  │
└────┬────┘                              └────┬────┘
     │                                        │
     │──── GET /api/news/stats ────────────>  │
     │                                  (read files)
     │  <──── {total, by_year_month} ────────│
     │                                        │
     │──── GET /api/news ────────────────────>│
     │                                  (read files)
     │  <──── {count, articles} ──────────────│
     │                                        │
     │ Display sidebar filters + article list │
     │                                        │
```

### Sequence 2: Generate Backlinks

```
┌─────────┐                              ┌─────────┐     ┌──────────┐
│Frontend │                              │Backend  │     │OpenAI API│
└────┬────┘                              └────┬────┘     └────┬─────┘
     │                                        │               │
     │──── POST /api/news/...../backlinks──>  │               │
     │          (?provider=openai)            │               │
     │                                  (read article)        │
     │                                  (load prompt)         │
     │                                  (format prompt)       │
     │                                        │               │
     │                                        │───────POST───>│
     │                                        │  (messages)   │
     │                                        │               │
     │                                        │  <──JSON─────│
     │                                        │               │
     │                                  (parse JSON)          │
     │                                  (validate domain)     │
     │                                  (save to file)        │
     │                                        │               │
     │  <─── {backlinks array} ───────────────│               │
     │                                        │               │
     │ Display in modal or comparison view    │               │
     │                                        │               │
```

### Sequence 3: Compare Backlinks

```
┌─────────┐                              ┌─────────┐
│Frontend │                              │Backend  │
└────┬────┘                              └────┬────┘
     │                                        │
     ├─ POST /api/news/...../backlinks?provider=openai ──>│
     │                                  (running...)
     │
     ├─ POST /api/news/...../backlinks?provider=gemini ──>│
     │                                  (running...)
     │
     │  <─ {openai backlinks} ───────────────│
     │  <─ {gemini backlinks} ───────────────│
     │
     │ Display comparison view (side-by-side)
     │
```

---

## Configuration & Environment

### Environment Variables (backend/config.py)

```python
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.1")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3-pro-preview")

BACKLINK_PROVIDER = os.getenv("BACKLINK_PROVIDER", "openai")
```

### .env File

```env
OPENAI_API_KEY=sk-proj-xxxxx...
OPENAI_MODEL=gpt-5.1

GEMINI_API_KEY=AIzaSyxxxx...
GEMINI_MODEL=gemini-3-pro-preview

BACKLINK_PROVIDER=openai
```

---

## External Services

### 1. OpenAI API

**Endpoint:** `https://api.openai.com/v1/chat/completions`

**Request:**
```python
response = client.chat.completions.create(
    model="gpt-5.1",
    messages=[
        {"role": "system", "content": "You are a SEO expert..."},
        {"role": "user", "content": "Formatted prompt with article data"}
    ],
    temperature=0.7,
    response_format={"type": "json_object"}
)
```

**Response:** JSON with backlinks

---

### 2. Google Gemini API

**Endpoint:** Via `google.genai` SDK

**Request:**
```python
response = client.models.generate_content(
    model="gemini-3-pro-preview",
    contents=prompt,
    config=GenerateContentConfig(
        system_instruction="...",
        tools=[Tool(google_search=GoogleSearch())],
        temperature=0.7,
        thinking_config=ThinkingConfig(thinking_level="LOW")
    )
)
```

**Response:** JSON with backlinks (found via Google Search)

---

## Performance Considerations

### Frontend

- **State Management:** React hooks (useState)
- **Rendering:** Article cards (virtualization possible)
- **API Calls:** Debounced filters, no polling
- **Modal:** Only one article displayed at a time

### Backend

- **File I/O:** Direct file system (simple, no database)
- **API Calls:** Sequential (could be parallelized)
- **Backlinks:** Generated on-demand (not cached)
- **Scraping:** Background threads (non-blocking)

### Optimizations

Mulige forbedringer:
- [ ] Cache backlinks (Redis)
- [ ] Batch backlink generation
- [ ] Pagination for large article lists
- [ ] Article search/full-text search
- [ ] Background job queue (Celery)
- [ ] Database (SQLite/PostgreSQL) instead of JSON files

---

## Error Handling

### Frontend

```javascript
try {
  const response = await fetch(url)
  if (!response.ok) {
    const error = await response.json()
    throw new Error(error.detail || `HTTP ${response.status}`)
  }
  const data = await response.json()
} catch (error) {
  console.error('Error:', error)
  alert(`Error: ${error.message}`)
}
```

### Backend

```python
try:
    # Generate backlinks
    backlinks = service.generate_backlinks(...)
except FileNotFoundError as e:
    raise HTTPException(status_code=404, detail=str(e))
except ValueError as e:
    raise HTTPException(status_code=400, detail=str(e))
except Exception as e:
    raise HTTPException(status_code=500, detail=str(e))
```

---

## Security Considerations

- **CORS:** Limited to localhost (5173, 3000)
- **Input:** File paths URL decoded (prevent directory traversal)
- **Validation:** Domain validation for backlinks (only randers.dk)
- **Keys:** API keys in .env (not committed)
- **No auth:** Public system (no authentication needed)

---

## Deployment

### Development

```bash
npm run dev
```

Runs both frontend (Vite) and backend (FastAPI) with live-reload.

### Production

```bash
npm run build           # Build React
npm run start           # Run backend only
```

Frontend assets served statically, or separate deployment.

---

## Testing

### Manual Testing

**Backlink generation:**
```bash
curl -X POST http://localhost:8000/api/news/2025/12/article.json/backlinks?provider=openai
```

**Compare providers:**
1. Generate with OpenAI
2. Generate with Gemini
3. Compare in UI

### Verification

- [ ] All backlinks are valid URLs
- [ ] All URLs are on randers.dk domain
- [ ] Anchor text is readable and clickable
- [ ] Descriptions are accurate
- [ ] Backlinks save to JSON file

---

## Future Architecture

Potential improvements:

1. **Database Layer**
   - Replace JSON with SQLite/PostgreSQL
   - Index articles for faster search
   - Track backlink history

2. **Caching**
   - Redis for backlink caching
   - Frontend cache control

3. **Queue System**
   - Celery for background jobs
   - Batch backlink generation

4. **Search**
   - Full-text search engine (Elasticsearch)
   - Advanced filters

5. **Analytics**
   - Track backlink quality
   - A/B test prompt variants
   - Provider performance metrics

6. **Admin Panel**
   - Manage articles
   - Review/edit backlinks
   - Configure system

7. **API Authentication**
   - API keys for external access
   - Rate limiting

---

## Technology Stack

| Component | Technology | Version |
|-----------|-----------|---------|
| **Frontend** | React | 18+ |
| | Vite | 5+ |
| | React Markdown | Latest |
| **Backend** | FastAPI | 0.104.1 |
| | Uvicorn | 0.24.0 |
| | Python | 3.8+ |
| **AI Providers** | OpenAI SDK | 2.0.0+ |
| | Google Genai SDK | 1.0.0+ |
| **Data** | JSON | - |
| | File System | - |
| **Markup** | Markdown | - |
| | HTML/CSS | - |

---

## Glossary

- **Backlink:** Inbound link fra artikel til anden side på samme domæne
- **Anchor Text:** Synlig tekst i et link
- **Sitemap:** XML fil med alle URLs på et website
- **Provider:** AI-service (OpenAI eller Gemini)
- **Comparison:** Side-by-side visning af resultater fra begge providers
- **Modal:** Popup vindue til fuldt artikelindhold
- **Slug:** URL-venlig version af artikel titel
- **Fragment:** Tekstdel af fil eller respons

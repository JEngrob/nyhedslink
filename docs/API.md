# API Reference

Komplet API dokumentation for Randers News Backend.

## Base URL

```
http://localhost:8000
```

**API Documentation (auto-generated):**
```
http://localhost:8000/docs
```

---

## News Endpoints

### GET /api/news

Hent alle nyheder eller filtrér efter år/måned.

#### Parameters

| Navn | Type | Beskrivelse | Required |
|------|------|-------------|----------|
| `year` | int | Filter efter år | Nej |
| `month` | int | Filter efter måned (1-12) | Nej |

#### Eksempler

**Alle nyheder:**
```bash
curl http://localhost:8000/api/news
```

**Et specifikt år:**
```bash
curl http://localhost:8000/api/news?year=2025
```

**Et specifikt år og måned:**
```bash
curl http://localhost:8000/api/news?year=2025&month=12
```

#### Response (200 OK)

```json
{
  "count": 15,
  "articles": [
    {
      "url": "https://www.randers.dk/nyheder/...",
      "title": "Artikel titel",
      "publication_date": "2025-12-15T10:30:00.000+01:00",
      "teaser": "Manchet tekst...",
      "content_markdown": "# Markdown indhold...",
      "last_modified": "2025-12-15",
      "scraped_at": "2025-12-25T10:41:47.716008",
      "year": 2025,
      "month": 12,
      "backlinks": [
        {
          "url": "https://randers.dk/...",
          "description": "Beskrivelse...",
          "anchor_text": "Linktekst"
        }
      ],
      "backlinks_generated_at": "2025-12-25T11:30:45.123456",
      "backlinks_provider": "openai"
    }
  ]
}
```

**Noter:**
- Artikler sorteres efter `publication_date` (nyeste først)
- `backlinks` er `null` hvis ikke genereret
- Returnerer alle matchende artikler

---

### GET /api/news/stats

Hent statistik over scrapede nyheder.

#### Eksempel

```bash
curl http://localhost:8000/api/news/stats
```

#### Response (200 OK)

```json
{
  "total_articles": 342,
  "by_year_month": {
    "2025": {
      "01": 25,
      "02": 28,
      "03": 30,
      "12": 31,
      "total": 200
    },
    "2026": {
      "01": 142,
      "total": 142
    }
  }
}
```

---

### GET /api/news/{year}/{month}/{filename}

Hent en specifik artikel.

#### Path Parameters

| Navn | Type | Beskrivelse |
|------|------|-------------|
| `year` | int | Artikel år |
| `month` | int | Artikel måned |
| `filename` | str | Filnavn (URL encoded hvis nødvendigt) |

#### Eksempler

```bash
# Enkel fil
curl http://localhost:8000/api/news/2025/12/artikel-titel.json

# Med special characters (URL encoded)
curl http://localhost:8000/api/news/2025/12/artikel-med-%C3%A5%C3%A6%C3%B8.json
```

#### Response (200 OK)

```json
{
  "url": "https://www.randers.dk/nyheder/artikel-titel/",
  "title": "Artikel titel",
  "publication_date": "2025-12-15T10:30:00.000+01:00",
  "teaser": "Manchet tekst...",
  "content_markdown": "# Markdown indhold...",
  "content_html": "<h1>HTML indhold...</h1>",
  "last_modified": "2025-12-15",
  "scraped_at": "2025-12-25T10:41:47.716008",
  "year": 2025,
  "month": 12,
  "backlinks": null,
  "backlinks_generated_at": null
}
```

#### Error Responses

**404 Not Found:**
```json
{
  "detail": "Article not found"
}
```

---

### POST /api/news/{year}/{month}/{filename}/backlinks

Generer backlinks for en artikel.

#### Path Parameters

| Navn | Type | Beskrivelse |
|------|------|-------------|
| `year` | int | Artikel år |
| `month` | int | Artikel måned |
| `filename` | str | Filnavn |

#### Query Parameters

| Navn | Type | Beskrivelse | Default |
|------|------|-------------|---------|
| `provider` | str | `"openai"` eller `"gemini"` | `BACKLINK_PROVIDER` env var |

#### Eksempler

```bash
# Med OpenAI
curl -X POST http://localhost:8000/api/news/2025/12/artikel.json/backlinks?provider=openai

# Med Gemini
curl -X POST http://localhost:8000/api/news/2025/12/artikel.json/backlinks?provider=gemini

# Brug default provider
curl -X POST http://localhost:8000/api/news/2025/12/artikel.json/backlinks
```

#### Response (200 OK)

```json
{
  "status": "success",
  "provider": "openai",
  "message": "Generated 3 backlinks using openai",
  "backlinks": [
    {
      "url": "https://randers.dk/borger/fritid/idraet/",
      "description": "Randers Kommunes idrætssider med oversigt over alle lokale idrætsforeninger og begivenheder.",
      "anchor_text": "Se alle lokale idrætsforeninger og kommende events"
    },
    {
      "url": "https://randers.dk/randers-talent-og-elite/",
      "description": "Randers Talent & Elite hjælper talenter med at udvikle sig og organiserer årlige idrætspriser.",
      "anchor_text": "Læs om Randers Talent & Elite talentudviklingsprogram"
    },
    {
      "url": "https://naturcenter.randers.dk/",
      "description": "Naturcenteret tilbyder aktiviteter for hele familien inden for natur og miljø.",
      "anchor_text": "Besøg Naturcenteret og oplev naturaktiviteter"
    }
  ]
}
```

#### Error Responses

**404 Not Found:**
```json
{
  "detail": "Article not found"
}
```

**400 Bad Request:**
```json
{
  "detail": "Article missing required fields"
}
```

**400 Bad Request (Invalid Provider):**
```json
{
  "detail": "Invalid provider: xyz. Use 'openai' or 'gemini'."
}
```

**500 Internal Server Error:**
```json
{
  "detail": "Error generating backlinks: [error message]"
}
```

---

## Scraping Endpoints

### POST /api/scrape

Start scraping nyheder fra sitemap.

#### Query Parameters

| Navn | Type | Beskrivelse | Default |
|------|------|-------------|---------|
| `years` | str | Komma-separerede år (f.eks. "2024,2025,2026") | "2025" |

#### Eksempler

```bash
# Scrape kun 2025 (default)
curl -X POST http://localhost:8000/api/scrape

# Scrape multiple år
curl -X POST http://localhost:8000/api/scrape?years=2024,2025,2026

# Scrape bare 2026
curl -X POST http://localhost:8000/api/scrape?years=2026
```

#### Response (200 OK)

```json
{
  "status": "success",
  "message": "Scraping completed for years: 2025",
  "results": {
    "scraped": 45,
    "failed": 2,
    "skipped": 5,
    "updated": 3
  }
}
```

#### Error Responses

**400 Bad Request:**
```json
{
  "detail": "Invalid years parameter: [error]"
}
```

**500 Internal Server Error:**
```json
{
  "detail": "Scraping failed: [error message]"
}
```

---

### POST /api/scrape-pages

Start scraping af alle Randers-sider (ikke nyheder).

#### Query Parameters

| Navn | Type | Beskrivelse | Default |
|------|------|-------------|---------|
| `max_pages` | int | Max antal sider at crawle | 1000 |

#### Eksempel

```bash
curl -X POST http://localhost:8000/api/scrape-pages?max_pages=500
```

#### Response (200 OK)

```json
{
  "status": "started",
  "message": "Page crawling started in background (max 500 pages). Check logs for progress.",
  "save_location": "data/pages/"
}
```

**Noter:**
- Scraping kører i baggrund (ikke blocking)
- Check logs for progress
- Sider gemmes i `data/pages/` directory

---

### POST /api/scrape-sitemap-pages

Start scraping af alle sider fra sitemap.xml (mere komplet end link-crawling).

#### Query Parameters

| Navn | Type | Beskrivelse | Default |
|------|------|-------------|---------|
| `max_pages` | int | Max antal sider at scrape | 8000 |

#### Eksempel

```bash
curl -X POST http://localhost:8000/api/scrape-sitemap-pages?max_pages=5000
```

#### Response (200 OK)

```json
{
  "status": "started",
  "message": "Sitemap page scraping started in background (max 5000 pages). Check logs for progress.",
  "save_location": "data/pages/"
}
```

---

## Data Models

### Article

```json
{
  "url": "string",
  "title": "string",
  "publication_date": "string (ISO 8601)",
  "teaser": "string (optional)",
  "content_html": "string",
  "content_markdown": "string",
  "last_modified": "string (YYYY-MM-DD)",
  "scraped_at": "string (ISO 8601)",
  "year": "integer",
  "month": "integer",
  "backlinks": [
    {
      "url": "string",
      "description": "string",
      "anchor_text": "string"
    }
  ],
  "backlinks_generated_at": "string (ISO 8601, optional)",
  "backlinks_provider": "string (openai|gemini, optional)"
}
```

### BacklinkSuggestion

```json
{
  "url": "string",
  "description": "string",
  "anchor_text": "string"
}
```

---

## HTTP Status Codes

| Code | Beskrivelse |
|------|-------------|
| 200 | OK - Anmodning lykkedes |
| 400 | Bad Request - Ugyldig parameter |
| 404 | Not Found - Ressource ikke fundet |
| 500 | Internal Server Error - Server fejl |

---

## Authentication

Ingen authentication krævet på denne version.

---

## Rate Limiting

Ingen rate limiting implementeret.

---

## CORS

CORS er enabled for:
- `http://localhost:3000`
- `http://localhost:5173`

---

## Content Encoding

Alle JSON responses har `charset=utf-8` for at supportere danske tegn (æ, ø, å).

---

## Fejlhåndtering

### Eksempel: Fejl ved backlink generation

**Request:**
```bash
curl -X POST http://localhost:8000/api/news/2099/12/artikel.json/backlinks
```

**Response:**
```json
{
  "detail": "Article not found"
}
```

### Eksempel: Fejl ved invalid provider

**Request:**
```bash
curl -X POST http://localhost:8000/api/news/2025/12/artikel.json/backlinks?provider=invalid
```

**Response:**
```json
{
  "detail": "Invalid provider: invalid. Use 'openai' or 'gemini'."
}
```

---

## Testing

### Med cURL

```bash
# Hent alle nyheder
curl http://localhost:8000/api/news

# Hent statistik
curl http://localhost:8000/api/news/stats

# Generer backlinks
curl -X POST http://localhost:8000/api/news/2025/12/artikel.json/backlinks?provider=openai
```

### Med Python

```python
import requests

# Hent nyheder
response = requests.get('http://localhost:8000/api/news?year=2025')
articles = response.json()

# Generer backlinks
response = requests.post(
    'http://localhost:8000/api/news/2025/12/artikel.json/backlinks',
    params={'provider': 'openai'}
)
backlinks = response.json()
```

### Med JavaScript/Fetch

```javascript
// Hent nyheder
const response = await fetch('http://localhost:8000/api/news?year=2025');
const articles = await response.json();

// Generer backlinks
const response = await fetch(
  'http://localhost:8000/api/news/2025/12/artikel.json/backlinks?provider=openai',
  { method: 'POST' }
);
const result = await response.json();
```

---

## Endpoints Summary

| Method | Endpoint | Beskrivelse |
|--------|----------|-------------|
| GET | `/api/news` | Hent alle nyheder |
| GET | `/api/news/stats` | Hent statistik |
| GET | `/api/news/{year}/{month}/{filename}` | Hent specifik artikel |
| POST | `/api/news/{year}/{month}/{filename}/backlinks` | Generer backlinks |
| POST | `/api/scrape` | Start scraping nyheder |
| POST | `/api/scrape-pages` | Start page crawling |
| POST | `/api/scrape-sitemap-pages` | Start sitemap scraping |

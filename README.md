# Randers News Scraper

Webapplikation til at scrape og gemme nyheder fra Randers kommunes hjemmeside, med AI-drevet backlink-generation vha. Google Gemini 3 Pro.

## 🚀 Quick Start

**Første gang:**
```bash
npm run setup
```

**Udvikling (hver dag):**
```bash
npm run dev
```

Det var det! Besøg http://localhost:5173 i din browser.

## 🎯 Features

- 📰 **Browse nyheder** - Filtrér efter år og måned
- ✨ **AI Backlink Generation** - Generer automatiske links med Google Gemini 3 Pro
  - **Interne links** - Relevante sider fra Randers.dk (lokale data)
  - **Eksterne links** - Forslag til relevante eksterne websider (Google Search)
  - **Parallel generering** - Begge flows køres samtidigt for hurtigt resultat
- 📊 **Statistik** - Oversigt over scrapede nyheder
- 🔍 **Modal View** - Læs fuldt artikelindhold med Markdown rendering

## Adresser

- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:8000
- **API Dokumentation**: http://localhost:8000/docs

## Tilgængelige npm kommandoer

```bash
npm run setup       # Installér Python + npm packages (kun første gang)
npm run dev         # Start begge servere med live-reload
npm run build       # Build frontend til produktion
npm run start       # Start kun backend server (produktion)
npm run install-all # Geninstallér alt
npm run lint        # Tjek frontend-kode
npm run preview     # Forhåndsvis built frontend
```

## 📚 Dokumentation

Se dedikerede dokumentations-filer for dybere information:

- **[docs/BACKLINKS.md](docs/BACKLINKS.md)** - Backlink-generation guide
  - Hvordan systemet fungerer
  - OpenAI vs Gemini sammenligning
  - Prompt-template forklaring
  - Fejlfinding
  
- **[docs/API.md](docs/API.md)** - Komplet API reference
  - Alle endpoints
  - Query parameters & responses
  - cURL & JavaScript eksempler
  
- **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** - System arkitektur
  - Data flow diagrams
  - Component arkitektur
  - File I/O operationer

## Struktur

```
nyhedslink/
├── backend/                    # Python FastAPI backend
│   ├── main.py                # API endpoints
│   ├── models.py              # Data models (Pydantic)
│   ├── config.py              # Configuration
│   ├── openai_service.py      # OpenAI backlink service
│   ├── gemini_service.py      # Gemini backlink service
│   ├── scraper.py             # News scraper
│   ├── page_scraper.py        # Page crawler
│   ├── sitemap_scraper.py     # Sitemap parser
│   ├── requirements.txt       # Dependencies
│   └── prompts/
│       ├── backlink_generation.md       # AI prompt for interne links
│       └── external_backlink_generation.md  # AI prompt for eksterne links
│
├── frontend/                   # React + Vite frontend
│   ├── src/
│   │   ├── App.jsx            # Main React component
│   │   ├── main.jsx           # Entry point
│   │   ├── App.css            # Styling
│   │   └── index.css          # Global styles
│   ├── package.json
│   ├── vite.config.js
│   └── index.html
│
├── data/                       # Scrapede data
│   ├── news/YYYY/MM/          # Articles (*.json)
│   ├── pages/                 # Scraped pages
│   └── pages_old/             # Archived
│
├── docs/                       # Documentation
│   ├── BACKLINKS.md           # Backlink guide
│   ├── API.md                 # API reference
│   └── ARCHITECTURE.md        # System design
│
├── scripts/                    # Utility scripts
├── package.json               # Root npm config
├── README.md                  # This file
├── start-dev.js               # Dev launcher
├── start-prod.js              # Prod launcher
└── setup-python.js            # Python setup
```

## Data format

Nyheder gemmes som JSON-filer i `data/news/YYYY/MM/{slug}.json`

Hver artikel indeholder:
- `url` - Artikel URL
- `title` - Titel
- `publication_date` - Publiceringsdato
- `teaser` - Manchet tekst
- `content_html` - HTML indhold
- `content_markdown` - Markdown indhold
- `last_modified` - Senest opdateret fra sitemap
- `scraped_at` - Når den blev scrapet
- `backlinks` - Genererede interne backlinks (liste af {url, description, anchor_text})
- `backlinks_generated_at` - Når interne backlinks blev genereret
- `external_backlinks` - Genererede eksterne backlinks (liste af {url, description, anchor_text})
- `external_backlinks_generated_at` - Når eksterne backlinks blev genereret

## API Endpoints

### News
- `GET /api/news` - Hent alle/filtrerede nyheder
- `GET /api/news/stats` - Statistik
- `GET /api/news/{year}/{month}/{filename}` - Specifik artikel
- `POST /api/news/{year}/{month}/{filename}/backlinks` - Generer interne backlinks
- `POST /api/news/{year}/{month}/{filename}/external-backlinks` - Generer eksterne backlinks
- `POST /api/news/{year}/{month}/{filename}/backlinks-all` - Generer både interne og eksterne (parallel)

### Scraping
- `POST /api/scrape` - Start scraping nyheder
- `POST /api/scrape-pages` - Start page crawling
- `POST /api/scrape-sitemap-pages` - Start sitemap scraping

Se [docs/API.md](docs/API.md) for fuld dokumentation med eksempler.

## Backlink Generation

### Typer af Links

#### Interne Links (Randers.dk)
- Søges blandt lokalt scrapede randers.dk-sider
- Garanteret at eksistere (verificeret lokal data)
- Op til 5 links pr. artikel
- Vises under "Relevante sider fra Randers.dk"

#### Eksterne Links
- Søges på Google Search for relevante eksterne websider
- Max 3 links pr. artikel (kun meget høj relevans: 8+/10)
- Kan være kommercielle sites hvis de har stærk relation til nyheden
- Vises under "Forslag til eksterne links"

### Brug i Frontend

1. **Åbn en artikel** ved at klikke på artikel-kortet
2. **Generér links** ved at klikke på "✨ Generere links" knappen
3. **Se resultaterne**:
   - Interne links vises øverst
   - Eksterne links vises dernæst
   - Begge genereres parallelt for hurtig gennemførelse

### Brug via API

```bash
# Generer BÅDE interne og eksterne links (parallel execution)
curl -X POST http://localhost:8000/api/news/2026/01/artikel.json/backlinks-all

# Generer kun interne links
curl -X POST http://localhost:8000/api/news/2026/01/artikel.json/backlinks

# Generer kun eksterne links
curl -X POST http://localhost:8000/api/news/2026/01/artikel.json/external-backlinks
```

Se [docs/BACKLINKS.md](docs/BACKLINKS.md) for dybde guide.

## Miljøvariabler

Konfigurér følgende i `.env`:

```env
# OpenAI Configuration
OPENAI_API_KEY=sk-proj-xxxxx...
OPENAI_MODEL=gpt-5.1

# Google Gemini Configuration
GEMINI_API_KEY=AIzaSy...
GEMINI_MODEL=gemini-3-pro-preview

# Default backlink provider
BACKLINK_PROVIDER=openai  # eller "gemini"
```

## Teknologi Stack

- **Frontend:** React 18, Vite, React Markdown
- **Backend:** FastAPI, Python 3.8+
- **AI:** OpenAI SDK (2.0+), Google Genai SDK (1.0+)
- **Data:** JSON files, File system storage
- **Styling:** CSS3

## Requirements

- Node.js 16+
- Python 3.8+
- OpenAI API key (for backlink generation)
- Google Gemini API key (optional, for Gemini provider)

## Fejlfinding

Se [docs/BACKLINKS.md#fejlfinding](docs/BACKLINKS.md#fejlfinding) for løsninger på:
- Invalid response format
- Missing API keys
- Slow performance
- URL validation errors

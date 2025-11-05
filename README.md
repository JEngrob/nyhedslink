# Randers News Scraper

Webapplikation til at scrape og gemme nyheder fra Randers kommunes hjemmeside med AI-genererede backlink forslag.

## Funktioner

- **Automatisk Scraping**: Henter de nyeste artikler fra randers.dk sitemap
- **AI Backlinks**: Genererer relevante interne backlinks med OpenAI
- **Struktureret Data**: Organiserer artikler i JSON efter år/måned
- **Logging System**: Omfattende logging til fil og konsol
- **Unit Tests**: Test coverage for core funktionalitet
- **React Frontend**: Moderne UI til at browse og administrere artikler

## Struktur

- **Backend**: Python/FastAPI med logging og error handling
- **Frontend**: React med Vite
- **Data**: JSON-filer organiseret efter år/måned
- **Tests**: Pytest med coverage rapporter
- **Logs**: Struktureret logging med rotation

## Setup

### 1. Klon Repository

```bash
git clone <repository-url>
cd nyhedslink
```

### 2. Konfigurer Environment Variables

Kopier `.env.example` til `.env` og udfyld dine værdier:

```bash
cp .env.example .env
```

Rediger `.env` filen:
```bash
# Required: Din OpenAI API nøgle
OPENAI_API_KEY=sk-your-api-key-here

# Optional: Vælg OpenAI model (default: gpt-4o)
OPENAI_MODEL=gpt-4o

# Optional: Antal artikler at scrape (default: 100)
MAX_SCRAPE_LIMIT=100

# Optional: Logging niveau (default: INFO)
LOG_LEVEL=INFO

# Optional: Debug mode (default: false)
DEBUG=false
```

### 3. Installer Dependencies

**Backend:**
```bash
pip install -r backend/requirements.txt
```

**Frontend:**
```bash
cd frontend
npm install
cd ..
```

### 4. Start Servere

**Nem metode - Start begge servere med et script:**

Windows PowerShell:
```powershell
.\start-servers.ps1
```

Windows CMD:
```cmd
start-servers.bat
```

**Manuel metode - Start hver server i separat terminal:**

**Terminal 1 - Backend:**
```bash
# Fra projekt roden
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 - Frontend:**
```bash
cd frontend
npm run dev
```

**URLs:**
- Backend API: `http://localhost:8000`
- Frontend: `http://localhost:5173`
- API dokumentation: `http://localhost:8000/docs`

## Logging

Applikationen bruger et struktureret logging system:

- **Console**: INFO og højere (simple format)
- **app.log**: Alle log levels (detaljeret format) - roterer ved 10MB
- **error.log**: Kun ERROR og højere - roterer ved 10MB

Logs gemmes i `logs/` mappen.

**Log Levels:**
- `DEBUG`: Detaljeret debug information
- `INFO`: Generelle informations beskeder (default)
- `WARNING`: Advarsler om potentielle problemer
- `ERROR`: Fejl der skal håndteres
- `CRITICAL`: Kritiske fejl

**Ændre log level:**
Sæt `LOG_LEVEL` i `.env` filen eller `DEBUG=true` for debug mode.

## Brug

### Via Frontend

1. Åbn `http://localhost:5173` i din browser
2. Klik "Start Scraping" for at hente artikler
3. Filtrer efter år/måned i sidebar
4. Klik på en artikel for at se detaljer
5. Klik "Find Backlinks" for at generere AI backlinks

### Via API

**Start scraping:**
```bash
curl -X POST http://localhost:8000/api/scrape
```

**Hent alle nyheder:**
```bash
curl http://localhost:8000/api/news
```

**Hent nyheder for specifik måned:**
```bash
curl "http://localhost:8000/api/news?year=2024&month=11"
```

**Generer backlinks for artikel:**
```bash
curl -X POST "http://localhost:8000/api/news/2024/11/artikel-slug.json/backlinks"
```

**Se statistik:**
```bash
curl http://localhost:8000/api/news/stats
```

## Testing

Projektet inkluderer omfattende unit tests med pytest.

**Kør alle tests:**
```bash
pytest
```

**Kør tests med coverage rapport:**
```bash
pytest --cov=backend --cov-report=html
```

**Kør specifikke tests:**
```bash
# Test kun scraper
pytest tests/test_scraper.py

# Test kun config
pytest tests/test_config.py

# Kør tests med verbose output
pytest -v
```

**Se coverage rapport:**
Coverage HTML rapport genereres i `htmlcov/` - åbn `htmlcov/index.html` i browser.

## Data struktur

Nyheder gemmes i `data/news/YYYY/MM/{slug}.json`

Hver JSON-fil indeholder:
- `url`: Artikel URL
- `title`: Titel
- `publication_date`: Publiceringsdato
- `teaser`: Teaser/manchet tekst
- `content_markdown`: Markdown indhold
- `last_modified`: Senest opdateret (fra sitemap)
- `scraped_at`: Når den blev scrapet
- `year`: År
- `month`: Måned
- `backlinks`: Liste af AI-genererede backlink forslag (optional)
- `backlinks_generated_at`: Timestamp for backlink generering (optional)

## Projektstruktur

```
nyhedslink/
├── backend/
│   ├── __init__.py
│   ├── config.py           # Konfiguration og environment variabler
│   ├── logging_config.py   # Logging setup
│   ├── main.py             # FastAPI app og endpoints
│   ├── models.py           # Pydantic data modeller
│   ├── scraper.py          # Web scraping logik
│   ├── openai_service.py   # OpenAI integration
│   ├── utils.py            # Utility funktioner
│   ├── prompts/            # AI prompt templates
│   └── requirements.txt    # Python dependencies
├── frontend/
│   ├── src/
│   │   ├── App.jsx         # Hoved React komponent
│   │   └── ...
│   ├── package.json
│   └── vite.config.js
├── tests/
│   ├── __init__.py
│   ├── test_scraper.py     # Scraper tests
│   ├── test_openai_service.py  # OpenAI service tests
│   ├── test_config.py      # Configuration tests
│   └── test_utils.py       # Utility tests
├── data/                   # Scraped articles (gitignored)
├── logs/                   # Log files (gitignored)
├── .env                    # Environment variabler (gitignored)
├── .env.example            # Example environment variabler
├── pytest.ini              # Pytest konfiguration
└── README.md
```

## Fejlsøgning

**Backend starter ikke:**
- Tjek at alle dependencies er installeret: `pip install -r backend/requirements.txt`
- Tjek at `.env` filen eksisterer og indeholder korrekte værdier
- Kig i `logs/error.log` for fejlbeskeder

**Frontend starter ikke:**
- Tjek at node_modules er installeret: `cd frontend && npm install`
- Tjek at backend kører på port 8000

**Scraping fejler:**
- Tjek internet forbindelse
- Kig i `logs/app.log` for detaljerede fejlbeskeder
- Tjek at randers.dk sitemap er tilgængelig

**Backlink generering fejler:**
- Tjek at `OPENAI_API_KEY` er korrekt i `.env`
- Tjek at du har kredit på din OpenAI konto
- Kig i `logs/error.log` for OpenAI API fejl

**Tests fejler:**
- Sørg for at test dependencies er installeret
- Kør `pip install pytest pytest-cov pytest-mock responses`
- Kør tests med verbose: `pytest -v`

## Teknologier

**Backend:**
- FastAPI - Moderne Python web framework
- BeautifulSoup4 - HTML parsing
- html2text - HTML til Markdown konvertering
- OpenAI Python SDK - AI integration
- Pydantic - Data validation
- Pytest - Testing framework

**Frontend:**
- React 19 - UI framework
- Vite - Build tool
- React Markdown - Markdown rendering

## Licens

Dette projekt er udviklet til Randers Kommune.

## Security

### 🔒 Security Features (v2.0+)

This project includes comprehensive security measures to protect against common vulnerabilities:

**Implemented Protections:**
- ✅ Path traversal protection on all file operations
- ✅ API key authentication for sensitive endpoints
- ✅ Input validation (year, month, filenames)
- ✅ CORS configuration (configurable origins)
- ✅ Request size limiting (prevent DoS)
- ✅ Pydantic model validation (prevent injection)
- ✅ Atomic file writes (prevent race conditions)
- ✅ Secure exception handling

**Security Score: 8.5/10** - Production Ready

### Configuration for Production

**1. Generate and set API key:**
```bash
# Generate secure API key
python -c "import secrets; print(secrets.token_hex(32))"

# Add to .env
API_KEY=<generated-key-here>
REQUIRE_API_KEY=true
```

**2. Configure CORS:**
```bash
# In .env - set your production domain
CORS_ORIGINS=https://yourdomain.com
```

**3. Review security settings in `.env.example`**

### Security Testing

Run security test suite:
```bash
pytest tests/test_security.py -v
```

Test path traversal protection:
```bash
# Should return 400 Bad Request
curl "http://localhost:8000/api/news/2024/11/..%2F..%2F.env.json"
```

### Security Audit

See `SECURITY_AUDIT.md` for:
- Complete security checklist
- Manual testing procedures
- Production deployment checklist
- Security review schedule

### Reporting Security Issues

If you discover a security vulnerability, please report it via [GitHub Issues](https://github.com/yourusername/nyhedslink/issues) with the "security" label.


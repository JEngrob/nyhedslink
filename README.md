# Randers News Scraper

Webapplikation til at scrape og gemme nyheder fra Randers kommunes hjemmeside.

## Struktur

- **Backend**: Python/FastAPI
- **Frontend**: React
- **Data**: JSON-filer organiseret efter år/måned

## Setup

### Installer Dependencies

**Backend:**
```bash
pip install -r backend/requirements.txt
```

**Frontend:**
```bash
cd frontend
npm install
```

### Start Servere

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

Backend API: `http://localhost:8000`  
Frontend: `http://localhost:5173`  
API dokumentation: `http://localhost:8000/docs`

## Bruge scraperen

1. Send POST request til `/api/scrape` for at starte scraping:
```bash
curl -X POST http://localhost:8000/api/scrape
```

2. Se scrapede nyheder via `/api/news`:
```bash
curl http://localhost:8000/api/news
```

## Data struktur

Nyheder gemmes i `data/news/YYYY/MM/{slug}.json`

Hver JSON-fil indeholder:
- `url`: Artikel URL
- `title`: Titel
- `publication_date`: Publiceringsdato
- `teaser`: Teaser/manchet tekst
- `content_html`: HTML indhold
- `last_modified`: Senest opdateret (fra sitemap)
- `scraped_at`: Når den blev scrapet
- `year`: År
- `month`: Måned

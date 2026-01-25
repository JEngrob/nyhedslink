# Backlink-generation

Denne dokumentation forklarer hvordan backlink-generation fungerer i Randers News systemet, herunder arkitektur, providers, og hvordan man bruger det.

## Oversigt

Backlink-generation er en AI-drevet feature der automatisk finder relevante interne links (backlinks) til artikler på randers.dk-domænet. Systemet understøtter **to AI-providers** som kan sammenlignes:

1. **OpenAI (Responses API med web_search)** - Bruger Responses API med web search tool til at finde faktiske eksisterende sider
2. **Google Gemini 3 Pro** - Bruger live Google Search til at finde faktiske sider

## Arkitektur

### Data Flow

```
Frontend (React)
    ↓
User klikker "Generer backlinks"
    ↓
POST /api/news/{year}/{month}/{filename}/backlinks?provider=openai
    ↓
Backend (FastAPI)
    ↓
1. Læs artikel fra JSON-fil
2. Hent title, teaser, content_markdown
3. Instancier OpenAI/Gemini Service
4. Generer backlinks via AI API
5. Valider URLs (må være *.randers.dk)
6. Gem backlinks til artikel-fil
7. Return resultat til frontend
    ↓
Frontend viser backlinks i modal
```

### Services

#### OpenAI Service (`backend/openai_service.py`)

**Klasse:** `OpenAIBacklinkService`

**Process:**
1. Indlæser prompt template fra `backend/prompts/backlink_generation.md`
2. Formatter prompt med artikel-data (title, teaser, content)
3. Tilføjer web search instruktioner til prompt
4. Kalder OpenAI Responses API med web_search tool
5. Responses API bruger automatisk web search til at finde faktiske sider
6. Parser JSON response fra Responses API
7. Validerer at alle URLs er på randers.dk domænet
8. Gemmer backlinks til artikel-fil

**Key Methods:**
```python
generate_backlinks(article_title, article_teaser, article_content)
  → List[BacklinkSuggestion]
  
save_backlinks_to_article(year, month, filename, backlinks)
  → Opdaterer artikel JSON-fil

validate_randers_domain(url) → bool
  → Accepterer: randers.dk, www.randers.dk, *.randers.dk
```

**API Implementation:**
```python
response = self.client.responses.create(
    model=self.model,  # gpt-4o, gpt-4o-mini, etc.
    input=full_prompt,
    tools=["web_search"],  # Enable web search tool
    temperature=0.7
)
content = response.output[0].content[0].text
```

**Fordele:**
- ✅ Bruger live web search (ligesom Gemini)
- ✅ Finder kun faktiske eksisterende sider
- ✅ Responses API er OpenAI's nye, anbefalede API
- ✅ Automatisk tool invocation (ingen manual function calling)
- ✅ Bedre performance og token efficiency
- ✅ Stateful conversations (hvis nødvendigt senere)

**Ulemper:**
- ⚠️ Kan være langsommere end træningsdata (trade-off for accuracy)
- ⚠️ Kræver internet forbindelse

---

#### Gemini Service (`backend/gemini_service.py`)

**Klasse:** `GeminiBacklinkService`

**Process:**
1. Indlæser samme prompt template
2. Tilføjer Google Search instruktioner
3. Kalder Google Gemini 3 Pro med:
   - **Google Search tool (Grounding)** - Tvinger Gemini til kun at bruge URLs fra Google Search resultater
4. Gemini søger automatisk på `site:randers.dk` + relevante keywords
5. Parser JSON response fra Gemini
6. **STRICT validering:** Kun accepterer URLs som faktisk returneres fra `grounding_chunks` (Google Search resultater)
7. Logger alle URLs, search queries, og accept/reject beslutninger
8. Gemmer kun validerede backlinks

**Key Methods:**
```python
generate_backlinks(article_title, article_teaser, article_content)
  → List[BacklinkSuggestion]  # Alle URLs er grounded (fra Google Search)
  
validate_url_from_grounding(url, grounding_chunks)
  → (is_valid, source_url, search_query)
  # Validerer at URL faktisk kom fra Google Search
  
extract_urls_from_grounding_chunks(grounding_chunks)
  → Set[str]  # Ekstrahér alle URLs fra Google Search resultater
  
save_backlinks_to_article(year, month, filename, backlinks)
  → Opdaterer artikel JSON-fil
```

**Grounding with Google Search:**

Gemini bruger nu **Grounding with Google Search** som eliminerer hallucination ved design:

- Gemini kan **KUN** returnere URLs som faktisk findes i Google Search resultater
- Alle foreslåede URLs valideres mod `grounding_chunks` (de faktiske search result URLs)
- URLs der ikke er i search results bliver **automatisk afvist** (det er hallucination)
- Systemet logger alle search queries, resultater, og valideringsbeslutninger

**Fordele:**
- ✅ **Eliminerer hallucination ved design** - Gemini kan kun bruge URLs fra Google Search
- ✅ **Transparent** - Logs viser præcis hvilke URLs kom fra hvilken search query
- ✅ **Verificeret** - Alle URLs er faktisk returneret af Google Search
- ✅ **Audit trail** - Frontend kan vise kilder for hver backlink
- ✅ Bruger live Google Search
- ✅ Finder kun faktiske eksisterende sider
- ✅ Søger på alle subsites (naturcenter.randers.dk, birkebo.randers.dk, osv.)

**Ulemper:**
- ⚠️ Langsomere (Google Search API calls)
- ⚠️ Kræver internet forbindelse
- ⚠️ Hvis Google Search finder 0 resultater, returneres tom liste (ikke dårlige URLs)

---

## Prompt Template

**Lokation:** `backend/prompts/backlink_generation.md`

Prompt templaten instruerer AI'en i at:

1. **Analysere artiklen**
   - Identificere hovedemne
   - Finde vigtige nøgleord
   - Forstå kontekst

2. **Find relevante sider**
   - På hoveddomæne: randers.dk
   - På alle subsites: naturcenter.randers.dk, birkebo.randers.dk, svalebo.randers.dk, osv.
   - Máximalt 1-3 mest relevante sider

3. **Generer indhold for hver backlink:**
   - **URL**: Linket til siden
   - **Description**: 10-50+ ord der forklarer hvad siden handler om og hvorfor den er relevant for artiklen
   - **Anchor Text**: 5-30 ord aktiv og læsbar linktekst

### Anchor Text Kvalitet

**GODE eksempler:**
- "Læs mere om Randers Kommunes nye sundhedspolitik"
- "Se forårets aktiviteter på Naturcenteret"
- "Besøg Birkebo Skole og se deres projekter"
- "Få mere information om Svalebo's tilbud til unge"

**DÅRLIGE eksempler (undgå):**
- "Klik her"
- "Læs mere"
- "Her"
- "Denne side"

Anchor text skal være **kontekstuel, læsbar, og tiltrækkende** - en tekst læseren gerne vil klikke på.

---

## Data Models

### BacklinkSuggestion

```python
class BacklinkSuggestion(BaseModel):
    url: str                  # "https://randers.dk/borger/fritid/..."
    description: str          # Beskrivelse + relevans (10-50+ ord)
    anchor_text: str          # Aktiv linktekst (5-30 ord)
    source_url: Optional[str] = None  # URL fra Google Search resultat (hvor det blev fundet)
    search_query: Optional[str] = None  # Search query der fandt denne URL
    grounded: bool = False    # Marker at dette kom fra Google Search (ikke hallucination)
```

### Artikel JSON Format

```json
{
  "url": "https://www.randers.dk/nyheder/...",
  "title": "Artikel titel",
  "publication_date": "2026-01-06T17:26:00.000+01:00",
  "teaser": "Manchet tekst...",
  "content_markdown": "# Markdown indhold...",
  "last_modified": "2026-01-19",
  "scraped_at": "2026-01-25T10:41:47.716008",
  "year": 2026,
  "month": 1,
  "backlinks": [
    {
      "url": "https://randers.dk/borger/fritid/idraet/",
      "description": "Randers Kommunes idrætssider med oversigt over alle lokale idrætsforeninger...",
      "anchor_text": "Se alle lokale idrætsforeninger og kommende idrætsevent"
    }
  ],
  "backlinks_generated_at": "2026-01-25T11:30:45.123456",
  "backlinks_provider": "gemini"
}
```

---

## API Endpoint

### POST /api/news/{year}/{month}/{filename}/backlinks

**Generer backlinks for en specifik artikel.**

#### Request

```bash
POST http://localhost:8000/api/news/2026/01/artikel-titel.json/backlinks?provider=openai
```

**Path Parameters:**
- `year` (int): Artikel år
- `month` (int): Artikel måned
- `filename` (str): Artikel filename

**Query Parameters:**
- `provider` (str, optional): `"openai"` eller `"gemini"`. Default fra `BACKLINK_PROVIDER` env var

#### Response (Success)

```json
{
  "status": "success",
  "provider": "gemini",
  "message": "Generated 3 backlinks using Gemini with Google Search Grounding",
  "backlinks": [
    {
      "url": "https://randers.dk/borger/fritid/idraet/",
      "description": "Randers Kommunes idrætssider med oversigt over alle lokale idrætsforeninger...",
      "anchor_text": "Se alle lokale idrætsforeninger",
      "source_url": null,
      "search_query": null,
      "grounded": true
    },
    {
      "url": "https://randers.dk/randers-talent-og-elite/",
      "description": "Randers Talent & Elite hjælper talenter med at udvikle sig...",
      "anchor_text": "Læs om Randers Talent & Elite"
    },
    {
      "url": "https://naturcenter.randers.dk/",
      "description": "Naturcenteret på Randers er et fantastisk besøgsmål for hele familien...",
      "anchor_text": "Besøg Naturcenteret i Randers"
    }
  ]
}
```

#### Response (Error)

```json
{
  "detail": "Article not found"
}
```

---

## Frontend UI

### Backlink Comparison Feature

Frontend giver mulighed for at **sammenligne backlinks** fra begge providers side-by-side.

**UI Layout:**

```
┌─────────────────────────────────────────────────────┐
│ Backlinks                                           │
├─────────────────────────────────────────────────────┤
│ [🤖 Generer OpenAI] [✨ Generer Gemini] [🔄 Begge] │
├──────────────────────┬──────────────────────────────┤
│ 🤖 OpenAI            │ ✨ Gemini 3 Pro             │
├──────────────────────┼──────────────────────────────┤
│ 3 backlinks          │ 3 backlinks                  │
│                      │                              │
│ • Beskrivelse 1      │ • Beskrivelse 1              │
│   Link 1             │   Link 1                     │
│   url.dk             │   url.dk                     │
│                      │                              │
│ • Beskrivelse 2      │ • Beskrivelse 2              │
│   Link 2             │   Link 2                     │
│   url.dk             │   url.dk                     │
└──────────────────────┴──────────────────────────────┘
```

**Funktionalitet:**
- Generer backlinks med OpenAI alene
- Generer backlinks med Gemini alene
- Generer med begge samtidigt for sammenligning
- Se hvilken provider genererer bedre forslag
- Klik på links for at verificere

---

## Konfiguration

### Environment Variables

```env
# OpenAI (Responses API)
OPENAI_API_KEY=sk-proj-...
OPENAI_MODEL=gpt-4o  # eller gpt-4o-mini (Responses API compatible)

# Google Gemini
GEMINI_API_KEY=AIzaSy...
GEMINI_MODEL=gemini-3-pro-preview

# Default provider
BACKLINK_PROVIDER=openai  # eller "gemini"
```

### Dependencies

```
openai>=2.0.0          # OpenAI SDK
google-genai>=1.0.0    # Google Gemini SDK
pydantic==2.5.0        # Data validation
python-dotenv>=1.0.0   # Environment variables
```

---

## Kvalitetskriterier

### Backlinks skal være:

✅ **Kontekstuelle**
- Direkte relevant for artikelens emne
- Giver værdi for læseren

✅ **Eksisterende**
- URL skal faktisk eksistere på randers.dk
- Prefer Gemini hvis du er usikker

✅ **Randers.dk domæne**
- Kun interne links (samme domæne)
- Accepterer alle subsites: *.randers.dk

✅ **Unikt indhold**
- Samme side bør ikke foreslås flere gange
- Fokus på 1-3 mest relevante

✅ **God anchor text**
- Skal give læseren lyst til at klikke
- Skal forklare hvad man finder på den anden side
- 5-30 ord, naturlig dansk

### Backlinks skal IKKE være:

❌ **Generiske**
- "Klik her"
- "Læs mere"
- "Her"

❌ **Irrelevante**
- Links uden tilknytning til artikelens indhold

❌ **Broken**
- URLs der ikke eksisterer
- Gamle URLs der er moved

---

## Preventing Hallucinations: Grounding with Google Search

### Problem

AI-modeller kan "hallucinere" URLs - dvs. foreslå URLs der ikke eksisterer, baseret på træningsdata eller mønstre de har set. Dette er et kendt problem med LLM'er.

### Løsning: Grounding with Google Search

Systemet bruger nu **Grounding with Google Search** fra Google Gemini API, som eliminerer hallucination ved design:

1. **Gemini søger automatisk** med Google Search når `google_search` tool er aktiveret
2. **Alle URLs valideres** mod `grounding_chunks` - de faktiske URLs fra Google Search resultater
3. **URLs uden for search results afvises** automatisk (det er hallucination)
4. **Transparency logging** viser præcis hvilke URLs kom fra hvilken search query

### Hvordan det virker

```mermaid
flowchart TD
    A["Gemini API Request"] -->|"google_search tool enabled"| B["Gemini søger automatisk"]
    B -->|"site:randers.dk kultur"| C["Google Search"]
    C -->|"Returnerer 5 URLs"| D["grounding_chunks"]
    D -->|"Gemini foreslår 3 URLs"| E["Validering"]
    E -->|"URL i chunks?"| F{"✓ Ja"}
    E -->|"URL ikke i chunks?"| G{"✗ Nej - AFVIS"}
    F -->|"ACCEPTER"| H["Backlink gemmes"]
    G -->|"REJECT"| I["Log warning"]
```

### Validering Process

1. **Google Search kører automatisk** når Gemini kaldes med `google_search` tool
2. **Search queries logges** - f.eks. `["site:randers.dk kultur", "site:birkebo.randers.dk aktiviteter"]`
3. **Grounding chunks ekstraheres** - alle faktiske URLs fra search results
4. **Hver foreslået URL valideres:**
   - Er URL i `grounding_chunks`? → ACCEPTER
   - Er URL ikke i `grounding_chunks`? → AFVIS (hallucination)

### Logging Eksempel

Når backlinks genereres, ser du logs som dette:

```
[GROUNDING] Starting backlink generation for article: De nominerede til årets sportspriser...
[GROUNDING] Google Search queries executed: ['site:randers.dk idræt sport', 'site:randers.dk talent']
[GROUNDING] Search returned 8 URLs
[GROUNDING] Extracted 8 unique URLs from search results
[GROUNDING] Gemini proposed 3 backlinks
[GROUNDING] URL ACCEPTED: https://randers.dk/borger/fritid/idraet/ (from search results)
[GROUNDING] URL ACCEPTED: https://randers.dk/randers-talent-og-elite/ (from search results)
[GROUNDING] URL REJECTED (not in search results - hallucination): https://fake-site.randers.dk/news/
[GROUNDING] Final result: 2 validated backlinks (all from Google Search)
```

### Response Format

Hver backlink indeholder nu grounding information:

```json
{
  "url": "https://randers.dk/borger/fritid/idraet/",
  "description": "...",
  "anchor_text": "...",
  "source_url": null,
  "search_query": null,
  "grounded": true
}
```

- `grounded: true` betyder at URL'en kom fra Google Search (ikke hallucination)
- `source_url` og `search_query` kan bruges til at vise kilder i frontend

### Hvad sker der hvis Google Search finder 0 resultater?

Systemet returnerer en **tom liste** med besked:

```json
{
  "status": "success",
  "provider": "gemini",
  "message": "No backlinks found. Google Search did not return any relevant results for this article.",
  "backlinks": [],
  "grounding_info": {
    "all_urls_grounded": true,
    "note": "All returned URLs are verified from Google Search results"
  }
}
```

Dette er **bedre end at returnere dårlige/hallucinated URLs**.

### Fordele

✅ **Eliminerer hallucination ved design** - Gemini kan kun bruge URLs fra Google Search  
✅ **Transparent** - Logs viser præcis hvilke URLs kom fra hvilken search query  
✅ **Verificeret** - Alle URLs er faktisk returneret af Google Search  
✅ **Audit trail** - Frontend kan vise kilder for hver backlink  
✅ **Fejlresistent** - Hvis Google Search finder intet, returner tom liste (ikke dårlige URLs)

---

## Fejlfinding

### Problem: "Invalid response format from OpenAI"

**Årsag:** OpenAI returnerede ikke JSON i forventet format

**Løsning:**
1. Check at `OPENAI_API_KEY` er korrekt
2. Prøv igen - API kan være ustabil
3. Check logs for fuld API response
4. Kontroller at artikel har `content_markdown` felt

### Problem: "GEMINI_API_KEY not found"

**Årsag:** Environment variable ikke sat

**Løsning:**
1. Sørg for `.env` file eksisterer
2. Tilføj `GEMINI_API_KEY=AIzaSy...`
3. Restart backend med `npm run dev`

### Problem: OpenAI eller Gemini er langsom

**Årsag:** Web search API calls tager tid

**Løsning:**
- Det er normalt - begge providers skal søge live på internet
- Web search kan være 2-5x langsommere end træningsdata
- Det er trade-off for aktuelle og faktiske resultater
- Både OpenAI og Gemini bruger nu web search, så begge vil være langsommere men mere præcise

### Problem: Backlinks som ikke eksisterer (Hallucination)

**Årsag:** Dette problem er nu løst med Grounding with Google Search

**Løsning:**
1. ✅ Gemini bruger nu Grounding med Google Search - alle URLs valideres mod search results
2. ✅ URLs der ikke er i Google Search resultater bliver automatisk afvist
3. ✅ Check logs for `[GROUNDING]` beskeder - de viser hvilke URLs blev accepteret/afvist
4. ✅ Hvis du stadig ser dårlige URLs, check at `google_search` tool er aktiveret i `gemini_service.py`
5. ✅ Manuelt verificer links inden brug (selvom de nu er grounded)

**Hvis Google Search finder 0 resultater:**
- Systemet returnerer tom liste (ikke dårlige URLs)
- Dette er forventet hvis artiklen handler om noget der ikke findes på randers.dk
- Prøv at være mere specifik i artikel-teksten eller accepter at der ikke er relevante backlinks

### Problem: URL validering fejler

**Årsag:** AI returnerede URL uden randers.dk domæne

**Løsning:**
- Systemet filtrer disse automatisk
- Check prompt template at subsites vejledning er tydelig
- Prøv at være mere specifik i artikel-teksten

---

## Eksempel: Step-by-step

### Scenario: Generér backlinks for artikel om sportspriser

**1. Artikel data:**
```
Title: "De nominerede til årets sportspriser i Randers"
Teaser: "Fredag den 16. januar 2026 samles idrætsudøvere..."
Content: [Lang artikel om nominerede atleter og klubber]
```

**2. Frontend: Bruger klikker "🤖 OpenAI"**

**3. Backend aktiveres:**
```
- Indlæs artikel JSON
- Indlæs prompt template
- Format prompt med titel + manchet + indhold
- Tilføj web search instruktioner
- Send til OpenAI Responses API med web_search tool
- Responses API bruger automatisk web search til at finde faktiske sider
- Parse response
- Valider URLs
- Gem til artikel fil
- Return 3 backlinks
```

**4. OpenAI (med web search) kunne foreslå:**
```
1. https://randers.dk/borger/fritid/idraet/
   "Randers Kommunes idrætssider med info om alle lokale foreninger"
   "Se alle lokale idrætsforeninger og kommende events"

2. https://randers.dk/randers-talent-og-elite/
   "Randers Talent & Elite som uddeler årlige idrætspriser"
   "Læs om Randers Talent & Elite talentudviklingsprogram"

3. https://naturcenter.randers.dk/
   "Naturcenteret som tilbyder aktiviteter for familier"
   "Besøg Naturcenteret og oplev naturaktiviteter"
```

**5. Frontend viser backlinks i modal**

**6. Bruger kan nu:**
- Se backlinks fra OpenAI
- Klikke "Generer Gemini" for sammenligning
- Gemini søger live og finder faktiske sider
- Bruger sammenligner begge og vælger bedste

---

## Best Practices

### For Content Creators

1. **Skriv godt indhold**
   - Tydelig struktur med nøgleord
   - Gør det nemmere for AI at forstå kontekst

2. **Verificer backlinks**
   - Tjek at alle foreslåede links eksisterer
   - Tjek at de giver værdi for læseren
   - Rediger hvis nødvendigt

3. **Brug sammenligning**
   - Kør både OpenAI og Gemini
   - Se hvilken der matcher dine behov bedre
   - Begge bruger nu web search, så begge finder faktiske sider
   - Sammenlign resultaterne for at finde bedste forslag

### For Developers

1. **Vedligehold prompt template**
   - Hold den opdateret med nye subsites
   - Refineer kvalitetskriterier over tid

2. **Monitor API usage**
   - Track OpenAI tokens
   - Track Gemini Google Search calls
   - Budget accordingly

3. **Test nye artikeltyper**
   - Test med forskellige artikel-kategorier
   - Se om backlinks er relevante
   - Juster prompt hvis nødvendigt

---

## Future Improvements

- [ ] Cache backlinks for at spare API calls
- [ ] Lav batch-generation for mange artikler
- [ ] Tilføj rating/feedback på backlinks
- [ ] Machine learning model til at vurdere backlink-kvalitet
- [ ] Support for flere subsites end bare randers.dk
- [ ] A/B testing mellem prompt varianter

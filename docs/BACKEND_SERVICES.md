# Backend Services

Dybde dokumentation af backend services og deres implementering.

## Overview

Backend services håndterer:
1. **Data I/O** - Læse/skrive JSON filer
2. **Backlink Generation** - Integrer med AI providers
3. **Validation** - Sikre data integritet
4. **API Endpoints** - Expose funktionalitet til frontend

---

## Core Services

### 1. OpenAIBacklinkService

**Fil:** `backend/openai_service.py`

**Formål:** Generer backlinks ved hjælp af OpenAI Responses API med web_search tool

**API:** Uses Responses API (OpenAI's newest, recommended API) with built-in web_search tool for real-time data access, similar to Gemini's Google Search integration.

#### Initialization

```python
class OpenAIBacklinkService:
    def __init__(self):
        if not OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not found in environment variables")
        self.client = OpenAI(api_key=OPENAI_API_KEY)
        self.model = OPENAI_MODEL  # "gpt-4o" or "gpt-4o-mini" (Responses API compatible)
```

**Validering:**
- Tjekker `OPENAI_API_KEY` eksisterer
- Rejekter hvis ikke konfigureret
- Sætter model fra config (must be Responses API compatible: gpt-4o, gpt-4o-mini, gpt-4-turbo, o1, o3, o4-mini)

#### Methods

**load_prompt_template()**
```python
def load_prompt_template(self) -> str:
    """Load prompt template from markdown file."""
    prompt_file = PROMPTS_DIR / "backlink_generation.md"
    if not prompt_file.exists():
        raise FileNotFoundError(f"Prompt template not found: {prompt_file}")
    
    with open(prompt_file, 'r', encoding='utf-8') as f:
        return f.read()
```

**format_prompt()**
```python
def format_prompt(self, template: str, article_title: str, 
                 article_teaser: str, article_content: str) -> str:
    """Format prompt template with article data."""
    return template.format(
        article_title=article_title,
        article_teaser=article_teaser or "",
        article_content_markdown=article_content
    )
```

**validate_randers_domain()**
```python
def validate_randers_domain(self, url: str) -> bool:
    """Validate that URL belongs to randers.dk domain or subsites."""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        
        # Accept:
        # - randers.dk
        # - www.randers.dk
        # - *.randers.dk (any subdomain)
        return (domain == "randers.dk" or 
                domain == "www.randers.dk" or 
                domain.endswith(".randers.dk"))
    except Exception:
        return False
```

**extract_json_from_response()**
```python
def extract_json_from_response(self, text: str) -> Optional[dict]:
    """Extract JSON from OpenAI response text."""
    # Strategy 1: Try to find ```json ... ``` code block
    json_match = re.search(r'```json\s*(\{.*?\})\s*```', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group(1))
        except json.JSONDecodeError:
            pass
    
    # Strategy 2: Look for JSON object with "backlinks" key
    json_match = re.search(r'\{.*"backlinks".*\}', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group(0))
        except json.JSONDecodeError:
            pass
    
    # Strategy 3: Try entire text as JSON
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    
    return None
```

**generate_backlinks()**
```python
def generate_backlinks(self, article_title: str, article_teaser: str, 
                      article_content: str) -> List[BacklinkSuggestion]:
    """Generate backlinks using OpenAI Responses API with web search."""
    
    # 1. Load and format prompt
    template = self.load_prompt_template()
    prompt = self.format_prompt(template, article_title, article_teaser or "", 
                               article_content)
    
    # 2. Add web search instruction (similar to Gemini)
    search_instruction = """
VIGTIG INSTRUKTION:
Brug web search til at finde FAKTISKE eksisterende sider på randers.dk domænet.
Søg med "site:randers.dk" eller "site:*.randers.dk" for at finde relevante sider.
Verificér at URL'erne du foreslår faktisk eksisterer ved at søge efter dem.
"""
    
    full_prompt = search_instruction + "\n\n" + prompt
    
    # 3. System instruction for Responses API
    system_instruction = """Du er en SEO-ekspert der hjælper med at finde relevante interne backlinks til randers.dk-domænet og ALLE dets subsites.

VIGTIGT: Brug web search til at finde FAKTISKE eksisterende sider på randers.dk. Søg med "site:randers.dk" efterfulgt af relevante søgeord for at finde sider der matcher artikelens emne.

Returner altid JSON i det specifikerede format med faktiske URLs du har fundet via søgning."""
    
    # 4. Call OpenAI Responses API with web_search tool
    response = self.client.responses.create(
        model=self.model,
        input=full_prompt,
        tools=["web_search"],  # Enable web search tool
        temperature=0.7
    )
    
    # 5. Check if response failed
    if hasattr(response, 'failed') and response.failed:
        raise ValueError(f"OpenAI Responses API failed: {response.failed}")
    
    # 6. Extract response content from Responses API format
    # Responses API format: response.output[0].content[0].text
    if not response.output or len(response.output) == 0:
        raise ValueError("Empty response from OpenAI Responses API")
    
    if not response.output[0].content or len(response.output[0].content) == 0:
        raise ValueError("Empty content in OpenAI Responses API output")
    
    content = response.output[0].content[0].text
    
    # 7. Parse JSON response
    result = self.extract_json_from_response(content)
    
    if not result or "backlinks" not in result:
        raise ValueError("Invalid response format from OpenAI")
    
    # 5. Validate and filter backlinks
    validated_backlinks = []
    for backlink_data in result["backlinks"]:
        # Check required fields
        if ("url" not in backlink_data or 
            "anchor_text" not in backlink_data or 
            "description" not in backlink_data):
            continue
        
        # Validate domain
        url = backlink_data["url"]
        if not self.validate_randers_domain(url):
            continue  # Skip invalid domain
        
        # Create model instance
        validated_backlinks.append(BacklinkSuggestion(
            url=url,
            description=backlink_data["description"],
            anchor_text=backlink_data["anchor_text"]
        ))
    
    return validated_backlinks
```

**save_backlinks_to_article()**
```python
def save_backlinks_to_article(self, year: int, month: int, filename: str, 
                             backlinks: List[BacklinkSuggestion]) -> None:
    """Save backlinks to article JSON file."""
    filepath = DATA_DIR / str(year) / f"{month:02d}" / filename
    
    if not filepath.exists():
        raise FileNotFoundError(f"Article file not found: {filepath}")
    
    # 1. Read existing article
    with open(filepath, 'r', encoding='utf-8') as f:
        article_data = json.load(f)
    
    # 2. Update with backlinks
    article_data["backlinks"] = [bl.dict() for bl in backlinks]
    article_data["backlinks_generated_at"] = datetime.now().isoformat()
    article_data["backlinks_provider"] = "openai"
    
    # 3. Write back to file
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(article_data, f, ensure_ascii=False, indent=2)
```

#### Key Differences: Responses API vs Chat Completions

**Responses API (Current Implementation):**
- Uses `client.responses.create()` instead of `chat.completions.create()`
- Input is a single string (`input` parameter) instead of messages array
- Response format: `response.output[0].content[0].text` instead of `response.choices[0].message.content`
- Built-in tool support: `tools=["web_search"]` - automatic tool invocation
- Stateful conversations: Automatic server-side state management
- Better performance: Improved token efficiency and performance
- Future-proof: OpenAI's recommended API for new projects

**Chat Completions (Legacy):**
- Uses `client.chat.completions.create()`
- Requires messages array with system/user roles
- Manual function calling for tools
- Manual state management
- Still supported but not recommended for new projects

---

### 2. GeminiBacklinkService

**Fil:** `backend/gemini_service.py`

**Formål:** Generer backlinks ved hjælp af Google Gemini 3 Pro med Google Search

#### Vigtigste Forskel: Google Search Integration

```python
from google import genai
from google.genai import types

class GeminiBacklinkService:
    def __init__(self):
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not found in environment variables")
        self.client = genai.Client(api_key=GEMINI_API_KEY)
        self.model = GEMINI_MODEL  # "gemini-3-pro-preview"
```

#### Key Method: generate_backlinks()

```python
def generate_backlinks(self, article_title: str, article_teaser: str, 
                      article_content: str) -> List[BacklinkSuggestion]:
    """Generate backlinks using Gemini 3 Pro with Google Search."""
    
    # 1. Load and format prompt
    template = self.load_prompt_template()
    prompt = self.format_prompt(template, article_title, article_teaser or "", 
                               article_content)
    
    # 2. Add Google Search instructions
    search_instruction = """
VIGTIG INSTRUKTION:
Brug Google Search til at finde FAKTISKE eksisterende sider på randers.dk domænet.
Søg med "site:randers.dk" eller "site:*.randers.dk" for at finde relevante sider.
Verificér at URL'erne du foreslår faktisk eksisterer ved at søge efter dem.
"""
    
    full_prompt = search_instruction + "\n\n" + prompt
    
    # 3. System instruction
    system_instruction = """Du er en SEO-ekspert...
VIGTIGT: Brug Google Search til at finde FAKTISKE eksisterende sider på randers.dk.
Søg med "site:randers.dk" efterfulgt af relevante søgeord."""
    
    # 4. Configure request with Google Search
    config_params = {
        "system_instruction": system_instruction,
        "tools": [types.Tool(google_search=types.GoogleSearch())],  # Enable Search!
        "temperature": 0.7
    }
    
    # 5. Add extended thinking for Gemini 3 Pro
    if "gemini-3" in self.model.lower():
        config_params["thinking_config"] = types.ThinkingConfig(thinking_level="LOW")
    
    # 6. Call Gemini API
    response = self.client.models.generate_content(
        model=self.model,
        contents=full_prompt,
        config=types.GenerateContentConfig(**config_params)
    )
    
    # 7. Extract, parse, and validate (same as OpenAI)
    content = response.text
    result = self.extract_json_from_response(content)
    
    if not result or "backlinks" not in result:
        raise ValueError("Invalid response format from Gemini")
    
    # Validate backlinks (same filtering as OpenAI)
    validated_backlinks = []
    for backlink_data in result["backlinks"]:
        if ("url" not in backlink_data or 
            "anchor_text" not in backlink_data or 
            "description" not in backlink_data):
            continue
        
        url = backlink_data["url"]
        if not self.validate_randers_domain(url):
            continue
        
        validated_backlinks.append(BacklinkSuggestion(
            url=url,
            description=backlink_data["description"],
            anchor_text=backlink_data["anchor_text"]
        ))
    
    return validated_backlinks
```

---

## API Implementation

### Backend/main.py Endpoint

```python
@app.post("/api/news/{year}/{month}/{filename:path}/backlinks")
def generate_backlinks(year: int, month: int, filename: str, 
                      provider: Optional[str] = None):
    """Generate backlinks for a specific news article."""
    
    # 1. URL decode filename
    filename = unquote(filename)
    filepath = DATA_DIR / str(year) / f"{month:02d}" / filename
    
    # 2. Check file exists
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="Article not found")
    
    # 3. Determine provider
    selected_provider = provider or BACKLINK_PROVIDER
    if selected_provider not in ["openai", "gemini"]:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid provider: {selected_provider}. Use 'openai' or 'gemini'."
        )
    
    try:
        # 4. Read article data
        with open(filepath, 'r', encoding='utf-8') as f:
            article_data = json.load(f)
        
        # 5. Extract article fields
        article_title = article_data.get("title", "")
        article_teaser = article_data.get("teaser", "")
        article_content = article_data.get("content_markdown", "")
        
        # 6. Validate article has required fields
        if not article_title or not article_content:
            raise HTTPException(
                status_code=400, 
                detail="Article missing required fields"
            )
        
        # 7. Select service
        if selected_provider == "gemini":
            service = GeminiBacklinkService()
        else:
            service = OpenAIBacklinkService()
        
        # 8. Generate backlinks
        backlinks = service.generate_backlinks(
            article_title=article_title,
            article_teaser=article_teaser,
            article_content=article_content
        )
        
        # 9. Save to file
        service.save_backlinks_to_article(year, month, filename, backlinks)
        
        # 10. Return success
        return {
            "status": "success",
            "provider": selected_provider,
            "message": f"Generated {len(backlinks)} backlinks using {selected_provider}",
            "backlinks": [bl.dict() for bl in backlinks]
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Error generating backlinks: {str(e)}"
        )
```

---

## Error Handling

### Common Errors & Solutions

| Error | Cause | Solution |
|-------|-------|----------|
| `OPENAI_API_KEY not found` | Missing env var | Add to `.env` |
| `Article not found` | Wrong file path | Check file exists at path |
| `Invalid response format` | AI returned bad JSON | Retry, check API key |
| `Article missing required fields` | Missing content | Ensure content_markdown exists |
| `Empty response from OpenAI Responses API` | Responses API returned empty | Check model compatibility, retry |
| `OpenAI Responses API failed` | API error | Check `response.failed` for details |
| `Gemini timeout` | Network issue | Retry, increase timeout |

### Exception Handling

```python
try:
    backlinks = service.generate_backlinks(title, teaser, content)
except ValueError as e:
    # Bad input or format issue
    raise HTTPException(status_code=400, detail=str(e))
except FileNotFoundError as e:
    # File not found
    raise HTTPException(status_code=404, detail=str(e))
except Exception as e:
    # All other errors
    raise HTTPException(status_code=500, detail=f"Error: {str(e)}")
```

---

## Performance Considerations

### OpenAI (Responses API with web_search)

- **Speed:** ~3-10 seconds (includes web search, similar to Gemini)
- **Cost:** ~$0.01-0.05 per article (depends on tokens and model)
- **Accuracy:** Excellent (uses live web search to find actual pages)
- **Cache:** No built-in caching (web search results may be cached by OpenAI)
- **API:** Responses API provides better token efficiency than Chat Completions

### Gemini

- **Speed:** ~3-10 seconds (includes Google Search)
- **Cost:** ~$0.0025-0.01 per article
- **Accuracy:** Excellent (uses live Google Search)
- **Cache:** Google Search results cached

### Optimization Tips

1. **Cache results** - Don't regenerate for same article
2. **Batch processing** - Generate for multiple articles at once
3. **Compare both providers** - Both OpenAI and Gemini now use web search, compare results
4. **Monitor tokens** - Track OpenAI usage (Responses API is more efficient)
5. **Model selection** - Use `gpt-4o-mini` for lower cost, `gpt-4o` for better quality

---

## Configuration

### Environment Variables

```python
# backend/config.py
# Responses API supports: gpt-4o, gpt-4o-mini, gpt-4-turbo, o1, o3, o4-mini
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")  # Use gpt-4o for Responses API compatibility

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3-pro-preview")

BACKLINK_PROVIDER = os.getenv("BACKLINK_PROVIDER", "openai")
```

### .env File

```env
OPENAI_API_KEY=sk-proj-xxxxx
OPENAI_MODEL=gpt-4o  # or gpt-4o-mini (Responses API compatible)

GEMINI_API_KEY=AIzaSyxxxx
GEMINI_MODEL=gemini-3-pro-preview

BACKLINK_PROVIDER=openai
```

---

## Testing

### Unit Test Example

```python
# backend/test_backlinks.py
import pytest
from backend.openai_service import OpenAIBacklinkService
from backend.models import BacklinkSuggestion

def test_validate_randers_domain():
    """Test domain validation."""
    service = OpenAIBacklinkService()
    
    assert service.validate_randers_domain("https://randers.dk/test")
    assert service.validate_randers_domain("https://www.randers.dk/test")
    assert service.validate_randers_domain("https://naturcenter.randers.dk/test")
    assert not service.validate_randers_domain("https://google.com/test")
    assert not service.validate_randers_domain("https://randers.dk.fake.com/test")

def test_generate_backlinks():
    """Test backlink generation."""
    service = OpenAIBacklinkService()
    
    backlinks = service.generate_backlinks(
        article_title="Test Article",
        article_teaser="Test teaser",
        article_content="# Content\n\nTest article about sports."
    )
    
    assert isinstance(backlinks, list)
    assert len(backlinks) > 0
    
    for bl in backlinks:
        assert isinstance(bl, BacklinkSuggestion)
        assert bl.url.startswith("https://")
        assert "randers.dk" in bl.url
        assert len(bl.description) > 0
        assert len(bl.anchor_text) > 0

def test_json_extraction():
    """Test JSON parsing from AI response."""
    service = OpenAIBacklinkService()
    
    # Test with JSON code block
    response1 = '''
    ```json
    {"backlinks": [{"url": "https://randers.dk/test", "description": "Test", "anchor_text": "Test Link"}]}
    ```
    '''
    result = service.extract_json_from_response(response1)
    assert result is not None
    assert "backlinks" in result
```

---

## Future Improvements

- [ ] Cache backlinks (Redis)
- [ ] Batch generation endpoint
- [ ] Webhook for async generation
- [ ] Database for backlink history
- [ ] Analytics on backlink quality
- [ ] A/B testing prompt variants
- [ ] Support for more providers
- [ ] Rate limiting
- [ ] API key authentication

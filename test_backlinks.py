"""Test script for backlink generation improvements."""
import json
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent / "backend"))

from gemini_service import GeminiBacklinkService

def test_article(year: int, month: int, filename: str):
    """Test backlink generation for a specific article."""
    filepath = Path("data/news") / str(year) / f"{month:02d}" / filename

    if not filepath.exists():
        print(f"ERROR: Article not found: {filepath}")
        return

    # Read article
    with open(filepath, 'r', encoding='utf-8') as f:
        article_data = json.load(f)

    article_title = article_data.get("title", "")
    article_teaser = article_data.get("teaser", "")
    article_content = article_data.get("content_markdown", "")

    print("\n" + "=" * 100)
    print(f"TESTING ARTICLE: {article_title}")
    print("=" * 100)

    # Initialize service
    service = GeminiBacklinkService()

    # Test 1: Generate internal backlinks
    print("\n" + "-" * 100)
    print("TEST 1: INTERNAL BACKLINKS")
    print("-" * 100)
    try:
        backlinks = service.generate_backlinks(
            article_title=article_title,
            article_teaser=article_teaser,
            article_content=article_content
        )

        print(f"\nGenerated {len(backlinks)} internal backlink(s)")
        for i, bl in enumerate(backlinks, 1):
            print(f"\n  {i}. Score: {bl.relevance_score}/10")
            print(f"     Anchor: {bl.anchor_text}")
            print(f"     URL: {bl.url}")
            print(f"     Source: {bl.source}")

    except Exception as e:
        print(f"\nError generating internal backlinks: {e}")
        import traceback
        traceback.print_exc()

    # Test 2: Generate external backlinks
    print("\n" + "-" * 100)
    print("TEST 2: EXTERNAL BACKLINKS")
    print("-" * 100)
    try:
        external_backlinks = service.generate_external_backlinks(
            article_title=article_title,
            article_teaser=article_teaser,
            article_content=article_content
        )

        print(f"\nGenerated {len(external_backlinks)} external backlink(s)")
        for i, bl in enumerate(external_backlinks, 1):
            print(f"\n  {i}. Score: {bl.relevance_score}/10")
            print(f"     Anchor: {bl.anchor_text}")
            print(f"     URL: {bl.url}")
            print(f"     Source: {bl.source}")

    except Exception as e:
        print(f"\nError generating external backlinks: {e}")
        import traceback
        traceback.print_exc()

    print("\n" + "=" * 100)
    print("TEST COMPLETE")
    print("=" * 100 + "\n")


if __name__ == "__main__":
    # Test Case 1: Postkasse-artikel (should find Danmarks Indsamling, Lauritz.com, PostNord)
    print("\n" + "=" * 100)
    print("TEST CASE 1: POSTKASSE-ARTIKEL (Velgoerenhed)")
    print("Expected: Links to Danmarks Indsamling, Lauritz.com, PostNord")
    print("=" * 100)
    test_article(2026, 1, "borgmester-saetter-kommunens-sidste-roede-postkasse-paa-auktion-for-danmarks-indsamling.json")

    # Test Case 2: Royal Run artikel (should find royalrun.dk, dgi.dk)
    print("\n" + "=" * 100)
    print("TEST CASE 2: ROYAL RUN ARTIKEL (Event)")
    print("Expected: Links to royalrun.dk, dgi.dk")
    print("=" * 100)
    test_article(2026, 1, "alle-kan-nu-traene-med-frem-mod-royal-run.json")

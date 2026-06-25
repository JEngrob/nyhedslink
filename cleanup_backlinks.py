"""Script to remove all generated backlinks from January 2026 articles."""
import json
from pathlib import Path

DATA_DIR = Path("data/news/2026/01")

def cleanup_backlinks():
    """Remove backlink fields from all articles in January 2026."""
    if not DATA_DIR.exists():
        print(f"Directory not found: {DATA_DIR}")
        return

    # Find all JSON files
    json_files = list(DATA_DIR.glob("*.json"))

    if not json_files:
        print(f"No JSON files found in {DATA_DIR}")
        return

    print(f"Found {len(json_files)} articles in January 2026")
    print(f"Removing backlink fields...\n")

    # Fields to remove
    backlink_fields = [
        "backlinks",
        "backlinks_generated_at",
        "backlinks_provider",
        "external_backlinks",
        "external_backlinks_generated_at"
    ]

    cleaned_count = 0

    for json_file in json_files:
        try:
            # Read article
            with open(json_file, 'r', encoding='utf-8') as f:
                article = json.load(f)

            # Check if article has any backlink fields
            has_backlinks = any(field in article for field in backlink_fields)

            if has_backlinks:
                # Remove all backlink fields
                for field in backlink_fields:
                    if field in article:
                        del article[field]

                # Write back
                with open(json_file, 'w', encoding='utf-8') as f:
                    json.dump(article, f, ensure_ascii=False, indent=2)

                cleaned_count += 1
                print(f"OK Cleaned: {json_file.name}")

        except Exception as e:
            print(f"ERROR processing {json_file.name}: {e}")

    print(f"\n{'='*60}")
    print(f"Done! Cleaned {cleaned_count} articles out of {len(json_files)} total")
    print(f"{'='*60}")

if __name__ == "__main__":
    cleanup_backlinks()

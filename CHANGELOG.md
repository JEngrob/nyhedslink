# Changelog

## [Unreleased]

### Added
- **Externa Backlinks Feature**: Generér forslag til eksterne relevante links ud over interne randers.dk-links
  - Nye API endpoints: `/backlinks-all`, `/external-backlinks` 
  - Separate Gemini prompt med høje relevance-krav (8+/10)
  - Parallel execution af interne og eksterne backlink-generering
  - Google Search integration for at finde eksterne ressourcer
  - Max 3 eksterne links per artikel (kvalitet over kvantitet)
  
- **Frontend UI Updates**:
  - Adskilt visning af "Relevante sider fra Randers.dk" og "Forslag til eksterne links"
  - Orange farvekodning for eksterne links (vs. blå for interne)
  - Sektion-headers for tydeligt UI
  - Opdateret knaptekst: "Generere links" i stedet for "Generere backlinks"

- **Data Models**:
  - `ExternalBacklinkCandidate` model for Gemini structured output
  - `ExternalBacklinkResult` model for external backlinks
  - `external_backlinks` og `external_backlinks_generated_at` felter på NewsArticle

- **Backend Methods**:
  - `generate_external_backlinks()` - Søger og evaluerer eksterne links
  - `search_external_links_with_google()` - Google Search integration
  - `save_external_backlinks_to_article()` - Gemmer eksterne links til artikel JSON

### Changed
- Updated README with new features and API endpoints
- Backlink section in modal now shows both internal and external links separately
- Updated CSS with styling for external backlinks section

### Technical Details
- External links are filtered to exclude randers.dk (internal links only)
- All external URLs are verified with HTTP HEAD request before presentation
- Only links with relevance_score >= 8 are included in final output
- Both internal and external generation can run in parallel via `/backlinks-all` endpoint

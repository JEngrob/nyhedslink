import { useState, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import './App.css'

const API_BASE = 'http://localhost:8000'

// Helper function to decode HTML entities, including non-standard ones like &oeslash;
const decodeHtmlEntities = (text) => {
  if (!text) return text
  
  // Create a temporary DOM element to decode HTML entities
  const txt = document.createElement('textarea')
  txt.innerHTML = text
  
  // Also handle non-standard Danish HTML entities
  let decoded = txt.value
  decoded = decoded.replace(/&oeslash;/gi, 'ø')
  decoded = decoded.replace(/&oslash;/gi, 'ø')
  decoded = decoded.replace(/&aelig;/gi, 'æ')
  decoded = decoded.replace(/&aring;/gi, 'å')
  
  return decoded
}

function App() {
  const [articles, setArticles] = useState([])
  const [loading, setLoading] = useState(false)
  const [scraping, setScraping] = useState(false)
  const [stats, setStats] = useState(null)
  const [selectedYear, setSelectedYear] = useState(null)
  const [selectedMonth, setSelectedMonth] = useState(null)
  const [selectedArticle, setSelectedArticle] = useState(null)
  const [backlinkLoading, setBacklinkLoading] = useState({}) // Track which articles are loading
  const [backlinksGenerated, setBacklinksGenerated] = useState(false) // Track if backlinks were just generated

  useEffect(() => {
    fetchStats()
    fetchNews()
  }, [])

  useEffect(() => {
    fetchNews()
  }, [selectedYear, selectedMonth])

  const fetchStats = async () => {
    try {
      const response = await fetch(`${API_BASE}/api/news/stats`)
      const data = await response.json()
      setStats(data)
    } catch (error) {
      console.error('Error fetching stats:', error)
    }
  }

  const fetchNews = async () => {
    setLoading(true)
    try {
      let url = `${API_BASE}/api/news`
      if (selectedYear && selectedMonth) {
        url += `?year=${selectedYear}&month=${selectedMonth}`
      } else if (selectedYear) {
        url += `?year=${selectedYear}`
      }
      
      const response = await fetch(url)
      const data = await response.json()
      let articles = data.articles || []
      
      // Sort articles by publication_date (newest first) as backup
      articles.sort((a, b) => {
        const dateA = a.publication_date || a.last_modified || a.scraped_at || ''
        const dateB = b.publication_date || b.last_modified || b.scraped_at || ''
        if (!dateA && !dateB) return 0
        if (!dateA) return 1
        if (!dateB) return -1
        return new Date(dateB) - new Date(dateA)
      })
      
      setArticles(articles)
    } catch (error) {
      console.error('Error fetching news:', error)
      setArticles([])
    } finally {
      setLoading(false)
    }
  }

  const startScraping = async () => {
    setScraping(true)
    try {
      const response = await fetch(`${API_BASE}/api/scrape`, {
        method: 'POST'
      })
      const data = await response.json()
      let message = `Scraping completed!\nScraped: ${data.results.scraped}\nFailed: ${data.results.failed}\nSkipped: ${data.results.skipped}`
      if (data.results.updated !== undefined) {
        message += `\nUpdated: ${data.results.updated}`
      }
      alert(message)
      fetchStats()
      fetchNews()
    } catch (error) {
      console.error('Error starting scraping:', error)
      alert('Error starting scraping')
    } finally {
      setScraping(false)
    }
  }

  const formatDate = (dateString) => {
    if (!dateString) return 'N/A'
    try {
      const date = new Date(dateString)
      return date.toLocaleDateString('da-DK', {
        year: 'numeric',
        month: 'long',
        day: 'numeric'
      })
    } catch {
      return dateString
    }
  }

  const getAvailableYears = () => {
    if (!stats || !stats.by_year_month) return []
    return Object.keys(stats.by_year_month).sort((a, b) => b - a)
  }

  const getAvailableMonths = (year) => {
    if (!stats || !stats.by_year_month || !stats.by_year_month[year]) return []
    const months = Object.keys(stats.by_year_month[year])
      .filter(key => key !== 'total')
      .sort((a, b) => parseInt(a) - parseInt(b))
    return months
  }

  const monthNames = {
    '01': 'Januar',
    '02': 'Februar',
    '03': 'Marts',
    '04': 'April',
    '05': 'Maj',
    '06': 'Juni',
    '07': 'Juli',
    '08': 'August',
    '09': 'September',
    '10': 'Oktober',
    '11': 'November',
    '12': 'December'
  }

  // Helper function to extract filename from URL
  const getFilenameFromUrl = (url) => {
    try {
      const urlObj = new URL(url)
      // Remove trailing slash and split path
      const pathname = urlObj.pathname.replace(/\/$/, '')
      const pathParts = pathname.split('/').filter(p => p)
      
      if (pathParts.length === 0) {
        return null
      }
      
      // Get the last part (slug)
      const slug = pathParts[pathParts.length - 1]
      
      // If slug already ends with .json, return it, otherwise add .json
      return slug.endsWith('.json') ? slug : `${slug}.json`
    } catch (error) {
      console.error('Error extracting filename from URL:', error, url)
      return null
    }
  }

  // Helper function to get unique article ID
  const getArticleId = (article) => {
    const filename = getFilenameFromUrl(article.url)
    if (!filename || !article.year || !article.month) {
      return article.url // Fallback to URL if we can't construct ID
    }
    const monthFormatted = String(article.month).padStart(2, '0')
    return `${article.year}/${monthFormatted}/${filename}`
  }

  // Check if a specific provider is loading for an article
  const isProviderLoading = (articleId, provider) => {
    return backlinkLoading[articleId]?.includes(provider) || false
  }

  // Check if any provider is loading for an article
  const isAnyLoading = (articleId) => {
    const loading = backlinkLoading[articleId]
    return loading && loading.length > 0
  }

  const generateBacklinks = async (article, e) => {
    e.stopPropagation() // Prevent card click
    
    if (!article.year || !article.month) {
      alert('Artikel mangler år eller måned information')
      return
    }

    const filename = getFilenameFromUrl(article.url)
    if (!filename) {
      console.error('Could not extract filename from URL:', article.url)
      alert('Kunne ikke finde filnavn fra artikel URL')
      return
    }

    // Format month with leading zero if needed
    const monthFormatted = String(article.month).padStart(2, '0')
    const apiUrl = `${API_BASE}/api/news/${article.year}/${monthFormatted}/${filename}/backlinks`
    
    console.log('Generating backlinks with Gemini for:', {
      year: article.year,
      month: monthFormatted,
      filename: filename,
      url: apiUrl
    })

    const articleId = getArticleId(article)
    
    // Set loading state
    setBacklinkLoading(prev => ({
      ...prev,
      [articleId]: true
    }))

    try {
      const response = await fetch(apiUrl, {
        method: 'POST'
      })

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({ detail: `HTTP ${response.status}: ${response.statusText}` }))
        throw new Error(errorData.detail || `HTTP ${response.status}: ${response.statusText}`)
      }

      const data = await response.json()
      
      // Refresh article data to include new backlinks
      await fetchNews()
      
      // If this article is currently selected, refresh it
      if (selectedArticle && selectedArticle.year === article.year && 
          selectedArticle.month === article.month && 
          getFilenameFromUrl(selectedArticle.url) === filename) {
        // Fetch updated article
        try {
          const articleResponse = await fetch(
            `${API_BASE}/api/news/${article.year}/${monthFormatted}/${filename}`
          )
          if (articleResponse.ok) {
            const updatedArticle = await articleResponse.json()
            setSelectedArticle(updatedArticle)
          }
        } catch (error) {
          console.error('Error refreshing selected article:', error)
        }
      }
      
      alert('Backlinks genereret med Gemini!')
      
    } catch (error) {
      console.error('Error generating backlinks:', error)
      alert(`Fejl ved generering af backlinks: ${error.message}`)
    } finally {
      // Clear loading state
      setBacklinkLoading(prev => ({
        ...prev,
        [articleId]: false
      }))
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <h1>Randers Nyheder</h1>
        <button 
          onClick={startScraping} 
          disabled={scraping}
          className="scrape-button"
        >
          {scraping ? 'Scraper...' : 'Start Scraping'}
        </button>
      </header>

      <div className="app-content">
        <aside className="sidebar">
          <h2>Filter</h2>
          
          <div className="filter-section">
            <label>År:</label>
            <select 
              value={selectedYear || ''} 
              onChange={(e) => {
                setSelectedYear(e.target.value || null)
                setSelectedMonth(null)
              }}
            >
              <option value="">Alle år</option>
              {getAvailableYears().map(year => (
                <option key={year} value={year}>{year}</option>
              ))}
            </select>
          </div>

          {selectedYear && (
            <div className="filter-section">
              <label>Måned:</label>
              <select 
                value={selectedMonth || ''} 
                onChange={(e) => setSelectedMonth(e.target.value || null)}
              >
                <option value="">Alle måneder</option>
                {getAvailableMonths(selectedYear).map(month => (
                  <option key={month} value={month}>
                    {monthNames[month] || month}
                  </option>
                ))}
              </select>
            </div>
          )}

          {stats && (
            <div className="stats">
              <h3>Statistik</h3>
              <p>Total: {stats.total_articles} artikler</p>
            </div>
          )}
        </aside>

        <main className="main-content">
          {loading ? (
            <div className="loading">Indlæser...</div>
          ) : articles.length === 0 ? (
            <div className="empty-state">
              <p>Ingen nyheder fundet. Klik på "Start Scraping" for at begynde.</p>
            </div>
          ) : (
            <div className="articles-list">
              {articles.map((article, index) => (
                <article 
                  key={index} 
                  className="article-card"
                  onClick={() => setSelectedArticle(article)}
                >
                  <h3>{decodeHtmlEntities(article.title)}</h3>
                  {article.teaser && (
                    <p className="teaser">{decodeHtmlEntities(article.teaser)}</p>
                  )}
                  <div className="article-meta">
                    <span>Publiceret: {formatDate(article.publication_date)}</span>
                    {article.last_modified && (
                      <span>Opdateret: {formatDate(article.last_modified)}</span>
                    )}
                    <span>Scrapet: {formatDate(article.scraped_at)}</span>
                  </div>
                  <div className="article-card-actions">
                    {article.backlinks && article.backlinks.length > 0 ? (
                      <button
                        className="backlink-button backlink-button-has-backlinks"
                        onClick={(e) => {
                          e.stopPropagation()
                          setSelectedArticle(article)
                        }}
                        disabled={isAnyLoading(getArticleId(article))}
                        title="Klik for at se backlinks og sammenligne"
                      >
                        {`Vis ${article.backlinks.length} backlink${article.backlinks.length !== 1 ? 's' : ''}`}
                      </button>
                    ) : null}
                    <div className="provider-buttons">
                      <button
                        className={`provider-button provider-openai ${isProviderLoading(getArticleId(article), 'openai') ? 'loading' : ''}`}
                        onClick={(e) => generateBacklinks(article, e, 'openai')}
                        disabled={isProviderLoading(getArticleId(article), 'openai')}
                        title="Generer backlinks med OpenAI GPT-5.1"
                      >
                        {isProviderLoading(getArticleId(article), 'openai') ? '⏳' : '🤖'} OpenAI
                      </button>
                      <button
                        className={`provider-button provider-gemini ${isProviderLoading(getArticleId(article), 'gemini') ? 'loading' : ''}`}
                        onClick={(e) => generateBacklinks(article, e, 'gemini')}
                        disabled={isProviderLoading(getArticleId(article), 'gemini')}
                        title="Generer backlinks med Google Gemini 3 Pro (med Google Search)"
                      >
                        {isProviderLoading(getArticleId(article), 'gemini') ? '⏳' : '✨'} Gemini
                      </button>
                    </div>
                    <a 
                      href={article.url} 
                      target="_blank" 
                      rel="noopener noreferrer"
                      onClick={(e) => e.stopPropagation()}
                    >
                      Læs mere →
                    </a>
                  </div>
                </article>
              ))}
            </div>
          )}
        </main>
      </div>

      {selectedArticle && (
        <div className="modal" onClick={() => setSelectedArticle(null)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <button className="close-button" onClick={() => setSelectedArticle(null)}>
              ×
            </button>
            <h2>
              {decodeHtmlEntities(selectedArticle.title)}
              <a 
                href={selectedArticle.url} 
                target="_blank" 
                rel="noopener noreferrer"
                className="title-link-icon"
                title="Åbn original artikel"
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
                  <polyline points="15 3 21 3 21 9"></polyline>
                  <line x1="10" y1="14" x2="21" y2="3"></line>
                </svg>
              </a>
            </h2>
            {selectedArticle.teaser && (
              <p className="article-teaser">{decodeHtmlEntities(selectedArticle.teaser)}</p>
            )}
            {selectedArticle.publication_date && (
              <p className="publication-date">{formatDate(selectedArticle.publication_date)}</p>
            )}
            <div className="article-content">
              <ReactMarkdown>{selectedArticle.content_markdown}</ReactMarkdown>
            </div>
            
            {/* Backlinks Comparison Section */}
            <div className="backlinks-section">
              <h3>Backlinks</h3>
              
              {/* Generate buttons in modal */}
              <div className="modal-provider-buttons">
                <button
                  className={`provider-button provider-openai ${isProviderLoading(getArticleId(selectedArticle), 'openai') ? 'loading' : ''}`}
                  onClick={(e) => generateBacklinks(selectedArticle, e, 'openai')}
                  disabled={isProviderLoading(getArticleId(selectedArticle), 'openai')}
                >
                  {isProviderLoading(getArticleId(selectedArticle), 'openai') ? '⏳ Genererer...' : '🤖 Generer med OpenAI'}
                </button>
                <button
                  className={`provider-button provider-gemini ${isProviderLoading(getArticleId(selectedArticle), 'gemini') ? 'loading' : ''}`}
                  onClick={(e) => generateBacklinks(selectedArticle, e, 'gemini')}
                  disabled={isProviderLoading(getArticleId(selectedArticle), 'gemini')}
                >
                  {isProviderLoading(getArticleId(selectedArticle), 'gemini') ? '⏳ Genererer...' : '✨ Generer med Gemini'}
                </button>
                <button
                  className="provider-button provider-both"
                  onClick={(e) => generateBothBacklinks(selectedArticle, e)}
                  disabled={isAnyLoading(getArticleId(selectedArticle))}
                >
                  🔄 Sammenlign begge
                </button>
              </div>

              {/* Comparison view */}
              {(() => {
                const articleId = getArticleId(selectedArticle)
                const comparison = comparisonResults[articleId]
                const hasOpenAI = comparison?.openai?.backlinks?.length > 0
                const hasGemini = comparison?.gemini?.backlinks?.length > 0
                const hasSavedBacklinks = selectedArticle.backlinks?.length > 0
                
                // Show comparison if we have results from either provider
                if (hasOpenAI || hasGemini) {
                  return (
                    <div className="backlinks-comparison">
                      {/* OpenAI Column */}
                      <div className={`comparison-column comparison-openai ${hasOpenAI ? 'has-results' : 'no-results'}`}>
                        <h4>🤖 OpenAI</h4>
                        {hasOpenAI ? (
                          <>
                            <p className="comparison-meta">{comparison.openai.backlinks.length} backlinks</p>
                            <ul className="backlinks-list">
                              {comparison.openai.backlinks.map((backlink, index) => (
                                <li key={index} className="backlink-item">
                                  {backlink.description && (
                                    <p className="backlink-description">{backlink.description}</p>
                                  )}
                                  <a 
                                    href={backlink.url} 
                                    target="_blank" 
                                    rel="noopener noreferrer"
                                    className="backlink-anchor-text"
                                  >
                                    {backlink.anchor_text}
                                    <svg className="backlink-external-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                                      <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
                                      <polyline points="15 3 21 3 21 9"></polyline>
                                      <line x1="10" y1="14" x2="21" y2="3"></line>
                                    </svg>
                                  </a>
                                  <span className="backlink-url-small">{backlink.url}</span>
                                </li>
                              ))}
                            </ul>
                          </>
                        ) : (
                          <p className="no-results-text">Klik på knappen ovenfor for at generere</p>
                        )}
                      </div>

                      {/* Gemini Column */}
                      <div className={`comparison-column comparison-gemini ${hasGemini ? 'has-results' : 'no-results'}`}>
                        <h4>✨ Gemini 3 Pro</h4>
                        {hasGemini ? (
                          <>
                            <p className="comparison-meta">{comparison.gemini.backlinks.length} backlinks</p>
                            <ul className="backlinks-list">
                              {comparison.gemini.backlinks.map((backlink, index) => (
                                <li key={index} className="backlink-item">
                                  {backlink.description && (
                                    <p className="backlink-description">{backlink.description}</p>
                                  )}
                                  <a 
                                    href={backlink.url} 
                                    target="_blank" 
                                    rel="noopener noreferrer"
                                    className="backlink-anchor-text"
                                  >
                                    {backlink.anchor_text}
                                    <svg className="backlink-external-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                                      <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
                                      <polyline points="15 3 21 3 21 9"></polyline>
                                      <line x1="10" y1="14" x2="21" y2="3"></line>
                                    </svg>
                                  </a>
                                  <span className="backlink-url-small">{backlink.url}</span>
                                </li>
                              ))}
                            </ul>
                          </>
                        ) : (
                          <p className="no-results-text">Klik på knappen ovenfor for at generere</p>
                        )}
                      </div>
                    </div>
                  )
                }
                
                // Show saved backlinks if no comparison results yet
                if (hasSavedBacklinks) {
                  return (
                    <>
                      <p className="backlinks-info">
                        Gemt: {formatDate(selectedArticle.backlinks_generated_at)}
                      </p>
                      <div className="backlinks-intro">
                        <p>Disse links kan bruges i nyhedsartiklen:</p>
                      </div>
                      <ul className="backlinks-list">
                        {selectedArticle.backlinks.map((backlink, index) => (
                          <li key={index} className="backlink-item">
                            {backlink.description && (
                              <p className="backlink-description">{backlink.description}</p>
                            )}
                            <a 
                              href={backlink.url} 
                              target="_blank" 
                              rel="noopener noreferrer"
                              className="backlink-anchor-text"
                              title={`Åbn ${backlink.url} i ny fane`}
                            >
                              {backlink.anchor_text}
                              <svg className="backlink-external-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
                                <polyline points="15 3 21 3 21 9"></polyline>
                                <line x1="10" y1="14" x2="21" y2="3"></line>
                              </svg>
                            </a>
                            <a 
                              href={backlink.url} 
                              target="_blank" 
                              rel="noopener noreferrer"
                              className="backlink-url-display"
                              title="Åbn i ny fane"
                            >
                              {backlink.url}
                            </a>
                          </li>
                        ))}
                      </ul>
                    </>
                  )
                }
                
                // No results yet
                return (
                  <p className="no-backlinks-text">Ingen backlinks endnu. Brug knapperne ovenfor for at generere.</p>
                )
              })()}
            </div>
            
            <div className="article-meta-footer">
              <p><strong>URL:</strong> <a href={selectedArticle.url} target="_blank" rel="noopener noreferrer">{selectedArticle.url}</a></p>
              {selectedArticle.last_modified && (
                <p><strong>Opdateret:</strong> {formatDate(selectedArticle.last_modified)}</p>
              )}
              <p><strong>Scrapet:</strong> {formatDate(selectedArticle.scraped_at)}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default App

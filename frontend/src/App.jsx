import { useState, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import './App.css'

const API_BASE = 'http://localhost:8002'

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
  const [scrapingProgress, setScrapingProgress] = useState(null)
  const [stats, setStats] = useState(null)
  const [selectedYear, setSelectedYear] = useState(null)
  const [selectedMonth, setSelectedMonth] = useState(null)
  const [selectedArticle, setSelectedArticle] = useState(null)
  const [backlinkLoading, setBacklinkLoading] = useState({}) // Track which articles are loading
  const [backlinksGenerated, setBacklinksGenerated] = useState(false) // Track if backlinks were just generated
  const [currentPage, setCurrentPage] = useState(1) // Track current page for pagination
  const ARTICLES_PER_PAGE = 12 // Show 12 articles per page

  useEffect(() => {
    fetchStats()
  }, [])

  useEffect(() => {
    // Reset to page 1 when month changes
    setCurrentPage(1)
    if (selectedYear && selectedMonth) {
      fetchNews()
    } else {
      setArticles([])
    }
  }, [selectedYear, selectedMonth])

  const fetchStats = async () => {
    try {
      const response = await fetch(`${API_BASE}/api/news/stats`)
      const data = await response.json()
      setStats(data)
      
      // Auto-select the latest year and month
      if (data.by_year_month) {
        const years = Object.keys(data.by_year_month).sort((a, b) => b - a)
        if (years.length > 0) {
          const latestYear = years[0]
          const months = Object.keys(data.by_year_month[latestYear])
            .filter(key => key !== 'total')
            .sort((a, b) => parseInt(b) - parseInt(a))
          if (months.length > 0) {
            const latestMonth = months[0]
            setSelectedYear(latestYear)
            setSelectedMonth(latestMonth)
          }
        }
      }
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
    setScrapingProgress(null)
    
    let pollInterval = null
    
    try {
      // Start scraping
      const response = await fetch(`${API_BASE}/api/scrape`, {
        method: 'POST'
      })
      
      if (!response.ok) {
        throw new Error('Failed to start scraping')
      }
      
      // Poll for progress
      pollInterval = setInterval(async () => {
        try {
          const statusResponse = await fetch(`${API_BASE}/api/scrape/status`)
          const status = await statusResponse.json()
          
          setScrapingProgress(status)
          
          // If scraping is done, stop polling
          if (!status.is_running) {
            if (pollInterval) {
              clearInterval(pollInterval)
              pollInterval = null
            }
            setScraping(false)
            
            // Show completion message
            const updated = status.updated ?? 0
            const scraped = status.scraped ?? 0
            const failed = status.failed ?? 0
            const skipped = status.skipped ?? 0
            
            let message = `Opdatering fuldført!\nOpdateret: ${updated}\nScrapet: ${scraped}\nFejlet: ${failed}\nSprunget over: ${skipped}`
            if (status.error) {
              message += `\n\nFejl: ${status.error}`
            }
            alert(message)
            
            // Refresh data
            fetchStats()
            fetchNews()
            
            // Clear progress after a moment
            setTimeout(() => setScrapingProgress(null), 2000)
          }
        } catch (error) {
          console.error('Error polling scraping status:', error)
          if (pollInterval) {
            clearInterval(pollInterval)
            pollInterval = null
          }
          setScraping(false)
        }
      }, 500) // Poll every 500ms
    } catch (error) {
      console.error('Error starting scraping:', error)
      alert('Fejl ved start af opdatering')
      setScraping(false)
      setScrapingProgress(null)
      if (pollInterval) {
        clearInterval(pollInterval)
      }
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

  // Check if article is loading
  const isLoading = (articleId) => {
    return backlinkLoading[articleId] || false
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
    const apiUrl = `${API_BASE}/api/news/${article.year}/${monthFormatted}/${filename}/backlinks-all`
    
    console.log('Generating both internal and external backlinks for:', {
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

      // Update articles list locally with new backlinks
      setArticles(prevArticles =>
        prevArticles.map(a => {
          if (a.year === article.year && a.month === article.month && getFilenameFromUrl(a.url) === filename) {
            return {
              ...a,
              backlinks: data.backlinks || a.backlinks || [],
              external_backlinks: data.external_backlinks || a.external_backlinks || [],
              backlinks_generated_at: data.backlinks && data.backlinks.length > 0 ? new Date().toISOString() : a.backlinks_generated_at,
              external_backlinks_generated_at: data.external_backlinks && data.external_backlinks.length > 0 ? new Date().toISOString() : a.external_backlinks_generated_at
            }
          }
          return a
        })
      )

      // Update selected article if it's open
      if (selectedArticle && selectedArticle.year === article.year &&
          selectedArticle.month === article.month &&
          getFilenameFromUrl(selectedArticle.url) === filename) {
        setSelectedArticle({
          ...selectedArticle,
          backlinks: data.backlinks || selectedArticle.backlinks || [],
          external_backlinks: data.external_backlinks || selectedArticle.external_backlinks || [],
          backlinks_generated_at: data.backlinks && data.backlinks.length > 0 ? new Date().toISOString() : selectedArticle.backlinks_generated_at,
          external_backlinks_generated_at: data.external_backlinks && data.external_backlinks.length > 0 ? new Date().toISOString() : selectedArticle.external_backlinks_generated_at
        })
      }
      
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
        <h1>Generer backlinks til dine nyheder</h1>
        <button 
          onClick={startScraping} 
          disabled={scraping}
          className="scrape-button"
        >
          {scraping ? 'Opdaterer...' : 'Opdater Scraping'}
        </button>
      </header>
      
      {scrapingProgress && scrapingProgress.is_running && (
        <div className="scraping-progress">
          <div className="progress-header">
            <h3>Opdaterer nyheder...</h3>
            <span className="progress-text">
              {scrapingProgress.current} / {scrapingProgress.total} sider
            </span>
          </div>
          <div className="progress-bar-container">
            <div 
              className="progress-bar" 
              style={{ width: `${scrapingProgress.progress_percent || 0}%` }}
            ></div>
          </div>
          <div className="progress-stats">
            <span>Opdateret: {scrapingProgress.updated ?? 0}</span>
            <span>Scrapet: {scrapingProgress.scraped ?? 0}</span>
            <span>Fejlet: {scrapingProgress.failed ?? 0}</span>
            <span>Sprunget over: {scrapingProgress.skipped ?? 0}</span>
          </div>
          {scrapingProgress.current_url && (
            <div className="progress-current-url">
              Nuværende: {scrapingProgress.current_url}
            </div>
          )}
        </div>
      )}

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
              <label>Måned: <span style={{color: '#e74c3c', fontWeight: 'bold'}}>*</span></label>
              <select 
                value={selectedMonth || ''} 
                onChange={(e) => setSelectedMonth(e.target.value || null)}
              >
                <option value="">-- Vælg måned --</option>
                {getAvailableMonths(selectedYear).map(month => (
                  <option key={month} value={month}>
                    {monthNames[month] || month}
                  </option>
                ))}
              </select>
              <small style={{color: '#888', marginTop: '0.5rem', display: 'block'}}>Du skal vælge en måned for at se artikler</small>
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
          ) : !selectedYear || !selectedMonth ? (
            <div className="empty-state">
              <p>Vælg både år og måned i filteret for at se artikler.</p>
            </div>
          ) : articles.length === 0 ? (
            <div className="empty-state">
              <p>Ingen nyheder fundet for den valgte måned.</p>
            </div>
          ) : (
            <>
              {/* Calculate paginated articles */}
              {(() => {
                const startIdx = (currentPage - 1) * ARTICLES_PER_PAGE
                const endIdx = startIdx + ARTICLES_PER_PAGE
                const paginatedArticles = articles.slice(startIdx, endIdx)
                const totalPages = Math.ceil(articles.length / ARTICLES_PER_PAGE)
                
                return (
                  <>
                    <div className="articles-list">
                      {paginatedArticles.map((article, index) => (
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
                          </div>
                          <div className="article-card-actions">
                            {(article.backlinks && article.backlinks.length > 0) || (article.external_backlinks && article.external_backlinks.length > 0) ? (
                              <button
                                className="backlink-button backlink-button-has-backlinks"
                                onClick={(e) => {
                                  e.stopPropagation()
                                  setSelectedArticle(article)
                                }}
                                disabled={isLoading(getArticleId(article))}
                                title="Klik for at se links"
                              >
                                {`Vis ${(article.backlinks?.length || 0) + (article.external_backlinks?.length || 0)} link${((article.backlinks?.length || 0) + (article.external_backlinks?.length || 0)) !== 1 ? 's' : ''}`}
                              </button>
                            ) : null}
                            <div className="provider-buttons">
                              {(!article.backlinks || article.backlinks.length === 0) && (
                                <button
                                  className={`provider-button provider-gemini ${isLoading(getArticleId(article)) ? 'loading' : ''}`}
                                  onClick={(e) => generateBacklinks(article, e)}
                                  disabled={isLoading(getArticleId(article))}
                                  title="Generer backlinks med Google Gemini 3 Pro (med Google Search)"
                                >
                                  {isLoading(getArticleId(article)) ? '⏳' : '✨'} Generere backlinks
                                </button>
                              )}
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
                    
                    {/* Pagination controls */}
                    {totalPages > 1 && (
                      <div className="pagination">
                        <button 
                          onClick={() => setCurrentPage(1)} 
                          disabled={currentPage === 1}
                          className="pagination-button"
                        >
                          « Første
                        </button>
                        <button 
                          onClick={() => setCurrentPage(currentPage - 1)} 
                          disabled={currentPage === 1}
                          className="pagination-button"
                        >
                          ‹ Forrige
                        </button>
                        <span className="pagination-info">
                          Side {currentPage} af {totalPages}
                        </span>
                        <button 
                          onClick={() => setCurrentPage(currentPage + 1)} 
                          disabled={currentPage === totalPages}
                          className="pagination-button"
                        >
                          Næste ›
                        </button>
                        <button 
                          onClick={() => setCurrentPage(totalPages)} 
                          disabled={currentPage === totalPages}
                          className="pagination-button"
                        >
                          Sidste »
                        </button>
                      </div>
                    )}
                  </>
                )
              })()}
            </>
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
              <h3>Links</h3>
              
              {/* Generate buttons in modal */}
              {(!selectedArticle.backlinks || selectedArticle.backlinks.length === 0) && 
               (!selectedArticle.external_backlinks || selectedArticle.external_backlinks.length === 0) && (
                <div className="modal-provider-buttons">
                  <button
                    className={`provider-button provider-gemini ${isLoading(getArticleId(selectedArticle)) ? 'loading' : ''}`}
                    onClick={(e) => generateBacklinks(selectedArticle, e)}
                    disabled={isLoading(getArticleId(selectedArticle))}
                  >
                    {isLoading(getArticleId(selectedArticle)) ? '⏳ Genererer...' : '✨ Generere links'}
                  </button>
                </div>
              )}

              {/* Internal Backlinks display */}
              {(() => {
                const hasSavedBacklinks = selectedArticle.backlinks?.length > 0
                
                if (hasSavedBacklinks) {
                  return (
                    <>
                      <div className="backlinks-subsection">
                        <h4>Relevante sider fra Randers.dk</h4>
                        <p className="backlinks-info">
                          Gemt: {formatDate(selectedArticle.backlinks_generated_at)}
                        </p>
                        <ul className="backlinks-list">
                          {selectedArticle.backlinks.map((backlink, index) => (
                            <li key={index} className="backlink-item">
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
                              {backlink.description && (
                                <p className="backlink-description">{backlink.description}</p>
                              )}
                            </li>
                          ))}
                        </ul>
                      </div>
                    </>
                  )
                }
                
                return null
              })()}

              {/* External Backlinks display */}
              {(() => {
                const hasExternalBacklinks = selectedArticle.external_backlinks?.length > 0
                
                if (hasExternalBacklinks) {
                  return (
                    <>
                      <div className="backlinks-subsection external-backlinks">
                        <h4>Forslag til eksterne links</h4>
                        <p className="backlinks-info">
                          Gemt: {formatDate(selectedArticle.external_backlinks_generated_at)}
                        </p>
                        <ul className="backlinks-list">
                          {selectedArticle.external_backlinks.map((backlink, index) => (
                            <li key={index} className="backlink-item external-backlink-item">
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
                              {backlink.description && (
                                <p className="backlink-description">{backlink.description}</p>
                              )}
                            </li>
                          ))}
                        </ul>
                      </div>
                    </>
                  )
                }
                
                return null
              })()}

              {/* No backlinks message */}
              {(!selectedArticle.backlinks || selectedArticle.backlinks.length === 0) && 
               (!selectedArticle.external_backlinks || selectedArticle.external_backlinks.length === 0) && (
                <p className="no-backlinks-text">Ingen links endnu. Brug knappen ovenfor for at generere.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default App

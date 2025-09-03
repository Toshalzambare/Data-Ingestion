import React, { useState, useEffect } from 'react';
import './GeneralCitationPanel.css';

const GeneralCitationPanel = ({ 
  citations = [], 
  onCitationClick, 
  onToggleExpand,
  expandedCitations = new Set()
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [filteredCitations, setFilteredCitations] = useState(citations);

  // Filter citations based on search
  useEffect(() => {
    if (!searchTerm) {
      setFilteredCitations(citations);
    } else {
      const filtered = citations.filter(citation => 
        citation.file_name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
        citation.chunk_content?.toLowerCase().includes(searchTerm.toLowerCase())
      );
      setFilteredCitations(filtered);
    }
  }, [citations, searchTerm]);

  const handleExport = () => {
    // Export citations as markdown
    const markdown = citations.map((citation, index) => 
      `## Citation ${index + 1}\n` +
      `**File:** ${citation.file_name}\n` +
      `**Content:** ${citation.chunk_content}\n` +
      `${citation.score ? `**Relevance:** ${(citation.score * 100).toFixed(1)}%\n` : ''}\n`
    ).join('\n---\n\n');

    const blob = new Blob([markdown], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `citations_${new Date().toISOString().split('T')[0]}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleCopyAll = () => {
    const text = citations.map((citation, index) => 
      `[${index + 1}] ${citation.file_name}\n${citation.chunk_content}`
    ).join('\n\n');
    
    navigator.clipboard.writeText(text).then(() => {
      // Show feedback
      const button = document.querySelector('.citation-copy-all');
      if (button) {
        const originalText = button.textContent;
        button.textContent = 'Copied!';
        setTimeout(() => {
          button.textContent = originalText;
        }, 2000);
      }
    });
  };

  const truncateText = (text, maxLength = 150) => {
    if (!text || text.length <= maxLength) return text;
    return text.substring(0, maxLength) + '...';
  };

  return (
    <div className="citation-panel">
      <div className="citation-panel-header">
        <h3>
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
            <path d="M9 2a1 1 0 000 2h2a1 1 0 100-2H9z" fill="currentColor"/>
            <path d="M4 5a2 2 0 012-2 1 1 0 000 2H6a2 2 0 00-2 2v6a2 2 0 002 2h8a2 2 0 002-2V7a2 2 0 00-2-2 1 1 0 100-2 2 2 0 012 2v8a2 2 0 01-2 2H6a2 2 0 01-2-2V5z" fill="currentColor"/>
          </svg>
          Citations
        </h3>
        <span className="citation-count">{citations.length} sources</span>
      </div>

      {citations.length > 0 && (
        <div className="citation-panel-tools">
          <div className="citation-search">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <circle cx="7" cy="7" r="5" stroke="currentColor" strokeWidth="1.5"/>
              <path d="M11 11L14 14" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
            </svg>
            <input
              type="text"
              placeholder="Search citations..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>
        </div>
      )}

      <div className="citation-panel-content">
        {filteredCitations.length > 0 ? (
          <div className="citation-list">
            {filteredCitations.map((citation, index) => {
              const citationKey = `${citation.id || index}`;
              const isExpanded = expandedCitations.has(citationKey);
              
              return (
                <div
                  key={citationKey}
                  className={`citation-card ${isExpanded ? 'expanded' : ''}`}
                >
                  <div 
                    className="citation-header"
                    onClick={() => onCitationClick(citation)}
                  >
                    <div className="citation-number">[{citation.id || index + 1}]</div>
                    <div className="citation-info">
                      <div className="citation-filename">
                        <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                          <path d="M2 2C2 1.44772 2.44772 1 3 1H8L12 5V12C12 12.5523 11.5523 13 11 13H3C2.44772 13 2 12.5523 2 12V2Z" stroke="currentColor"/>
                          <path d="M8 1V5H12" stroke="currentColor"/>
                        </svg>
                        {citation.file_name}
                      </div>
                      {citation.score && (
                        <div className="citation-score">
                          <span className="score-value">
                            {(citation.score * 100).toFixed(0)}%
                          </span>
                        </div>
                      )}
                    </div>
                  </div>
                  
                  <div className="citation-content">
                    <div className="citation-text">
                      {isExpanded 
                        ? citation.chunk_content 
                        : truncateText(citation.chunk_content)
                      }
                    </div>
                    
                    {citation.chunk_content && citation.chunk_content.length > 150 && (
                      <button
                        className="citation-expand-btn"
                        onClick={(e) => {
                          e.stopPropagation();
                          onToggleExpand(citationKey);
                        }}
                      >
                        {isExpanded ? (
                          <>
                            <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                              <path d="M3 8L6 5L9 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
                            </svg>
                            Show less
                          </>
                        ) : (
                          <>
                            <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                              <path d="M3 4L6 7L9 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
                            </svg>
                            Show more
                          </>
                        )}
                      </button>
                    )}
                  </div>
                  
                  <div className="citation-actions">
                    <button
                      className="citation-action-btn"
                      onClick={(e) => {
                        e.stopPropagation();
                        navigator.clipboard.writeText(citation.chunk_content);
                      }}
                      title="Copy content"
                    >
                      <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                        <rect x="4" y="4" width="8" height="8" rx="1" stroke="currentColor"/>
                        <path d="M10 2H2V10" stroke="currentColor"/>
                      </svg>
                    </button>
                    
                    <button
                      className="citation-action-btn"
                      onClick={(e) => {
                        e.stopPropagation();
                        onCitationClick(citation);
                      }}
                      title="View full file"
                    >
                      <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                        <circle cx="7" cy="7" r="3" stroke="currentColor"/>
                        <path d="M7 2C10 2 12 7 12 7S10 12 7 12S2 7 2 7S4 2 7 2Z" stroke="currentColor"/>
                      </svg>
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        ) : searchTerm ? (
          <div className="citation-empty">
            <svg width="48" height="48" viewBox="0 0 48 48" fill="none">
              <circle cx="20" cy="20" r="14" stroke="currentColor" strokeWidth="2"/>
              <path d="M32 32L40 40" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
            </svg>
            <p>No citations match your search</p>
            <span>Try different keywords</span>
          </div>
        ) : (
          <div className="citation-empty">
            <svg width="48" height="48" viewBox="0 0 48 48" fill="none">
              <rect x="8" y="8" width="32" height="32" rx="4" stroke="currentColor" strokeWidth="2"/>
              <path d="M16 20H32M16 28H28" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
            </svg>
            <p>No citations yet</p>
            <span>Citations from your questions will appear here</span>
          </div>
        )}
      </div>

      {citations.length > 0 && (
        <div className="citation-panel-footer">
          <button 
            className="citation-action-btn citation-copy-all"
            onClick={handleCopyAll}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <rect x="5" y="5" width="9" height="9" rx="1" stroke="currentColor" strokeWidth="1.5"/>
              <path d="M11 3H3V11" stroke="currentColor" strokeWidth="1.5"/>
            </svg>
            Copy All
          </button>
          
          <button 
            className="citation-action-btn"
            onClick={handleExport}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M8 2V10M8 10L5 7M8 10L11 7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
              <path d="M2 11V13C2 13.5523 2.44772 14 3 14H13C13.5523 14 14 13.5523 14 13V11" stroke="currentColor" strokeWidth="1.5"/>
            </svg>
            Export
          </button>
        </div>
      )}
    </div>
  );
};

export default GeneralCitationPanel;
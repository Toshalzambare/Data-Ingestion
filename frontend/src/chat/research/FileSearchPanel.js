import React, { useState } from 'react';
import './FileSearchPanel.css';

const FileSearchPanel = ({ 
  searchResults = [], 
  focusSessions = [],
  onCitationClick, 
  onPinFile,
  pinnedFiles = [],
  onResumeSession,
  onDeleteSession,
  onOpenFile,
  onRemoveSearchResult  // New callback to remove search result
}) => {
  console.log('FileSearchPanel received searchResults:', searchResults);
  const [expandedCitations, setExpandedCitations] = useState(new Set());
  const [searchTerm, setSearchTerm] = useState('');

  const toggleExpanded = (citationId) => {
    setExpandedCitations(prev => {
      const newSet = new Set(prev);
      if (newSet.has(citationId)) {
        newSet.delete(citationId);
      } else {
        newSet.add(citationId);
      }
      return newSet;
    });
  };

  const isPinned = (file) => {
    // Check by file_name since file_id might be empty
    return pinnedFiles?.some(f => 
      (f.file_id && f.file_id === file.file_id) || 
      (f.file_name === file.file_name)
    );
  };

  // Filter search results based on search term
  const filteredResults = searchTerm
    ? searchResults.filter(result => 
        result.file_name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
        result.chunk_content?.toLowerCase().includes(searchTerm.toLowerCase())
      )
    : searchResults;
    
  console.log('Filtered results to display:', filteredResults);

  return (
    <div className="file-search-panel">
      {/* Focus Sessions Section */}
      {focusSessions && focusSessions.length > 0 && (
        <div className="focus-sessions-section">
          <div className="section-header">
            <h4>
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5"/>
                <circle cx="8" cy="8" r="2" fill="currentColor"/>
              </svg>
              Saved Focus Sessions
            </h4>
          </div>
          <div className="focus-sessions-list">
            {focusSessions.filter(fs => fs.state !== 'active').map((session) => (
              <div key={session.id} className="focus-session-card">
                <div className="session-info">
                  <span className="session-name">{session.name}</span>
                  <span className="session-files">{session.focus_files?.length || 0} files</span>
                </div>
                <div className="session-actions">
                  <button 
                    className="resume-btn"
                    onClick={() => onResumeSession(session)}
                    title="Resume this focus session"
                  >
                    <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                      <polygon points="5,3 11,7 5,11" fill="currentColor"/>
                    </svg>
                    Resume
                  </button>
                  <button 
                    className="delete-btn"
                    onClick={() => onDeleteSession(session.id)}
                    title="Delete this session"
                  >
                    <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                      <path d="M10 4L4 10M4 4L10 10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
                    </svg>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      
      {/* Search Results Section */}
      <div className="panel-header">
        <h3>
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
            <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5"/>
            <path d="M13 13L18 18" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
          </svg>
          Search Results
        </h3>
      </div>

      {searchResults.length > 0 && (
        <div className="panel-search">
          <input
            type="text"
            placeholder="Filter results..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>
      )}

      <div className="panel-content">
        <div className="search-results-list">
          {searchResults.length === 0 ? (
            <div className="empty-state">
              <svg width="48" height="48" viewBox="0 0 48 48" fill="none">
                <circle cx="20" cy="20" r="14" stroke="currentColor" strokeWidth="2"/>
                <path d="M32 32L40 40" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
              </svg>
              <p>No search results yet</p>
              <span>Search for files to begin your research</span>
            </div>
          ) : filteredResults.length === 0 ? (
            <div className="empty-state">
              <p>No files match your filter</p>
              <span>Try different keywords</span>
            </div>
          ) : (
            filteredResults.map((result, index) => (
              <div key={result.searchId || result.file_id || `search_${index}`} className="search-result-card">
                <div className="result-header">
                  <div className="result-info" onClick={() => onCitationClick(result)}>
                    <div className="result-filename">
                      <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                        <path d="M3 2C3 1.44772 3.44772 1 4 1H9L13 5V14C13 14.5523 12.5523 15 12 15H4C3.44772 15 3 14.5523 3 14V2Z" stroke="currentColor"/>
                        <path d="M9 1V5H13" stroke="currentColor"/>
                      </svg>
                      <span className="file-name-text">{result.file_name}</span>
                    </div>
                    {(result.score || result.relevance_score) && (
                      <div className="result-score">
                        {((result.score || result.relevance_score) * 100).toFixed(0)}% match
                      </div>
                    )}
                  </div>
                  <div className="result-actions">
                    <button
                      className={`pin-button ${isPinned(result) ? 'pinned' : ''}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        if (!isPinned(result)) {
                          onPinFile(result);
                        }
                      }}
                      title={isPinned(result) ? 'Already pinned' : 'Pin to Focus'}
                    >
                      <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                        <path d="M8 1L7 5L3 5L6 8L5 12L8 10L11 12L10 8L13 5L9 5L8 1Z" 
                          stroke="currentColor" 
                          fill={isPinned(result) ? 'currentColor' : 'none'}
                          strokeWidth="1.5"/>
                      </svg>
                      <span className="button-text">Pin</span>
                    </button>
                    <button
                      className="action-button preview-button"
                      onClick={() => onCitationClick(result)}
                      title="Preview file"
                    >
                      <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                        <path d="M8 3C4.5 3 2 8 2 8s2.5 5 6 5 6-5 6-5-2.5-5-6-5z" stroke="currentColor" strokeWidth="1.5"/>
                        <circle cx="8" cy="8" r="2" stroke="currentColor" strokeWidth="1.5"/>
                      </svg>
                      <span className="button-text">Preview</span>
                    </button>
                    {onOpenFile && (
                      <button
                        className="action-button open-button"
                        onClick={() => onOpenFile(result)}
                        title="Open file"
                      >
                        <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                          <path d="M10 2H14V6M14 2L8 8M14 9V14H2V2H7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
                        </svg>
                        <span className="button-text">Open</span>
                      </button>
                    )}
                    {onRemoveSearchResult && (
                      <button
                        className="action-button remove-button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onRemoveSearchResult(index);
                        }}
                        title="Remove from search results"
                      >
                        <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                          <path d="M4 4L12 12M12 4L4 12" stroke="#ef4444" strokeWidth="2" strokeLinecap="round"/>
                        </svg>
                      </button>
                    )}
                  </div>
                </div>
                
                <div className="result-content">
                  <div className="result-text">
                    {expandedCitations.has(`search_${index}`)
                      ? (result.chunk_content || result.description || 'No preview available')
                      : ((result.chunk_content || result.description || 'No preview available').substring(0, 200) + 
                         ((result.chunk_content || result.description || '').length > 200 ? '...' : ''))
                    }
                  </div>
                  
                  {(result.chunk_content || result.description) && 
                   (result.chunk_content || result.description).length > 200 && (
                    <button
                      className="expand-button"
                      onClick={() => toggleExpanded(`search_${index}`)}
                    >
                      {expandedCitations.has(`search_${index}`) ? 'Show less' : 'Show more'}
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};

export default FileSearchPanel;
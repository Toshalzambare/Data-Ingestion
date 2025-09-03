import React, { useState } from 'react';
import './FileSearchPanel.css';

const FileSearchPanel = ({ 
  searchResults = [], 
  onCitationClick, 
  onPinFile,
  pinnedFiles = []
}) => {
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

  const isPinned = (fileId) => {
    return pinnedFiles?.some(f => f.file_id === fileId);
  };

  // Filter search results based on search term
  const filteredResults = searchTerm
    ? searchResults.filter(result => 
        result.file_name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
        result.chunk_content?.toLowerCase().includes(searchTerm.toLowerCase())
      )
    : searchResults;

  return (
    <div className="file-search-panel">
      <div className="panel-header">
        <h3>
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
            <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.5"/>
            <path d="M13 13L18 18" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
          </svg>
          Search Results
        </h3>
        {searchResults.length > 0 && (
          <span className="result-count">{searchResults.length} files found</span>
        )}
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
              <div key={`search_${index}`} className="search-result-card">
                <div 
                  className="result-header"
                  onClick={() => onCitationClick(result)}
                >
                  <div className="result-info">
                    <div className="result-filename">
                      <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                        <path d="M3 2C3 1.44772 3.44772 1 4 1H9L13 5V14C13 14.5523 12.5523 15 12 15H4C3.44772 15 3 14.5523 3 14V2Z" stroke="currentColor"/>
                        <path d="M9 1V5H13" stroke="currentColor"/>
                      </svg>
                      {result.file_name}
                    </div>
                    {(result.score || result.relevance_score) && (
                      <div className="result-score">
                        {((result.score || result.relevance_score) * 100).toFixed(0)}% match
                      </div>
                    )}
                  </div>
                  <button
                    className={`pin-button ${isPinned(result.file_id) ? 'pinned' : ''}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      if (!isPinned(result.file_id)) {
                        onPinFile(result);
                      }
                    }}
                    title={isPinned(result.file_id) ? 'Already pinned' : 'Pin to Focus'}
                  >
                    <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                      <path d="M10 2L8 8L2 8L7 12L5 18L10 14L15 18L13 12L18 8L12 8L10 2Z" 
                        stroke="currentColor" 
                        fill={isPinned(result.file_id) ? 'currentColor' : 'none'}
                        strokeWidth="1.5"/>
                    </svg>
                    {isPinned(result.file_id) ? 'Pinned' : 'Pin to Focus'}
                  </button>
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
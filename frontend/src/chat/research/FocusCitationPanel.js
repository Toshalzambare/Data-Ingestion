import React, { useState, useEffect } from 'react';
import './FocusCitationPanel.css';

const FocusCitationPanel = ({ 
  focusSession,
  citations = [],
  onCitationClick,
  onExitFocus
}) => {
  const [expandedCitations, setExpandedCitations] = useState(new Set());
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

  const truncateText = (text, maxLength = 150) => {
    if (!text || text.length <= maxLength) return text;
    return text.substring(0, maxLength) + '...';
  };

  const handleExport = () => {
    const markdown = [
      `# Focus Session: ${focusSession?.name}`,
      `\n## Focus Files (${focusSession?.focus_files?.length || 0})`,
      ...(focusSession?.focus_files || []).map(f => `- ${f.file_name}`),
      `\n## Citations (${citations.length})`,
      ...citations.map((citation, index) => 
        `### Citation ${index + 1}\n` +
        `**File:** ${citation.file_name}\n` +
        `**Content:** ${citation.chunk_content}\n`
      )
    ].join('\n');

    const blob = new Blob([markdown], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `focus_${focusSession?.name?.replace(/[^a-z0-9]/gi, '_')}_citations.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="focus-citation-panel">
      <div className="panel-header focus-mode">
        <div className="header-top">
          <h3>
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
              <circle cx="10" cy="10" r="8" stroke="currentColor" strokeWidth="1.5"/>
              <circle cx="10" cy="10" r="3" fill="currentColor"/>
            </svg>
            Focus Mode Citations
          </h3>
          <button 
            className="exit-focus-btn"
            onClick={onExitFocus}
            title="Exit Focus Mode"
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M12 4L4 12M4 4L12 12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
            </svg>
          </button>
        </div>
        
        {focusSession && (
          <div className="focus-info">
            <span className="focus-name">{focusSession.name}</span>
            <span className="focus-files">
              {focusSession.focus_files?.length || 0} files • {citations.length} citations
            </span>
          </div>
        )}
      </div>

      {citations.length > 0 && (
        <div className="panel-tools">
          <div className="citation-search">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <circle cx="7" cy="7" r="5" stroke="currentColor" strokeWidth="1.5"/>
              <path d="M11 11L14 14" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
            </svg>
            <input
              type="text"
              placeholder="Search focus citations..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>
        </div>
      )}

      <div className="panel-content">
        {filteredCitations.length > 0 ? (
          <div className="citations-list">
            {filteredCitations.map((citation, index) => {
              const citationKey = `focus_${citation.id || index}`;
              const isExpanded = expandedCitations.has(citationKey);
              
              return (
                <div
                  key={citationKey}
                  className={`citation-card focus-citation ${isExpanded ? 'expanded' : ''}`}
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
                        <span title={citation.file_name}>{citation.file_name}</span>
                      </div>
                      {citation.score && (
                        <div className="citation-score">
                          {(citation.score * 100).toFixed(0)}%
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
                          toggleExpanded(citationKey);
                        }}
                      >
                        {isExpanded ? 'Show less' : 'Show more'}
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
                      className="citation-action-btn view-file-btn"
                      onClick={(e) => {
                        e.stopPropagation();
                        // Add the file_url for MinIO access
                        const citationWithUrl = {
                          ...citation,
                          file_url: `http://localhost:9000/documents/${encodeURIComponent(citation.file_name || '')}`
                        };
                        // Pass citation with openInWindow flag for preview
                        onCitationClick(citationWithUrl, true);
                      }}
                      title="View full file with preview"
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
          <div className="empty-state">
            <p>No citations match your search</p>
            <span>Try different keywords</span>
          </div>
        ) : (
          <div className="empty-state">
            <svg width="48" height="48" viewBox="0 0 48 48" fill="none">
              <circle cx="24" cy="24" r="20" stroke="currentColor" strokeWidth="2"/>
              <circle cx="24" cy="24" r="8" fill="currentColor" opacity="0.2"/>
              <circle cx="24" cy="24" r="4" fill="currentColor"/>
            </svg>
            <p>No citations in focus mode yet</p>
            <span>Ask questions about your focused files</span>
          </div>
        )}
      </div>

      {citations.length > 0 && (
        <div className="panel-footer">
          <button 
            className="citation-action-btn"
            onClick={handleExport}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M8 2V10M8 10L5 7M8 10L11 7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
              <path d="M2 11V13C2 13.5523 2.44772 14 3 14H14C14.5523 14 15 13.5523 15 13V11" stroke="currentColor" strokeWidth="1.5"/>
            </svg>
            Export Focus Citations
          </button>
        </div>
      )}
    </div>
  );
};

export default FocusCitationPanel;
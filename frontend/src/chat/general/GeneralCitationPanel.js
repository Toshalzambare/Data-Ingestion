import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from '../../config/api';
import './GeneralCitationPanel.css';

const GeneralCitationPanel = ({ 
  citations = [], 
  onCitationClick, 
  currentQuestion = null,  // Pass the current question for context
  onRemoveCitation,  // Callback to remove a single citation
  onRemoveFile  // Callback to remove all citations from a file
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [groupedCitations, setGroupedCitations] = useState({});
  const [expandedFiles, setExpandedFiles] = useState(new Set());

  // Group citations by file name
  useEffect(() => {
    const grouped = {};
    citations.forEach(citation => {
      const fileName = citation.file_name;
      if (!grouped[fileName]) {
        grouped[fileName] = {
          file_name: fileName,
          file_id: citation.file_id,
          excerpts: []
        };
      }
      grouped[fileName].excerpts.push({
        id: citation.id,
        db_id: citation.db_id || citation.id,  // Use db_id if available, fallback to id
        chunk_content: citation.chunk_content,
        score: citation.score,
        timestamp: citation.timestamp || Date.now(),
        question: citation.question || currentQuestion  // Store question for context
      });
    });
    
    // Sort excerpts within each file by ID (to maintain citation order)
    Object.values(grouped).forEach(fileData => {
      fileData.excerpts.sort((a, b) => a.id - b.id);
    });
    
    // Filter based on search term
    if (searchTerm) {
      const filtered = {};
      Object.entries(grouped).forEach(([fileName, data]) => {
        if (fileName.toLowerCase().includes(searchTerm.toLowerCase()) ||
            data.excerpts.some(e => e.chunk_content?.toLowerCase().includes(searchTerm.toLowerCase()))) {
          filtered[fileName] = data;
        }
      });
      setGroupedCitations(filtered);
    } else {
      setGroupedCitations(grouped);
    }
  }, [citations, searchTerm, currentQuestion]);

  const toggleFileExpanded = (fileName) => {
    setExpandedFiles(prev => {
      const newSet = new Set(prev);
      if (newSet.has(fileName)) {
        newSet.delete(fileName);
      } else {
        newSet.add(fileName);
      }
      return newSet;
    });
  };

  const truncateText = (text, maxLength = 100) => {
    if (!text || text.length <= maxLength) return text;
    return text.substring(0, maxLength) + '...';
  };

  const handleExport = () => {
    const citationLines = [];
    Object.entries(groupedCitations).forEach(([fileName, fileData]) => {
      citationLines.push(`### ${fileName}`);
      fileData.excerpts.forEach((excerpt) => {
        citationLines.push(`**[${excerpt.id}]** ${excerpt.chunk_content}\n`);
      });
    });
    
    const markdown = [
      `# General Chat Citations`,
      `\n## Total Citations: ${citations.length}`,
      `\n## Files Referenced: ${Object.keys(groupedCitations).length}`,
      `\n## Citations by File\n`,
      ...citationLines
    ].join('\n');

    const blob = new Blob([markdown], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `general_citations_${new Date().toISOString().split('T')[0]}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleCopyAll = () => {
    const text = [];
    Object.entries(groupedCitations).forEach(([fileName, fileData]) => {
      text.push(`File: ${fileName}`);
      fileData.excerpts.forEach((excerpt) => {
        text.push(`[${excerpt.id}] ${excerpt.chunk_content}`);
      });
      text.push(''); // Empty line between files
    });
    
    navigator.clipboard.writeText(text.join('\n')).then(() => {
      const button = document.querySelector('.citation-action-btn.copy-all');
      if (button) {
        const originalText = button.innerHTML;
        button.innerHTML = '<svg width="16" height="16" viewBox="0 0 16 16"><path d="M13 2L5 10L2 7" stroke="currentColor" strokeWidth="2" fill="none"/></svg> Copied!';
        setTimeout(() => {
          button.innerHTML = originalText;
        }, 2000);
      }
    });
  };

  return (
    <div className="general-citation-panel">
      <div className="panel-header">
        <h3>
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
            <path d="M9 2a1 1 0 000 2h2a1 1 0 100-2H9z" fill="currentColor"/>
            <path d="M4 5a2 2 0 012-2 1 1 0 000 2H6a2 2 0 00-2 2v6a2 2 0 002 2h8a2 2 0 002-2V7a2 2 0 00-2-2 1 1 0 100-2 2 2 0 012 2v8a2 2 0 01-2 2H6a2 2 0 01-2-2V5z" fill="currentColor"/>
          </svg>
          Knowledge Base Citations
        </h3>
        <span className="citation-count">
          {citations.length} citations • {Object.keys(groupedCitations).length} files
        </span>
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
              placeholder="Search citations..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>
        </div>
      )}

      <div className="panel-content">
        {Object.keys(groupedCitations).length > 0 ? (
          <div className="citations-list">
            {Object.entries(groupedCitations).map(([fileName, fileData]) => {
              const isExpanded = expandedFiles.has(fileName);
              const totalExcerpts = fileData.excerpts.length;
              
              return (
                <div key={fileName} className="file-citation-group">
                  <div 
                    className="file-header"
                    onClick={() => toggleFileExpanded(fileName)}
                  >
                    <div className="file-info">
                      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" className="file-icon">
                        <path d="M3 2C3 1.44772 3.44772 1 4 1H9L13 5V14C13 14.5523 12.5523 15 12 15H4C3.44772 15 3 14.5523 3 14V2Z" stroke="currentColor"/>
                        <path d="M9 1V5H13" stroke="currentColor"/>
                      </svg>
                      <span className="file-name">{fileName}</span>
                      <span className="excerpt-count">
                        {totalExcerpts} {totalExcerpts === 1 ? 'citation' : 'citations'}
                      </span>
                    </div>
                    <div className="file-actions">
                      <button
                        className="expand-toggle"
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleFileExpanded(fileName);
                        }}
                      >
                        <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                          <path d={isExpanded ? "M2 8L6 4L10 8" : "M2 4L6 8L10 4"} stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
                        </svg>
                      </button>
                      <button
                        className="open-file-btn"
                        onClick={(e) => {
                          e.stopPropagation();
                          // Open file directly in original format
                          const fileUrl = `${API_BASE_URL}/api/v2/files/download/${encodeURIComponent(fileName)}`;
                          window.open(fileUrl, '_blank');
                        }}
                        title="Open file"
                      >
                        <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                          <path d="M10 10L13 13M13 13L13 7M13 13L7 13" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
                          <path d="M11 7V3C11 2 10 1 9 1H3C2 1 1 2 1 3V9C1 10 2 11 3 11H7" stroke="currentColor" strokeWidth="1.5"/>
                        </svg>
                      </button>
                      {onRemoveFile && (
                        <button
                          className="remove-file-btn"
                          onClick={(e) => {
                            e.stopPropagation();
                            e.preventDefault();
                            console.log('Remove file clicked:', fileName);
                            onRemoveFile(fileName);
                          }}
                          title="Remove all citations from this file"
                        >
                          <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                            <path d="M3 3L11 11M11 3L3 11" stroke="#ef4444" strokeWidth="2" strokeLinecap="round"/>
                          </svg>
                        </button>
                      )}
                    </div>
                  </div>
                  
                  {isExpanded && (
                    <div className="excerpts-list">
                      {fileData.excerpts.map((excerpt, idx) => (
                        <div 
                          key={`${fileName}_excerpt_${idx}`}
                          className="excerpt-item"
                        >
                          <div className="excerpt-content"
                            onClick={() => {
                              // View specific excerpt with smart highlighting
                              const citationData = {
                                file_name: fileName,
                                file_id: fileData.file_id,
                                chunk_content: excerpt.chunk_content,
                                id: excerpt.id,
                                question: excerpt.question  // Pass question for context-aware highlighting
                              };
                              onCitationClick(citationData);
                            }}
                          >
                            <div className="excerpt-header">
                              <span className="excerpt-number">[{excerpt.id}]</span>
                              {excerpt.score && (
                                <span className="excerpt-score">
                                  {Math.round(excerpt.score * 100)}%
                                </span>
                              )}
                            </div>
                          <div className="excerpt-text">
                            {excerpt.chunk_content && excerpt.chunk_content !== "No relevant sentences found" ? 
                              truncateText(excerpt.chunk_content) : 
                              <span style={{color: '#9ca3af', fontStyle: 'italic'}}>
                                Click to view full citation in context
                              </span>
                            }
                          </div>
                            {excerpt.question && (
                              <div className="excerpt-question">
                                Q: {truncateText(excerpt.question, 50)}
                              </div>
                            )}
                          </div>
                          {onRemoveCitation && (
                            <button
                              className="remove-excerpt-btn"
                              onClick={(e) => {
                                e.stopPropagation();
                                e.preventDefault();
                                console.log('Remove citation clicked:', excerpt.db_id || excerpt.id, fileName);
                                onRemoveCitation(excerpt.db_id || excerpt.id, fileName);
                              }}
                              title="Remove this citation"
                            >
                              <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                                <path d="M2 2L10 10M10 2L2 10" stroke="#ef4444" strokeWidth="1.5" strokeLinecap="round"/>
                              </svg>
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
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
              <rect x="8" y="8" width="32" height="32" rx="4" stroke="currentColor" strokeWidth="2"/>
              <path d="M16 20H32M16 24H32M16 28H28" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
            </svg>
            <p>No citations yet</p>
            <span>Citations will appear here when the assistant references sources</span>
          </div>
        )}
      </div>

      {citations.length > 0 && (
        <div className="panel-footer">
          <button 
            className="citation-action-btn copy-all"
            onClick={handleCopyAll}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M5 2C5 1.44772 5.44772 1 6 1H12C12.5523 1 13 1.44772 13 2V10C13 10.5523 12.5523 11 12 11H11V13C11 13.5523 10.5523 14 10 14H4C3.44772 14 3 13.5523 3 13V5C3 4.44772 3.44772 4 4 4H5V2Z" stroke="currentColor" strokeWidth="1.5"/>
            </svg>
            Copy All
          </button>
          <button 
            className="citation-action-btn"
            onClick={handleExport}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M8 2V10M8 10L5 7M8 10L11 7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
              <path d="M2 11V13C2 13.5523 2.44772 14 3 14H14C14.5523 14 15 13.5523 15 13V11" stroke="currentColor" strokeWidth="1.5"/>
            </svg>
            Export Citations
          </button>
        </div>
      )}
    </div>
  );
};

export default GeneralCitationPanel;
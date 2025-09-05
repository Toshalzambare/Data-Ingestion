import React, { useState, useEffect } from 'react';
import './FocusCitationPanel.css';

const FocusCitationPanel = ({ 
  focusSession,
  citations = [],
  onCitationClick,
  onExitFocus,
  onRemoveCitation,
  onRemoveFile
}) => {
  const [expandedFiles, setExpandedFiles] = useState(new Set());
  const [searchTerm, setSearchTerm] = useState('');
  const [groupedCitations, setGroupedCitations] = useState({});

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
        question: citation.question  // Include the question for context
      });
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
  }, [citations, searchTerm]);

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
      fileData.excerpts.forEach((excerpt, idx) => {
        citationLines.push(`**[${excerpt.id}]** ${excerpt.chunk_content}\n`);
      });
    });
    
    const markdown = [
      `# Focus Session: ${focusSession?.name}`,
      `\n## Focus Files (${focusSession?.focus_files?.length || 0})`,
      ...(focusSession?.focus_files || []).map(f => `- ${f.file_name}`),
      `\n## Citations (${citations.length} total)`,
      ...citationLines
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
        {Object.keys(groupedCitations).length > 0 ? (
          <div className="citations-list">
            {Object.entries(groupedCitations).map(([fileName, fileData]) => {
              const isExpanded = expandedFiles.has(fileName);
              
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
                      <span className="excerpt-count">({fileData.excerpts.length} excerpts)</span>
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
                        className="view-file-btn"
                        onClick={(e) => {
                          e.stopPropagation();
                          // View full file with all excerpts highlighted
                          const citationData = {
                            file_name: fileName,
                            file_id: fileData.file_id,
                            file_url: `/api/v2/files/download/${encodeURIComponent(fileName)}`,
                            all_excerpts: fileData.excerpts.map(e => e.chunk_content),
                            questions: fileData.excerpts.map(e => e.question)  // Pass all questions for context
                          };
                          onCitationClick(citationData, true);
                        }}
                        title="View full file"
                      >
                        <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                          <circle cx="7" cy="7" r="3" stroke="currentColor"/>
                          <path d="M7 2C10 2 12 7 12 7S10 12 7 12S2 7 2 7S4 2 7 2Z" stroke="currentColor"/>
                        </svg>
                      </button>
                      {onRemoveFile && (
                        <button
                          className="remove-file-btn"
                          onClick={(e) => {
                            e.stopPropagation();
                            e.preventDefault();
                            console.log('Remove file clicked (focus):', fileName);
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
                              // View specific excerpt with question context
                              const citationData = {
                                file_name: fileName,
                                file_id: fileData.file_id,
                                chunk_content: excerpt.chunk_content,
                                id: excerpt.id,
                                question: excerpt.question  // Pass the question for context-aware highlighting
                              };
                              onCitationClick(citationData);
                            }}
                          >
                            <div className="excerpt-number">[{excerpt.id}]</div>
                            <div className="excerpt-text">
                              {truncateText(excerpt.chunk_content)}
                            </div>
                          </div>
                          {onRemoveCitation && (
                            <button
                              className="remove-excerpt-btn"
                              onClick={(e) => {
                                e.stopPropagation();
                                e.preventDefault();
                                console.log('Remove citation clicked (focus):', excerpt.db_id || excerpt.id, fileName);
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
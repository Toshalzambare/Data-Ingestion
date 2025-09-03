import React from 'react';
import './CitationCard.css';

const CitationCard = ({
  citation,
  index,
  isExpanded,
  onToggleExpand,
  onDownload,
  onOpen,
  onDelete,
  onClick,
  showPinButton = false,
  onPin,
  questionText
}) => {
  const getFileIcon = (fileName) => {
    const extension = fileName?.split('.').pop()?.toLowerCase();
    
    const iconMap = {
      pdf: '📄',
      doc: '📝',
      docx: '📝',
      txt: '📃',
      md: '📑',
      jpg: '🖼️',
      jpeg: '🖼️',
      png: '🖼️',
      gif: '🖼️',
      mp4: '🎥',
      mp3: '🎵',
      zip: '📦',
      default: '📎'
    };
    
    return iconMap[extension] || iconMap.default;
  };

  const truncateText = (text, maxLength = 150) => {
    if (!text) return '';
    if (text.length <= maxLength) return text;
    return text.slice(0, maxLength) + '...';
  };

  return (
    <div className="citation-card">
      {index && (
        <div className="citation-number">[{index}]</div>
      )}
      
      {questionText && (
        <div className="citation-question">
          <span className="question-label">For question:</span>
          <span className="question-text">{truncateText(questionText, 100)}</span>
        </div>
      )}
      <div className="citation-header" onClick={onClick}>
        <span className="file-icon">{getFileIcon(citation.file_name)}</span>
        <div className="citation-title">
          <span className="file-name">{citation.file_name}</span>
          {citation.relevance_score && (
            <span className="relevance-score">
              {Math.round(citation.relevance_score * 100)}% match
            </span>
          )}
        </div>
      </div>

      {citation.description && (
        <div className="citation-description">
          {citation.description}
        </div>
      )}

      {citation.chunk_content && (
        <div className={`citation-content ${isExpanded ? 'expanded' : ''}`}>
          <div className="content-label">Relevant text used:</div>
          <div className="content-text">
            {isExpanded 
              ? citation.chunk_content 
              : truncateText(citation.chunk_content)}
          </div>
          {citation.chunk_content.length > 150 && (
            <button 
              className="expand-button"
              onClick={(e) => {
                e.stopPropagation();
                onToggleExpand && onToggleExpand();
              }}
            >
              {isExpanded ? 'Show less' : 'Show more'}
            </button>
          )}
        </div>
      )}

      {citation.relevant_snippets && citation.relevant_snippets.length > 0 && (
        <div className="relevant-snippets">
          <div className="snippets-header">
            <span className="snippets-label">Key passages</span>
            <span className="snippets-count">{citation.relevant_snippets.length}</span>
          </div>
          {isExpanded && (
            <ul className="snippets-list">
              {citation.relevant_snippets.map((snippet, idx) => (
                <li 
                  key={idx} 
                  className="snippet-item"
                  onClick={(e) => {
                    e.stopPropagation();
                    onClick && onClick({ ...citation, highlight_text: snippet });
                  }}
                >
                  <span className="snippet-number">{idx + 1}.</span>
                  <span className="snippet-text">{truncateText(snippet, 200)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <div className="citation-actions">
        {showPinButton && onPin && (
          <button 
            className="action-btn pin"
            onClick={(e) => {
              e.stopPropagation();
              onPin(citation);
            }}
            title="Pin to focus"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" />
            </svg>
          </button>
        )}
        
        <button 
          className="action-btn"
          onClick={(e) => {
            e.stopPropagation();
            onOpen(citation);
          }}
          title="Open"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
              d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
          </svg>
        </button>
        
        <button 
          className="action-btn"
          onClick={(e) => {
            e.stopPropagation();
            onDownload(citation);
          }}
          title="Download"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
              d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
          </svg>
        </button>
        
        <button 
          className="action-btn delete"
          onClick={(e) => {
            e.stopPropagation();
            onDelete(citation);
          }}
          title="Delete"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
              d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
          </svg>
        </button>
      </div>
    </div>
  );
};

export default CitationCard;
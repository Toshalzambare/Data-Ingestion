import React, { useState, useEffect, useRef } from 'react';
import './FilePreviewModal.css';

const FilePreviewModal = ({ file, onClose }) => {
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const contentRef = useRef(null);
  const highlightRef = useRef(null);

  useEffect(() => {
    if (file) {
      // Scroll to highlight after render
      setTimeout(() => {
        if (highlightRef.current) {
          highlightRef.current.scrollIntoView({
            behavior: 'smooth',
            block: 'center'
          });
        }
      }, 100);
    }
  }, [file]);

  const renderContent = () => {
    if (!file) return null;

    const { full_text, preview_text, highlight_start, highlight_end, chunk_content, full_content } = file;
    const textToRender = full_content || full_text || preview_text || chunk_content;

    if (!textToRender) {
      return <div className="preview-error">No content available for preview</div>;
    }

    // If we have highlight positions
    if (highlight_start !== undefined && highlight_end !== undefined && highlight_start !== highlight_end) {
      const beforeHighlight = textToRender.substring(0, highlight_start);
      const highlightedText = textToRender.substring(highlight_start, highlight_end);
      const afterHighlight = textToRender.substring(highlight_end);

      return (
        <pre className="preview-text">
          {beforeHighlight && <span>{beforeHighlight}</span>}
          <span ref={highlightRef} className="preview-highlight">
            {highlightedText}
          </span>
          {afterHighlight && <span>{afterHighlight}</span>}
        </pre>
      );
    }

    // Try to find chunk_content in the text to highlight it
    if (chunk_content && textToRender.includes(chunk_content)) {
      const index = textToRender.indexOf(chunk_content);
      const beforeHighlight = textToRender.substring(0, index);
      const afterHighlight = textToRender.substring(index + chunk_content.length);

      return (
        <pre className="preview-text">
          {beforeHighlight && <span>{beforeHighlight}</span>}
          <span ref={highlightRef} className="preview-highlight">
            {chunk_content}
          </span>
          {afterHighlight && <span>{afterHighlight}</span>}
        </pre>
      );
    }

    // No highlighting available, show full text
    return <pre className="preview-text">{textToRender}</pre>;
  };

  const handleBackdropClick = (e) => {
    if (e.target === e.currentTarget) {
      onClose();
    }
  };

  const handleCopyContent = () => {
    const textToCopy = file?.full_text || file?.preview_text || file?.chunk_content || '';
    navigator.clipboard.writeText(textToCopy).then(() => {
      // Show feedback
      const button = document.querySelector('.preview-copy-button');
      if (button) {
        const originalText = button.textContent;
        button.textContent = 'Copied!';
        setTimeout(() => {
          button.textContent = originalText;
        }, 2000);
      }
    });
  };

  const handleDownload = () => {
    const content = file?.full_text || file?.preview_text || file?.chunk_content || '';
    const blob = new Blob([content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = file?.file_name || 'document.txt';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="file-preview-modal-overlay" onClick={handleBackdropClick}>
      <div className="file-preview-modal" onClick={(e) => e.stopPropagation()}>
        <div className="preview-header">
          <div className="preview-title">
            <svg className="preview-icon" width="20" height="20" viewBox="0 0 20 20" fill="none">
              <path d="M4 4C4 2.89543 4.89543 2 6 2H11L16 7V16C16 17.1046 15.1046 18 14 18H6C4.89543 18 4 17.1046 4 16V4Z" stroke="currentColor" strokeWidth="2"/>
              <path d="M11 2V7H16" stroke="currentColor" strokeWidth="2"/>
            </svg>
            <h3>{file?.file_name || 'File Preview'}</h3>
          </div>
          <button className="preview-close" onClick={onClose}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="preview-content" ref={contentRef}>
          {isLoading ? (
            <div className="preview-loading">
              <div className="loading-spinner"></div>
              <p>Loading preview...</p>
            </div>
          ) : error ? (
            <div className="preview-error">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                  d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <p>{error}</p>
            </div>
          ) : (
            <>
              {file?.score && (
                <div className="preview-info">
                  <span className="info-label">Relevance Score:</span>
                  <span className="info-value">
                    {(file.score * 100).toFixed(1)}%
                  </span>
                </div>
              )}
              
              <div className="preview-text-container">
                {renderContent()}
              </div>

              <div className="preview-legend">
                <div className="legend-item">
                  <span className="legend-color highlighted"></span>
                  <span>Cited text</span>
                </div>
                <div className="legend-item">
                  <span className="legend-color context"></span>
                  <span>Context</span>
                </div>
              </div>
            </>
          )}
        </div>

        <div className="preview-footer">
          <button 
            className="preview-action-btn preview-copy-button" 
            onClick={handleCopyContent}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
            </svg>
            Copy Text
          </button>
          
          <button 
            className="preview-action-btn" 
            onClick={handleDownload}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            Download File
          </button>
        </div>
      </div>
    </div>
  );
};

export default FilePreviewModal;
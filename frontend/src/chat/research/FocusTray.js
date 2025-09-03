import React from 'react';
import './FocusTray.css';

const FocusTray = ({ pinnedFiles, onUnpin, onStartFocus }) => {
  return (
    <div className="focus-tray">
      <div className="focus-tray-header">
        <div className="tray-title">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
              d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" />
          </svg>
          <span>Pinned Files ({pinnedFiles.length})</span>
        </div>
        <button 
          className="start-focus-btn"
          onClick={onStartFocus}
          disabled={pinnedFiles.length === 0}
        >
          Start Focus Mode
        </button>
      </div>
      
      <div className="pinned-files-list">
        {pinnedFiles.length === 0 ? (
          <div className="no-pins">
            Pin files from search results to focus on them
          </div>
        ) : (
          pinnedFiles.map((file, index) => (
            <div key={file.file_id} className="pinned-file">
              <span className="file-number">{index + 1}</span>
              <span className="file-name">{file.file_name}</span>
              <button 
                className="unpin-btn"
                onClick={() => onUnpin(file.file_id)}
                title="Remove from focus"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                    d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
};

export default FocusTray;
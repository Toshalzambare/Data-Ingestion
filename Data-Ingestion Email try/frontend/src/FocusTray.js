import React from 'react';

export default function FocusTray({ activeFiles, onRemoveFile, onClearAll, isFocusMode, onToggleFocusMode }) {
  const hasFiles = activeFiles.length > 0;

  return (
    <div className={`focus-tray ${!hasFiles ? 'empty' : ''}`}>
      {!hasFiles ? (
        <span>Searching all documents. Click 📌 on a citation to focus the chat.</span>
      ) : (
        <>
          <span className="focus-tray-label">
            {isFocusMode ? 'Answering from:' : 'Files in context:'}
          </span>

          {/* --- CHANGE: "Clear" button is now here --- */}
          <button 
            onClick={onClearAll} 
            className="button-clear-focus"
            disabled={isFocusMode}
            title="Clear all files from context"
          >
            Clear
          </button>
          
          <div className="focus-tray-pills">
            {activeFiles.map(file => (
              <div key={file.google_file_id || file.fileName} className="focus-pill">
                <span>{file.fileName}</span>
                <button 
                  onClick={() => onRemoveFile(file)} 
                  className="remove-pill-button"
                  disabled={isFocusMode}
                >
                  ×
                </button>
              </div>
            ))}
          </div>

          <button 
            onClick={onToggleFocusMode} 
            className={`button-focus-toggle ${isFocusMode ? 'active' : ''}`}
          >
            {isFocusMode ? 'Stop Focus' : 'Start Focus'}
          </button>
        </>
      )}
    </div>
  );
}
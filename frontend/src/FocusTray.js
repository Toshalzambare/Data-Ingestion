// src/FocusTray.js

import React from 'react';

export default function FocusTray({ activeFiles, onRemoveFile, onClearAll }) {
  if (activeFiles.length === 0) {
    return (
      <div className="focus-tray empty">
        <span>Searching all documents. Click 📌 on a citation to focus the chat.</span>
      </div>
    );
  }

  return (
    <div className="focus-tray">
      <span className="focus-tray-label">Answering from:</span>
      <div className="focus-tray-pills">
        {activeFiles.map(file => (
          <div key={file.google_file_id || file.fileName} className="focus-pill">
            <span>{file.fileName}</span>
            <button onClick={() => onRemoveFile(file)} className="remove-pill-button">×</button>
          </div>
        ))}
      </div>
      <button onClick={onClearAll} className="button-clear-focus">Clear Focus</button>
    </div>
  );
}
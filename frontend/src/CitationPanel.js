import React, { useState, useEffect } from 'react';
import './CitationPanel.css';

const CitationPanel = ({
  messages,
  citations,
  onAddFileToFocus,
  onDeleteFile,
  onClearCitations,
  isFocusMode,
  onReuseCurrentFocusMode,
  activeFiles,
  onOpenFocusManager,
  onShareChat,
  onExportChat
}) => {
  const [searchTerm, setSearchTerm] = useState('');

  // Collect ALL citations from ALL messages, newest first
  const getAllCitations = () => {
    const allCitations = [];
    
    // Go through messages in reverse order (newest first)
    for (let i = messages.length - 1; i >= 0; i--) {
      const msg = messages[i];
      if (msg.citations && msg.citations.length > 0) {
        msg.citations.forEach((citation, citIndex) => {
          allCitations.push({
            ...citation,
            messageIndex: i,
            messageText: msg.text,
            messageSender: msg.sender,
            timestamp: msg.timestamp || new Date().toISOString(),
            uniqueId: `msg-${i}-cit-${citIndex}`,
            focusModeEnded: msg.focusModeEnded,
            focusFiles: msg.focusFiles
          });
        });
      }
    }
    
    return allCitations;
  };

  const allCitations = getAllCitations();

  // Filter citations based on search
  const filteredCitations = searchTerm ? 
    allCitations.filter(citation => {
      const searchLower = searchTerm.toLowerCase();
      const fileName = (citation.file_name || citation.fileName || '').toLowerCase();
      const content = (citation.chunk_content || citation.snippet || '').toLowerCase();
      return fileName.includes(searchLower) || content.includes(searchLower);
    }) : allCitations;

  const handlePinToFocus = (citation) => {
    const file = {
      fileName: citation.file_name || citation.fileName || 'Unknown File',
      google_file_id: citation.file_id || citation.google_file_id,
      file_name: citation.file_name || citation.fileName,
      id: citation.file_id || citation.google_file_id,
      type: 'document'
    };
    onAddFileToFocus(file);
  };

  const formatScore = (score) => {
    if (!score && score !== 0) return 'N/A';
    return `${Math.round(score * 100)}%`;
  };

  // Helper function to get file icon based on file type
  const getFileIcon = (fileName) => {
    if (!fileName) return '📄';
    const ext = fileName.split('.').pop()?.toLowerCase();
    const iconMap = {
      'pdf': '📑',
      'doc': '📝',
      'docx': '📝',
      'txt': '📄',
      'md': '📝',
      'py': '🐍',
      'js': '📜',
      'jsx': '⚛️',
      'ts': '📘',
      'tsx': '⚛️',
      'html': '🌐',
      'css': '🎨',
      'json': '📊',
      'csv': '📊',
      'xlsx': '📊',
      'xls': '📊',
      'png': '🖼️',
      'jpg': '🖼️',
      'jpeg': '🖼️',
      'gif': '🖼️',
      'mp4': '🎥',
      'mp3': '🎵',
      'zip': '📦',
      'rar': '📦'
    };
    return iconMap[ext] || '📄';
  };

  // Helper function to get file type
  const getFileType = (fileName) => {
    if (!fileName) return 'Unknown';
    const ext = fileName.split('.').pop()?.toUpperCase();
    return ext || 'FILE';
  };

  // Helper function to truncate long paths
  const truncatePath = (path, maxLength) => {
    if (!path) return 'N/A';
    if (path.length <= maxLength) return path;
    const start = path.substring(0, maxLength / 2 - 2);
    const end = path.substring(path.length - maxLength / 2 + 2);
    return `${start}...${end}`;
  };

  // Handle download
  const handleDownload = async (citation) => {
    try {
      if (citation.source_url) {
        // For web sources, open in new tab
        window.open(citation.source_url, '_blank');
      } else if (citation.google_file_id) {
        // For Google Drive files, trigger download
        const response = await fetch(`http://localhost:8000/download/drive/${citation.google_file_id}`, {
          credentials: 'include'
        });
        if (response.ok) {
          const blob = await response.blob();
          const url = window.URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = citation.file_name || 'download';
          document.body.appendChild(a);
          a.click();
          window.URL.revokeObjectURL(url);
          document.body.removeChild(a);
        }
      }
    } catch (error) {
      console.error('Download error:', error);
      alert('Failed to download file');
    }
  };

  // Handle delete
  const handleDelete = (citation) => {
    if (window.confirm(`Delete citation from "${citation.file_name || 'Unknown File'}"?`)) {
      // Remove citation from the message
      const updatedMessages = [...messages];
      const msg = updatedMessages[citation.messageIndex];
      if (msg && msg.citations) {
        msg.citations = msg.citations.filter(c => 
          c.file_name !== citation.file_name || 
          c.chunk_content !== citation.chunk_content
        );
      }
      // This would need to be passed up to App.js
      if (onDeleteFile) {
        onDeleteFile(citation);
      }
    }
  };

  // Find messages that ended focus mode for re-use button
  const focusModeEndedMessages = messages.filter(msg => msg.focusModeEnded && msg.focusFiles?.length > 0);

  return (
    <div className="citation-panel">
      <div className="citation-panel-header">
        <h2>Citations ({filteredCitations.length})</h2>
        <div className="citation-header-actions">
          <button 
            onClick={onOpenFocusManager}
            className="button-focus-manager"
            title="Open Focus Mode Manager"
          >
            🎯 Manager
          </button>
          <button 
            onClick={onShareChat}
            className="button-share"
            title="Share current chat"
          >
            🔗 Share
          </button>
          <button 
            onClick={onExportChat}
            className="button-export"
            title="Export current chat"
          >
            📥 Export
          </button>
          {allCitations.length > 0 && (
            <button 
              onClick={onClearCitations} 
              className="button-clear" 
              title="Clear Citations"
            >
              ✖
            </button>
          )}
        </div>
      </div>

      <div className="citation-search">
        <input
          type="text"
          placeholder="Search citations..."
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          className="citation-search-input"
        />
      </div>

      {/* Re-use Focus Mode sections */}
      {focusModeEndedMessages.length > 0 && (
        <div className="focus-reuse-sections">
          {focusModeEndedMessages.map((msg, index) => (
            <div key={index} className="focus-reuse-card">
              <h4>Previous Focus Mode Session</h4>
              <div className="focus-files-list">
                {msg.focusFiles.map((file, fileIdx) => (
                  <span key={fileIdx} className="focus-file-chip">
                    📄 {file.fileName || file.google_file_id}
                  </span>
                ))}
              </div>
              <button
                className="reuse-focus-button"
                onClick={() => {
                  // Restore these files to active files
                  msg.focusFiles.forEach(file => onAddFileToFocus(file));
                  // Activate focus mode
                  if (!isFocusMode) {
                    // This needs to be handled in App.js
                    // For now, just add the files
                  }
                }}
              >
                🔄 Re-use This Focus Mode
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="citation-content">
        {filteredCitations.length === 0 ? (
          <div className="citation-empty">
            <div className="empty-icon">📚</div>
            <h3>No citations {searchTerm ? 'found' : 'yet'}</h3>
            <p>
              {searchTerm 
                ? 'Try a different search term.'
                : 'Citations will appear here when answers reference specific sources.'}
            </p>
          </div>
        ) : (
          <div className="citations-simple-list">
            {filteredCitations.map(citation => (
              <div key={citation.uniqueId} className="citation-simple-item">
                <div className="citation-header">
                  <div className="citation-file-info">
                    <span className="citation-icon">
                      {getFileIcon(citation.file_name || citation.fileName)}
                    </span>
                    <div className="citation-file-details">
                      <span className="citation-filename">
                        {citation.file_name || citation.fileName || 'Unknown File'}
                      </span>
                      <div className="citation-metadata">
                        <span className="file-type">
                          {getFileType(citation.file_name || citation.fileName)}
                        </span>
                        <span className="file-source">
                          {citation.source_url ? '🌐 Web' : citation.google_file_id ? '📁 Drive' : '💾 Local'}
                        </span>
                        <span className="file-location" title={citation.file_path || citation.source_url || 'N/A'}>
                          {truncatePath(citation.file_path || citation.source_url || 'N/A', 30)}
                        </span>
                      </div>
                    </div>
                  </div>
                  <div className="citation-actions">
                    <button
                      onClick={() => handleDownload(citation)}
                      className="action-btn download-btn"
                      title="Download file"
                    >
                      ⬇️
                    </button>
                    <button
                      onClick={() => handleDelete(citation)}
                      className="action-btn delete-btn"
                      title="Delete citation"
                    >
                      🗑️
                    </button>
                    <button
                      onClick={() => handlePinToFocus(citation)}
                      className="action-btn pin-btn"
                      title="Pin to Focus"
                    >
                      📌
                    </button>
                  </div>
                </div>
                
                <div className="citation-snippet">
                  {(citation.chunk_content || citation.snippet || '').substring(0, 200)}
                  {(citation.chunk_content || citation.snippet || '').length > 200 ? '...' : ''}
                </div>
                
                <div className="citation-footer">
                  <span className="citation-score">
                    Score: {formatScore(citation.score)}
                  </span>
                  <span className="citation-from">
                    From answer #{citation.messageIndex + 1}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default CitationPanel;
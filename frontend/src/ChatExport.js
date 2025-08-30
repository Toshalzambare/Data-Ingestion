import React, { useState, useEffect } from 'react';
import './ChatExport.css';

const ChatExport = ({ isOpen, onClose, chatData, chatSessions }) => {
  const [exportOptions, setExportOptions] = useState({
    format: 'pdf',
    includeCitations: true,
    includeTimestamps: true,
    includeFocusFiles: true,
    includeMetadata: true,
    darkMode: true,
    bulkMode: false,
    selectedChats: chatData ? [chatData.id] : [],
    customFilename: ''
  });
  const [availableFormats, setAvailableFormats] = useState([]);
  const [isExporting, setIsExporting] = useState(false);
  const [exportProgress, setExportProgress] = useState(0);

  useEffect(() => {
    fetchExportFormats();
  }, []);

  const fetchExportFormats = async () => {
    try {
      const response = await fetch('http://localhost:8000/export-formats', {
        credentials: 'include'
      });
      if (response.ok) {
        const data = await response.json();
        setAvailableFormats(data.formats || []);
      }
    } catch (error) {
      console.error('Error fetching export formats:', error);
      // Fallback formats
      setAvailableFormats([
        { id: 'json', name: 'JSON', description: 'Machine-readable format' },
        { id: 'markdown', name: 'Markdown', description: 'Plain text with formatting' },
        { id: 'html', name: 'HTML', description: 'Web page format' },
        { id: 'pdf', name: 'PDF', description: 'Document format' },
        { id: 'docx', name: 'Word', description: 'Microsoft Word' },
        { id: 'csv', name: 'CSV', description: 'Spreadsheet data' },
        { id: 'excel', name: 'Excel', description: 'Microsoft Excel' }
      ]);
    }
  };

  const handleToggleBulkMode = () => {
    setExportOptions(prev => ({
      ...prev,
      bulkMode: !prev.bulkMode,
      selectedChats: !prev.bulkMode ? [] : (chatData ? [chatData.id] : [])
    }));
  };

  const handleChatSelection = (chatId) => {
    setExportOptions(prev => ({
      ...prev,
      selectedChats: prev.selectedChats.includes(chatId)
        ? prev.selectedChats.filter(id => id !== chatId)
        : [...prev.selectedChats, chatId]
    }));
  };

  const handleSelectAll = () => {
    setExportOptions(prev => ({
      ...prev,
      selectedChats: prev.selectedChats.length === chatSessions.length
        ? []
        : chatSessions.map(chat => chat.id)
    }));
  };

  const generateFilename = () => {
    if (exportOptions.customFilename) {
      return exportOptions.customFilename;
    }

    const timestamp = new Date().toISOString().split('T')[0];
    if (exportOptions.bulkMode) {
      return `chat-export-bulk-${timestamp}`;
    } else if (chatData) {
      const safeChatTitle = chatData.title.replace(/[^a-zA-Z0-9\s-]/g, '').replace(/\s+/g, '-');
      return `chat-${safeChatTitle}-${timestamp}`;
    }
    return `chat-export-${timestamp}`;
  };

  const exportSingleChat = async (chatId, format) => {
    try {
      const response = await fetch(`http://localhost:8000/chats/${chatId}/export`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          format: format,
          include_metadata: exportOptions.includeMetadata,
          include_timestamps: exportOptions.includeTimestamps,
          include_citations: exportOptions.includeCitations,
          include_focus_files: exportOptions.includeFocusFiles,
          dark_mode: exportOptions.darkMode
        })
      });

      if (!response.ok) {
        throw new Error('Export failed');
      }

      const blob = await response.blob();
      const formatInfo = availableFormats.find(f => f.id === format);
      const extension = formatInfo?.extension || `.${format}`;
      
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${generateFilename()}${extension}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);

      return true;
    } catch (error) {
      console.error(`${format.toUpperCase()} export error:`, error);
      throw error;
    }
  };

  const exportBulkChats = async (chatIds, formats) => {
    try {
      const response = await fetch('http://localhost:8000/chats/export-bulk', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          session_ids: chatIds,
          formats: formats,
          include_metadata: exportOptions.includeMetadata
        })
      });

      if (!response.ok) {
        throw new Error('Bulk export failed');
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${generateFilename()}.zip`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);

      return true;
    } catch (error) {
      console.error('Bulk export error:', error);
      throw error;
    }
  };


  const handleExport = async () => {
    const chatsToExport = exportOptions.bulkMode 
      ? exportOptions.selectedChats 
      : (chatData ? [chatData.id] : []);

    if (chatsToExport.length === 0) {
      alert('Please select at least one chat to export');
      return;
    }

    setIsExporting(true);
    setExportProgress(0);

    try {
      // Simulate progress updates
      const progressInterval = setInterval(() => {
        setExportProgress(prev => {
          if (prev >= 90) return prev;
          return prev + Math.random() * 15;
        });
      }, 200);

      let success = false;
      
      if (exportOptions.bulkMode && chatsToExport.length > 1) {
        // For bulk export, always create a ZIP with the selected format
        success = await exportBulkChats(chatsToExport, [exportOptions.format]);
      } else {
        // For single chat export
        success = await exportSingleChat(chatsToExport[0], exportOptions.format);
      }

      clearInterval(progressInterval);
      setExportProgress(100);

      if (success) {
        setTimeout(() => {
          alert(`Successfully exported ${chatsToExport.length} chat${chatsToExport.length > 1 ? 's' : ''} as ${exportOptions.format.toUpperCase()}`);
          onClose();
        }, 500);
      }
    } catch (error) {
      console.error('Export failed:', error);
      alert('Export failed. Please try again.');
      setExportProgress(0);
    } finally {
      setIsExporting(false);
    }
  };

  if (!isOpen) return null;

  const availableChats = chatSessions || [];
  const chatTitle = exportOptions.bulkMode 
    ? `${exportOptions.selectedChats.length} Selected Chats`
    : chatData?.title || 'Current Chat';

  return (
    <div className="chat-export-overlay" onClick={onClose}>
      <div className="chat-export-modal" onClick={(e) => e.stopPropagation()}>
        <div className="chat-export-header">
          <h3>Export Chat: {chatTitle}</h3>
          <button className="chat-export-close" onClick={onClose}>×</button>
        </div>

        <div className="chat-export-content">
          {/* Export Format Selection */}
          <div className="export-section">
            <h4>Export Format</h4>
            <div className="format-options">
              {availableFormats.map(format => {
                const icons = {
                  pdf: '📄',
                  markdown: '📝',
                  json: '📊',
                  html: '🌐',
                  docx: '📘',
                  csv: '📈',
                  excel: '📊'
                };
                
                return (
                  <label key={format.id} className="format-option">
                    <input
                      type="radio"
                      value={format.id}
                      checked={exportOptions.format === format.id}
                      onChange={(e) => setExportOptions(prev => ({ ...prev, format: e.target.value }))}
                    />
                    <div className="format-card">
                      <div className="format-icon">{icons[format.id] || '📄'}</div>
                      <div className="format-details">
                        <strong>{format.name}</strong>
                        <span>{format.description}</span>
                        {format.requires_install && (
                          <span className="format-warning">⚠️ Requires {format.requires_install}</span>
                        )}
                      </div>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Bulk Mode Toggle */}
          <div className="export-section">
            <div className="bulk-mode-toggle">
              <label className="toggle-label">
                <input
                  type="checkbox"
                  checked={exportOptions.bulkMode}
                  onChange={handleToggleBulkMode}
                />
                <span>Export multiple chats</span>
              </label>
            </div>
          </div>

          {/* Bulk Chat Selection */}
          {exportOptions.bulkMode && (
            <div className="export-section">
              <div className="bulk-selection-header">
                <h4>Select Chats ({exportOptions.selectedChats.length} selected)</h4>
                <button onClick={handleSelectAll} className="select-all-button">
                  {exportOptions.selectedChats.length === availableChats.length ? 'Deselect All' : 'Select All'}
                </button>
              </div>
              <div className="chat-list">
                {availableChats.map(chat => (
                  <label key={chat.id} className="chat-item">
                    <input
                      type="checkbox"
                      checked={exportOptions.selectedChats.includes(chat.id)}
                      onChange={() => handleChatSelection(chat.id)}
                    />
                    <div className="chat-info">
                      <span className="chat-title">{chat.title}</span>
                      <span className="chat-date">
                        {new Date(chat.updated_at || chat.created_at).toLocaleDateString()}
                      </span>
                      {chat.is_focus_mode && <span className="focus-badge">Focus Mode</span>}
                    </div>
                  </label>
                ))}
              </div>
            </div>
          )}

          {/* Export Options */}
          <div className="export-section">
            <h4>Include Options</h4>
            <div className="include-options">
              <label className="include-option">
                <input
                  type="checkbox"
                  checked={exportOptions.includeCitations}
                  onChange={(e) => setExportOptions(prev => ({ ...prev, includeCitations: e.target.checked }))}
                />
                <span>Citations & Sources</span>
              </label>

              <label className="include-option">
                <input
                  type="checkbox"
                  checked={exportOptions.includeTimestamps}
                  onChange={(e) => setExportOptions(prev => ({ ...prev, includeTimestamps: e.target.checked }))}
                />
                <span>Timestamps</span>
              </label>

              <label className="include-option">
                <input
                  type="checkbox"
                  checked={exportOptions.includeFocusFiles}
                  onChange={(e) => setExportOptions(prev => ({ ...prev, includeFocusFiles: e.target.checked }))}
                />
                <span>Focus Mode File Lists</span>
              </label>

              <label className="include-option">
                <input
                  type="checkbox"
                  checked={exportOptions.includeMetadata}
                  onChange={(e) => setExportOptions(prev => ({ ...prev, includeMetadata: e.target.checked }))}
                />
                <span>Metadata & Tags</span>
              </label>
            </div>
          </div>

          {/* Theme Selection for HTML/PDF */}
          {(exportOptions.format === 'pdf' || exportOptions.format === 'html') && (
            <div className="export-section">
              <h4>Export Theme</h4>
              <div className="theme-options">
                <label className="theme-option">
                  <input
                    type="radio"
                    value="light"
                    checked={!exportOptions.darkMode}
                    onChange={() => setExportOptions(prev => ({ ...prev, darkMode: false }))}
                  />
                  <span>Light Theme</span>
                </label>
                <label className="theme-option">
                  <input
                    type="radio"
                    value="dark"
                    checked={exportOptions.darkMode}
                    onChange={() => setExportOptions(prev => ({ ...prev, darkMode: true }))}
                  />
                  <span>Dark Theme</span>
                </label>
              </div>
            </div>
          )}

          {/* Custom Filename */}
          <div className="export-section">
            <h4>Custom Filename (Optional)</h4>
            <input
              type="text"
              value={exportOptions.customFilename}
              onChange={(e) => setExportOptions(prev => ({ ...prev, customFilename: e.target.value }))}
              placeholder={generateFilename()}
              className="filename-input"
            />
            <div className="filename-preview">
              Preview: <strong>{generateFilename()}.{exportOptions.format}</strong>
            </div>
          </div>

          {/* Export Progress */}
          {isExporting && (
            <div className="export-progress">
              <div className="progress-label">Exporting... {Math.round(exportProgress)}%</div>
              <div className="progress-bar">
                <div 
                  className="progress-fill" 
                  style={{ width: `${exportProgress}%` }}
                ></div>
              </div>
            </div>
          )}
        </div>

        <div className="chat-export-footer">
          <div className="footer-actions">
            <button onClick={onClose} className="cancel-button" disabled={isExporting}>
              Cancel
            </button>
            <button 
              onClick={handleExport} 
              disabled={isExporting || (exportOptions.bulkMode && exportOptions.selectedChats.length === 0)}
              className="export-button"
            >
              {isExporting ? 'Exporting...' : `📥 Export as ${exportOptions.format.toUpperCase()}`}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ChatExport;
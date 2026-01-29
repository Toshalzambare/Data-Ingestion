import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from './config/api';
import './FocusModeManager.css';

const FocusModeManager = ({ 
  isOpen, 
  onClose, 
  currentUser,
  activeFiles = [],
  onAddFiles,
  onRemoveFiles,
  onLoadTemplate,
  chatSessions = []
}) => {
  const [templates, setTemplates] = useState([]);
  // eslint-disable-next-line no-unused-vars
  const [editingTemplate, setEditingTemplate] = useState(null);
  const [newTemplateName, setNewTemplateName] = useState('');
  const [focusHistory, setFocusHistory] = useState([]);
  const [statistics, setStatistics] = useState(null);
  const [draggedFile, setDraggedFile] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [activeTab, setActiveTab] = useState('current');

  useEffect(() => {
    if (isOpen && currentUser) {
      loadFocusTemplates();
      loadFocusHistory();
      loadFocusStatistics();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, currentUser, chatSessions]);

  const loadFocusTemplates = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/focus-templates`, {
        credentials: 'include'
      });
      if (response.ok) {
        const data = await response.json();
        setTemplates(data.templates || []);
      }
    } catch (error) {
      console.error('Error loading focus templates:', error);
    }
  };

  const loadFocusHistory = async () => {
    try {
      // First try to use local chat sessions if available
      if (chatSessions && chatSessions.length > 0) {
        const focusSessions = chatSessions.filter(session =>
          session.is_focus_mode || (session.focus_files && session.focus_files.length > 0)
        );
        setFocusHistory(focusSessions);
      } else {
        // Fallback to API call
        const response = await fetch(`${API_BASE_URL}/focus-history`, {
          credentials: 'include'
        });
        if (response.ok) {
          const data = await response.json();
          setFocusHistory(data.history || []);
        }
      }
    } catch (error) {
      console.error('Error loading focus history:', error);
      // Use local chat sessions as fallback
      if (chatSessions) {
        const focusSessions = chatSessions.filter(session => 
          session.is_focus_mode || (session.focus_files && session.focus_files.length > 0)
        );
        setFocusHistory(focusSessions);
      }
    }
  };

  const loadFocusStatistics = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/focus-statistics`, {
        credentials: 'include'
      });
      if (response.ok) {
        const data = await response.json();
        setStatistics(data);
      }
    } catch (error) {
      console.error('Error loading focus statistics:', error);
    }
  };

  const saveTemplate = async () => {
    if (!newTemplateName.trim() || activeFiles.length === 0) {
      alert('Please provide a template name and select at least one file');
      return;
    }

    setIsLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/focus-templates`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          name: newTemplateName.trim(),
          description: `Template with ${activeFiles.length} files`,
          files: activeFiles.map(f => ({
            id: f.google_file_id || f.fileName,
            name: f.fileName,
            type: f.type || 'document'
          }))
        })
      });

      if (response.ok) {
        setNewTemplateName('');
        loadFocusTemplates();
        alert('Template saved successfully!');
      } else {
        throw new Error('Failed to save template');
      }
    } catch (error) {
      console.error('Error saving template:', error);
      alert('Error saving template. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const deleteTemplate = async (templateId) => {
    if (!window.confirm('Are you sure you want to delete this template?')) return;

    try {
      const response = await fetch(`${API_BASE_URL}/focus-templates/${templateId}`, {
        method: 'DELETE',
        credentials: 'include'
      });

      if (response.ok) {
        loadFocusTemplates();
      } else {
        throw new Error('Failed to delete template');
      }
    } catch (error) {
      console.error('Error deleting template:', error);
      alert('Error deleting template. Please try again.');
    }
  };

  const loadTemplate = (template) => {
    if (onLoadTemplate) {
      onLoadTemplate(template.files);
    }
    onClose();
  };

  const handleDragStart = (e, file) => {
    setDraggedFile(file);
    e.dataTransfer.effectAllowed = 'move';
  };

  const handleDragOver = (e) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
  };

  const handleDrop = (e, target) => {
    e.preventDefault();
    if (!draggedFile) return;

    if (target === 'remove' && onRemoveFiles) {
      onRemoveFiles([draggedFile]);
    }
    setDraggedFile(null);
  };

  const getMostUsedFiles = () => {
    if (!statistics?.file_usage) return [];
    
    return Object.entries(statistics.file_usage)
      .sort(([,a], [,b]) => b.count - a.count)
      .slice(0, 10)
      .map(([fileName, data]) => ({
        fileName,
        count: data.count,
        lastUsed: data.last_used
      }));
  };

  const getRecentFocusMode = () => {
    return focusHistory
      .filter(session => session.focus_files && session.focus_files.length > 0)
      .slice(0, 5);
  };

  if (!isOpen) return null;

  return (
    <div className="focus-manager-overlay" onClick={onClose}>
      <div className="focus-manager-modal" onClick={(e) => e.stopPropagation()}>
        <div className="focus-manager-header">
          <h3>Focus Mode Manager</h3>
          <button className="close-button" onClick={onClose}>×</button>
        </div>

        <div className="focus-manager-tabs">
          <button 
            className={`tab-button ${activeTab === 'current' ? 'active' : ''}`}
            onClick={() => setActiveTab('current')}
          >
            Current Session ({activeFiles.length})
          </button>
          <button 
            className={`tab-button ${activeTab === 'templates' ? 'active' : ''}`}
            onClick={() => setActiveTab('templates')}
          >
            Templates ({templates.length})
          </button>
          <button 
            className={`tab-button ${activeTab === 'history' ? 'active' : ''}`}
            onClick={() => setActiveTab('history')}
          >
            History
          </button>
          <button 
            className={`tab-button ${activeTab === 'stats' ? 'active' : ''}`}
            onClick={() => setActiveTab('stats')}
          >
            Statistics
          </button>
        </div>

        <div className="focus-manager-content">
          {/* Current Session Tab */}
          {activeTab === 'current' && (
            <div className="current-session-tab">
              <div className="session-header">
                <h4>Active Files ({activeFiles.length})</h4>
                {activeFiles.length > 0 && (
                  <div className="session-actions">
                    <input
                      type="text"
                      value={newTemplateName}
                      onChange={(e) => setNewTemplateName(e.target.value)}
                      placeholder="Template name..."
                      className="template-name-input"
                    />
                    <button 
                      onClick={saveTemplate}
                      disabled={isLoading || !newTemplateName.trim() || activeFiles.length === 0}
                      className="save-template-button"
                    >
                      💾 Save as Template
                    </button>
                  </div>
                )}
              </div>

              <div className="files-container">
                {activeFiles.length === 0 ? (
                  <div className="empty-state">
                    <div className="empty-icon">📁</div>
                    <p>No files in current focus mode</p>
                    <small>Add files from citations or load a template</small>
                  </div>
                ) : (
                  <div className="files-grid">
                    {activeFiles.map((file, index) => (
                      <div
                        key={index}
                        className="file-card"
                        draggable
                        onDragStart={(e) => handleDragStart(e, file)}
                      >
                        <div className="file-icon">
                          {file.type === 'image' ? '🖼️' : 
                           file.type === 'video' ? '🎥' : 
                           file.fileName.endsWith('.pdf') ? '📄' : 
                           file.fileName.endsWith('.txt') ? '📝' : '📄'}
                        </div>
                        <div className="file-info">
                          <div className="file-name" title={file.fileName}>
                            {file.fileName}
                          </div>
                          {file.lastModified && (
                            <div className="file-date">
                              {new Date(file.lastModified * 1000).toLocaleDateString()}
                            </div>
                          )}
                        </div>
                        <button
                          onClick={() => onRemoveFiles && onRemoveFiles([file])}
                          className="remove-file-button"
                          title="Remove from focus"
                        >
                          ×
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                <div
                  className="drop-zone"
                  onDragOver={handleDragOver}
                  onDrop={(e) => handleDrop(e, 'remove')}
                >
                  <div className="drop-zone-content">
                    🗑️ Drop files here to remove from focus
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Templates Tab */}
          {activeTab === 'templates' && (
            <div className="templates-tab">
              <div className="templates-header">
                <h4>Saved Templates ({templates.length})</h4>
              </div>

              <div className="templates-grid">
                {templates.length === 0 ? (
                  <div className="empty-state">
                    <div className="empty-icon">🗂️</div>
                    <p>No saved templates</p>
                    <small>Save your current focus mode as a template</small>
                  </div>
                ) : (
                  templates.map((template) => (
                    <div key={template.id} className="template-card">
                      <div className="template-header">
                        <h5>{template.name}</h5>
                        <div className="template-actions">
                          <button
                            onClick={() => loadTemplate(template)}
                            className="load-template-button"
                            title="Load template"
                          >
                            📂
                          </button>
                          <button
                            onClick={() => deleteTemplate(template.id)}
                            className="delete-template-button"
                            title="Delete template"
                          >
                            🗑️
                          </button>
                        </div>
                      </div>
                      
                      <div className="template-info">
                        <p>{template.description}</p>
                        <div className="template-meta">
                          <span>{template.files.length} files</span>
                          <span>{new Date(template.created_at).toLocaleDateString()}</span>
                        </div>
                      </div>

                      <div className="template-files">
                        {template.files.slice(0, 3).map((file, index) => (
                          <div key={index} className="template-file">
                            <span className="file-icon">📄</span>
                            <span className="file-name">{file.name}</span>
                          </div>
                        ))}
                        {template.files.length > 3 && (
                          <div className="more-files">
                            +{template.files.length - 3} more files
                          </div>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* History Tab */}
          {activeTab === 'history' && (
            <div className="history-tab">
              <div className="history-header">
                <h4>Recent Focus Mode Sessions</h4>
              </div>

              <div className="history-list">
                {getRecentFocusMode().length === 0 ? (
                  <div className="empty-state">
                    <div className="empty-icon">📜</div>
                    <p>No focus mode history</p>
                    <small>Your focus mode sessions will appear here</small>
                  </div>
                ) : (
                  getRecentFocusMode().map((session, index) => (
                    <div key={session.id || index} className="history-item">
                      <div className="history-info">
                        <div className="history-title">{session.title}</div>
                        <div className="history-meta">
                          <span>{session.focus_files.length} files</span>
                          <span>{new Date(session.updated_at).toLocaleDateString()}</span>
                        </div>
                      </div>
                      <button
                        onClick={() => {
                          // Load this focus mode configuration
                          const files = session.focus_files.map(fileId => ({
                            google_file_id: fileId,
                            fileName: fileId.includes('/') ? fileId.split('/').pop() : fileId
                          }));
                          loadTemplate({ files });
                        }}
                        className="load-history-button"
                      >
                        🔄 Restore
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* Statistics Tab */}
          {activeTab === 'stats' && (
            <div className="stats-tab">
              <div className="stats-header">
                <h4>Focus Mode Statistics</h4>
              </div>

              {!statistics ? (
                <div className="loading-state">Loading statistics...</div>
              ) : (
                <div className="stats-content">
                  <div className="stats-overview">
                    <div className="stat-card">
                      <div className="stat-value">{statistics.total_focus_sessions || 0}</div>
                      <div className="stat-label">Total Focus Sessions</div>
                    </div>
                    <div className="stat-card">
                      <div className="stat-value">{statistics.total_files_used || 0}</div>
                      <div className="stat-label">Total Files Used</div>
                    </div>
                    <div className="stat-card">
                      <div className="stat-value">{statistics.avg_files_per_session || 0}</div>
                      <div className="stat-label">Avg Files per Session</div>
                    </div>
                  </div>

                  <div className="most-used-files">
                    <h5>Most Used Files</h5>
                    <div className="files-stats-list">
                      {getMostUsedFiles().map((file, index) => (
                        <div key={index} className="file-stat-item">
                          <div className="file-stat-info">
                            <span className="file-name">{file.fileName}</span>
                            <span className="usage-count">{file.count} times</span>
                          </div>
                          <div className="last-used">
                            Last: {new Date(file.lastUsed).toLocaleDateString()}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="focus-manager-footer">
          <div className="footer-info">
            <span>Drag and drop files to organize your focus mode</span>
          </div>
          <button onClick={onClose} className="done-button">
            Done
          </button>
        </div>
      </div>
    </div>
  );
};

export default FocusModeManager;
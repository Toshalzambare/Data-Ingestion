import React, { useState, useEffect } from 'react';
import PermissionGate from './PermissionGate';
import './DriveManagement.css'; // Shared styles with DriveManagement

function OneDriveManagement({ currentUser, onShowProfile }) {
  const [files, setFiles] = useState([]);
  const [selectedFiles, setSelectedFiles] = useState(new Set());
  const [expandedFolders, setExpandedFolders] = useState(new Set());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [storageInfo, setStorageInfo] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [viewMode, setViewMode] = useState('tree'); // tree or recent

  useEffect(() => {
    loadOneDriveFiles();
    loadStorageInfo();
    
    // Check for OneDrive updates
    if (currentUser) {
      fetch('http://localhost:8000/onedrive/check-updates', {
        method: 'POST',
        credentials: 'include'
      }).then(res => res.json())
        .then(data => console.log('OneDrive sync check on mount:', data))
        .catch(err => console.error('Failed to check OneDrive updates:', err));
    }
  }, [currentUser]);

  const loadOneDriveFiles = async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch('http://localhost:8000/api/onedrive/tree', {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setFiles(data);
      } else if (response.status === 404) {
        setError('OneDrive not connected. Please connect from your profile.');
      } else {
        setError('Failed to load OneDrive files');
      }
    } catch (err) {
      console.error('Error loading OneDrive files:', err);
      setError('Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const loadStorageInfo = async () => {
    try {
      const response = await fetch('http://localhost:8000/api/onedrive/storage', {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setStorageInfo(data);
      }
    } catch (err) {
      console.error('Error loading storage info:', err);
    }
  };

  const loadRecentFiles = async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch('http://localhost:8000/api/onedrive/recent', {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setFiles(data);
      } else {
        setError('Failed to load recent files');
      }
    } catch (err) {
      console.error('Error loading recent files:', err);
      setError('Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleSearch = async () => {
    if (!searchQuery.trim()) {
      loadOneDriveFiles();
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`http://localhost:8000/api/onedrive/search?q=${encodeURIComponent(searchQuery)}`, {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setFiles(data);
        setViewMode('search');
      } else {
        setError('Search failed');
      }
    } catch (err) {
      console.error('Error searching files:', err);
      setError('Search failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const toggleFolder = (folderId) => {
    const newExpanded = new Set(expandedFolders);
    if (newExpanded.has(folderId)) {
      newExpanded.delete(folderId);
    } else {
      newExpanded.add(folderId);
    }
    setExpandedFolders(newExpanded);
  };

  const toggleFileSelection = (fileId) => {
    const newSelection = new Set(selectedFiles);
    if (newSelection.has(fileId)) {
      newSelection.delete(fileId);
    } else {
      newSelection.add(fileId);
    }
    setSelectedFiles(newSelection);
  };

  const syncSelectedFiles = async () => {
    if (selectedFiles.size === 0) {
      alert('Please select files to sync');
      return;
    }

    setLoading(true);
    try {
      const response = await fetch('http://localhost:8000/api/onedrive/sync', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify({
          file_ids: Array.from(selectedFiles)
        })
      });

      if (response.ok) {
        alert(`Successfully synced ${selectedFiles.size} files from OneDrive`);
        setSelectedFiles(new Set());
      } else {
        alert('Sync failed. Please try again.');
      }
    } catch (err) {
      console.error('Error syncing files:', err);
      alert('Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const renderFileTree = (items, level = 0) => {
    return items.map(item => (
      <div key={item.id} style={{ marginLeft: `${level * 20}px` }}>
        <div className="file-item">
          {item.isFolder && (
            <button 
              className="folder-toggle"
              onClick={() => toggleFolder(item.id)}
            >
              {expandedFolders.has(item.id) ? '📂' : '📁'}
            </button>
          )}
          {!item.isFolder && (
            <input
              type="checkbox"
              checked={selectedFiles.has(item.id)}
              onChange={() => toggleFileSelection(item.id)}
            />
          )}
          <span className={item.isFolder ? 'folder-name' : 'file-name'}>
            {item.name}
          </span>
          {!item.isFolder && (
            <span className="file-size">
              {formatFileSize(item.size)}
            </span>
          )}
        </div>
        {item.isFolder && expandedFolders.has(item.id) && item.children && (
          <div className="folder-contents">
            {renderFileTree(item.children, level + 1)}
          </div>
        )}
      </div>
    ));
  };

  const formatFileSize = (bytes) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  const formatStorageSize = (bytes) => {
    const gb = bytes / (1024 * 1024 * 1024);
    return gb.toFixed(2) + ' GB';
  };

  return (
    <PermissionGate 
      requiredService="onedrive" 
      serviceName="OneDrive Management"
      onConnect={onShowProfile}
    >
      <div className="drive-management">
        <div className="drive-header">
          <h2>OneDrive Management</h2>
          {storageInfo && (
            <div className="storage-info">
              <div className="storage-bar">
                <div 
                  className="storage-used" 
                  style={{ width: `${storageInfo.percentUsed}%` }}
                ></div>
              </div>
              <span className="storage-text">
                {formatStorageSize(storageInfo.used)} of {formatStorageSize(storageInfo.total)} used
              </span>
            </div>
          )}
        </div>

        <div className="drive-toolbar">
          <div className="search-bar">
            <input
              type="text"
              placeholder="Search OneDrive files..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyPress={(e) => e.key === 'Enter' && handleSearch()}
            />
            <button onClick={handleSearch}>Search</button>
          </div>
          <div className="view-modes">
            <button 
              className={viewMode === 'tree' ? 'active' : ''}
              onClick={() => {
                setViewMode('tree');
                loadOneDriveFiles();
              }}
            >
              📁 All Files
            </button>
            <button 
              className={viewMode === 'recent' ? 'active' : ''}
              onClick={() => {
                setViewMode('recent');
                loadRecentFiles();
              }}
            >
              🕐 Recent
            </button>
          </div>
        </div>

        {error && (
          <div className="error-message">
            {error}
            {error.includes('not connected') && (
              <button onClick={onShowProfile} className="connect-link">
                Connect OneDrive
              </button>
            )}
          </div>
        )}

        {loading ? (
          <div className="loading">Loading OneDrive files...</div>
        ) : (
          <>
            <div className="file-tree">
              {viewMode === 'tree' ? (
                renderFileTree(files)
              ) : (
                <div className="file-list">
                  {files.map(item => (
                    <div key={item.id} className="file-item">
                      <input
                        type="checkbox"
                        checked={selectedFiles.has(item.id)}
                        onChange={() => toggleFileSelection(item.id)}
                        disabled={item.isFolder}
                      />
                      <span className={item.isFolder ? 'folder-icon' : 'file-icon'}>
                        {item.isFolder ? '📁' : '📄'}
                      </span>
                      <div className="file-details">
                        <span className="file-name">{item.name}</span>
                        {item.parentPath && (
                          <span className="file-path">{item.parentPath}</span>
                        )}
                      </div>
                      <span className="file-size">
                        {!item.isFolder && formatFileSize(item.size)}
                      </span>
                      <span className="file-modified">
                        {new Date(item.lastModified).toLocaleDateString()}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {selectedFiles.size > 0 && (
              <div className="sync-toolbar">
                <span>{selectedFiles.size} files selected</span>
                <button onClick={() => setSelectedFiles(new Set())}>
                  Clear Selection
                </button>
                <button onClick={syncSelectedFiles} className="sync-button">
                  Sync Selected Files
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </PermissionGate>
  );
}

export default OneDriveManagement;
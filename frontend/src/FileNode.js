import React, { useState } from 'react';
import { API_BASE_URL } from './config/api';

// This component receives setIsSyncing from the dashboard to trigger the global progress bar
export default function FileNode({ file, onActionComplete, setIsSyncing, setActiveTaskId }) {
  const [isOpen, setIsOpen] = useState(false);
  const [children, setChildren] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  const isFolder = file.mimeType.includes('folder');

  const handleToggle = async () => {
    if (!isFolder) return;
    if (!isOpen && children.length === 0) {
      setIsLoading(true);
      try {
        const response = await fetch(`${API_BASE_URL}/drive/synced-tree/${file.id}`, { credentials: 'include' });
        if (response.ok) {
          const data = await response.json();
          const sortedChildren = (data.files || []).sort((a, b) => {
             const aIsFolder = a.mimeType.includes('folder');
             const bIsFolder = b.mimeType.includes('folder');
             if (aIsFolder && !bIsFolder) return -1;
             if (!aIsFolder && bIsFolder) return 1;
             return a.name.localeCompare(b.name);
          });
          setChildren(sortedChildren);
        }
      } catch (error) {
        console.error("Failed to fetch folder contents:", error);
      }
      setIsLoading(false);
    }
    setIsOpen(!isOpen);
  };

  const handleIngest = async (e, fileId) => {
    e.stopPropagation();
    setIsSyncing(true); // Activate the global progress bar and SSE listener
    try {
      const response = await fetch(`${API_BASE_URL}/drive/files/${fileId}/ingest`, {
        method: 'POST', credentials: 'include' 
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }
      // We do NOT refresh here. We wait for the SSE signal in App.js.
    } catch (error) {
      console.error("Ingest failed:", error);
      alert("Failed to start ingestion for the file.");
      setIsSyncing(false); // Turn off progress bar only if the initial API call fails
    }
  };

  const handleDeSync = async (e, fileId) => {
    e.stopPropagation();
    if (!window.confirm(`Are you sure you want to de-sync '${file.name}'?`)) return;
    setIsSyncing(true); // Activate the global progress bar and SSE listener
    try {
      await fetch(`${API_BASE_URL}/drive/files/${fileId}`, { 
        method: 'DELETE', credentials: 'include' 
      });
      // We do NOT refresh here. We wait for the SSE signal in App.js.
    } catch (error) {
      console.error("De-sync failed:", error);
      alert("Failed to de-sync the file.");
      setIsSyncing(false);
    }
  };

  return (
    <div className="file-node">
      <div 
        className={`synced-list-item ${isFolder ? '' : (file.is_synced ? 'synced' : 'not-synced')}`}
        onClick={handleToggle}
        style={{ cursor: isFolder ? 'pointer' : 'default' }}
      >
        <span className="file-icon">
          {isFolder ? (<span className={`arrow ${isOpen ? 'down' : 'right'}`}></span>) : ('📄')}
        </span>
        <span className="file-name">{file.name}</span>
        <div className="file-actions">
          {file.is_synced && !isFolder && (
            <button onClick={(e) => handleDeSync(e, file.id)} className="action-button desync">-</button>
          )}
          {!file.is_synced && !isFolder && (
            <button onClick={(e) => handleIngest(e, file.id)} className="action-button ingest">+</button>
          )}
        </div>
      </div>
      {isOpen && (
        <div className="file-children">
          {isLoading && <div className="loading-text">Loading...</div>}
          {children.map(child => <FileNode key={child.id} file={child} onActionComplete={onActionComplete} setIsSyncing={setIsSyncing} />)}
        </div>
      )}
    </div>
  );
}

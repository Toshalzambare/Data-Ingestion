import React, { useState } from 'react';
import { API_BASE_URL } from './config/api';

// This component receives setIsSyncing from the dashboard to trigger the global progress bar
export default function OneDriveFileNode({ file, onActionComplete, setIsSyncing, setActiveTaskId }) {
  const [isOpen, setIsOpen] = useState(false);
  const [children, setChildren] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  const isFolder = file.mimeType && file.mimeType.includes('folder');

  const handleToggle = async () => {
    if (!isFolder) return;
    if (!isOpen && children.length === 0) {
      setIsLoading(true);
      try {
        // For OneDrive, we need to fetch children differently
        // Since the tree structure is already loaded, we can use the existing children
        if (file.children) {
          const sortedChildren = (file.children || []).sort((a, b) => {
             const aIsFolder = a.mimeType && a.mimeType.includes('folder');
             const bIsFolder = b.mimeType && b.mimeType.includes('folder');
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
      // For OneDrive, we need a different endpoint
      await fetch(`${API_BASE_URL}/api/onedrive/sync`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file_ids: [fileId] }),
        credentials: 'include' 
      });
      // We do NOT refresh here. We wait for the SSE signal in App.js.
    } catch (error) {
      console.error("Ingest failed:", error);
      alert("Failed to start ingestion for the file.");
      setIsSyncing(false); // Turn off progress bar only if the initial API call fails
    }
  };

  const handleDesync = async (e, fileId) => {
    e.stopPropagation();
    if (!window.confirm("Are you sure you want to remove this file from your synced files?")) return;
    try {
      // Call the desync endpoint to remove file from all systems
      const response = await fetch(`${API_BASE_URL}/api/onedrive/desync/${fileId}`, {
        method: 'DELETE', 
        credentials: 'include'
      });
      
      if (!response.ok) {
        throw new Error(`Failed to desync file: ${response.statusText}`);
      }
      
      // Refresh the file list to reflect the change
      onActionComplete();
    } catch (error) {
      console.error("Desync failed:", error);
      alert("Failed to remove file. Please try again.");
    }
  };

  return (
    <div className="file-node">
      <div className={`synced-list-item ${file.synced ? 'synced' : 'not-synced'}`}>
        {isFolder && (
          <button onClick={handleToggle} className="file-icon">
            {isOpen ? '📂' : '📁'}
          </button>
        )}
        {!isFolder && <span className="file-icon">📄</span>}
        <span className="file-name" onClick={isFolder ? handleToggle : undefined}>
          {file.name}
        </span>
        <div className="file-actions">
          {!isFolder && !file.synced && (
            <button
              className="action-button ingest"
              onClick={(e) => handleIngest(e, file.id)}
              title="Ingest this file"
            >
              +
            </button>
          )}
          {!isFolder && file.synced && (
            <button
              className="action-button desync"
              onClick={(e) => handleDesync(e, file.id)}
              title="Desync this file"
            >
              -
            </button>
          )}
        </div>
      </div>
      {isFolder && isOpen && (
        <div className="file-children">
          {isLoading ? (
            <div className="loading-text">Loading...</div>
          ) : (
            children.map((child) => (
              <OneDriveFileNode
                key={child.id}
                file={child}
                onActionComplete={onActionComplete}
                setIsSyncing={setIsSyncing}
                setActiveTaskId={setActiveTaskId}
              />
            ))
          )}
        </div>
      )}
    </div>
  );
}
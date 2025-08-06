// --- REPLACE your existing FileNode.js with this complete, final version ---
import React, { useState } from 'react';

export default function FileNode({ file, onActionComplete }) {
  const [isOpen, setIsOpen] = useState(false);
  const [children, setChildren] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  const isFolder = file.mimeType.includes('folder');

  const handleToggle = async () => {
    if (!isFolder) return;
    if (!isOpen && children.length === 0) {
      setIsLoading(true);
      try {
        const response = await fetch(`http://localhost:8000/drive/tree/${file.id}`, { credentials: 'include' });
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

  // --- NEW: API call for ingesting a file ---
  const handleIngest = async (e, fileId) => {
    e.stopPropagation(); // Prevent the folder from toggling
    await fetch(`http://localhost:8000/drive/files/${fileId}/ingest`, { 
      method: 'POST', 
      credentials: 'include' 
    });
    alert(`Ingestion started for ${file.name}. It will turn green shortly.`);
    // We can add a delay before refreshing to give the backend time
    setTimeout(onActionComplete, 5000); // Refresh the tree after 5 seconds
  };

  // --- NEW: API call for de-syncing a file ---
  const handleDeSync = async (e, fileId) => {
    e.stopPropagation(); // Prevent the folder from toggling

    // 1. ADD a confirmation dialog for safety
    if (!window.confirm(`Are you sure you want to de-sync '${file.name}'? This will remove it from your knowledge hub.`)) {
      return; // Stop if the user clicks 'Cancel'
    }

    // 2. ADD logging and error handling
    console.log(`Attempting to de-sync file with ID: ${fileId}`);
    try {
      const response = await fetch(`http://localhost:8000/drive/files/${fileId}`, { 
        method: 'DELETE', 
        credentials: 'include' 
      });

      if (!response.ok) {
        throw new Error('Server responded with an error.');
      }

      onActionComplete(); // Refresh the tree if successful
    } catch (error) {
      console.error("De-sync failed:", error);
      alert("Failed to de-sync the file. Check the console for errors.");
    }
  };

  return (
    <div className="file-node">
      <div 
        className={`synced-list-item ${file.is_synced ? 'synced' : 'not-synced'}`}
        onClick={handleToggle}
        style={{ cursor: isFolder ? 'pointer' : 'default' }}
      >
        <span className="file-icon">{isFolder ? <span className={`arrow ${isOpen ? 'down' : 'right'}`}></span> : '📄'}</span>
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
          {children.map(child => <FileNode key={child.id} file={child} onActionComplete={onActionComplete} />)}
        </div>
      )}
    </div>
  );
}
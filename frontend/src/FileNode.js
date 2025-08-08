import React, { useState } from 'react';

// This component now accepts setIsSyncing to trigger the global progress bar
export default function FileNode({ file, onActionComplete, setIsSyncing }) {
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

  // Triggers the ingestion and the progress bar
  const handleIngest = async (e, fileId) => {
    e.stopPropagation();
    try {
      setIsSyncing(true); // Activate the progress bar
      await fetch(`http://localhost:8000/drive/files/${fileId}/ingest`, { 
        method: 'POST', 
        credentials: 'include' 
      });
      // The progress bar will now handle UI updates and completion
    } catch (error) {
      console.error("Ingest failed:", error);
      alert("Failed to start ingestion for the file.");
      setIsSyncing(false); // Stop progress on error
    }
  };

  // Triggers the de-sync and the progress bar
  const handleDeSync = async (e, fileId) => {
    e.stopPropagation();
    if (!window.confirm(`Are you sure you want to de-sync '${file.name}'?`)) return;
    try {
      setIsSyncing(true); // Activate the progress bar
      await fetch(`http://localhost:8000/drive/files/${fileId}`, { 
        method: 'DELETE', 
        credentials: 'include' 
      });
      // The progress bar will now handle UI updates and completion
    } catch (error) {
      console.error("De-sync failed:", error);
      alert("Failed to de-sync the file.");
      setIsSyncing(false); // Stop progress on error
    }
  };

  return (
    <div className="file-node">
      <div 
        className={`synced-list-item ${file.is_synced ? 'synced' : 'not-synced'}`}
        onClick={handleToggle}
        style={{ cursor: isFolder ? 'pointer' : 'default' }}
      >
        <span className="file-icon">
          {isFolder ? (
            <span className={`arrow ${isOpen ? 'down' : 'right'}`}></span>
          ) : (
            '📄'
          )}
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

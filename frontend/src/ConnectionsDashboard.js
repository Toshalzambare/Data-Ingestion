import React, { useState, useEffect, useRef, useCallback } from 'react';
import FileNode from './FileNode';
import OneDriveFileNode from './OneDriveFileNode';
// import Settings from './Settings'; // Currently not used
import './ConnectionsDashboard.css';
import { API_BASE_URL } from './config/api';

// This component receives props from App.js to interact with the global state
export default function ConnectionsDashboard({ currentUser, setIsSyncing, refreshTrigger, setActiveTaskId, setActiveTaskCount }) {
  // State for manual uploads and Drive files now lives here
  const [sourceFiles, setSourceFiles] = useState([]);
  const [driveFiles, setDriveFiles] = useState([]);
  const [oneDriveFiles, setOneDriveFiles] = useState([]);
  const [isDriveListOpen, setIsDriveListOpen] = useState(true);
  const [isOneDriveListOpen, setIsOneDriveListOpen] = useState(true);
  
  // State for UI elements
  const [urlInput, setUrlInput] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef(null);
  const [activeTab] = useState('sources'); // setActiveTab not needed currently

  // --- Data Fetching Functions ---
  const fetchSources = useCallback(async () => {
    if (!currentUser) return;
    try {
      const response = await fetch(`${API_BASE_URL}/sources`, { credentials: 'include' });
      const data = await response.json();
      setSourceFiles(data.sources || []);
    } catch (error) {
      console.error('Error fetching sources:', error);
    }
  }, [currentUser]);

  const fetchDriveTree = useCallback(async () => {
    if (!currentUser) return;
    // Only fetch if Google Drive is connected
    if (!currentUser.connected_services?.includes('google_drive')) {
      setDriveFiles([]);
      return;
    }

    try {
      const response = await fetch(`${API_BASE_URL}/drive/synced-tree/root`, { credentials: 'include' });
      if (response.ok) {
        const data = await response.json();
        const sortedFiles = (data.files || []).sort((a, b) => {
          const aIsFolder = a.mimeType.includes('folder');
          const bIsFolder = b.mimeType.includes('folder');
          if (aIsFolder && !bIsFolder) return -1;
          if (!aIsFolder && bIsFolder) return 1;
          return a.name.localeCompare(b.name);
        });
        setDriveFiles(sortedFiles);
      }
    } catch (error) {
      console.error("Error fetching drive tree:", error);
    }
  }, [currentUser]);

  const fetchOneDriveTree = useCallback(async () => {
    if (!currentUser) return;
    // Only fetch if OneDrive is connected
    if (!currentUser.connected_services?.includes('onedrive')) {
      setOneDriveFiles([]);
      return;
    }

    try {
      const response = await fetch(`${API_BASE_URL}/api/onedrive/synced-tree`, { credentials: 'include' });
      if (response.ok) {
        const data = await response.json();
        const sortedFiles = (data.tree || []).sort((a, b) => {
          const aIsFolder = a.mimeType && a.mimeType.includes('folder');
          const bIsFolder = b.mimeType && b.mimeType.includes('folder');
          if (aIsFolder && !bIsFolder) return -1;
          if (!aIsFolder && bIsFolder) return 1;
          return a.name.localeCompare(b.name);
        });
        setOneDriveFiles(sortedFiles);
      }
    } catch (error) {
      console.error("Error fetching OneDrive tree:", error);
    }
  }, [currentUser]);

  // --- Effects to load data when the component mounts ---
  useEffect(() => {
    fetchSources();
    fetchDriveTree();
    fetchOneDriveTree();
  }, [fetchSources, fetchDriveTree, fetchOneDriveTree, refreshTrigger])

  // --- Ingestion Handlers ---
  const uploadFiles = async (files) => {
    if (files.length > 15) { // Optional: A limit to prevent overwhelming the browser
        alert("You can upload a maximum of 15 files at a time.");
        return;
    }
    setActiveTaskCount(files.length);
    setIsSyncing(true); // Set the global syncing state once for the whole batch

    // Create an array of promises, one for each file upload
    const uploadPromises = files.map(file => {
        const formData = new FormData();
        formData.append('file', file);
        return fetch(`${API_BASE_URL}/upload`, {
            method: 'POST',
            body: formData,
            credentials: 'include'
        });
    });

    try {
        // Promise.all sends all requests concurrently and waits for all to complete
        await Promise.all(uploadPromises);
        // The individual progress updates will come from the SSE stream automatically
    } catch (error) {
        console.error('Error during multi-file upload:', error);
        alert('An error occurred during upload. Some files may not have been queued.');
    }
    // Note: We don't set isSyncing(false) here. The SSE stream will do that 
    // when the last task reports it is done.
};

const handleRefresh = async () => {
  fetchDriveTree();
};

const handleOneDriveRefresh = async () => {
  fetchOneDriveTree();
};


  const handleUrlIngest = async () => {
    if (!urlInput.trim()) return;
    try {
      setIsSyncing(true);
      const response = await fetch(`${API_BASE_URL}/ingest_url`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: urlInput }), credentials: 'include'
      });
      const data = await response.json();
      setActiveTaskId(data.task_id);
      setUrlInput('');
    } catch (error) {
      alert('Error ingesting URL.');
      setIsSyncing(false);
    }
  };

  const handleDelete = async (fileName) => {
    if (!window.confirm(`Are you sure you want to delete ${fileName}?`)) return;
    try {
      await fetch(`${API_BASE_URL}/delete`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: fileName }), credentials: 'include'
      });
      fetchSources(); // Re-fetch the list after deleting
    } catch (error) {
      alert('Error deleting file.');
    }
  };

  const acceptedFiles = [
    ".pdf", ".docx", ".doc", ".txt", ".rtf", ".md", ".odt",
    ".xlsx", ".xls", ".csv", ".pptx", ".ppt", ".mp4", ".mov", 
    ".avi", ".mp3", ".wav", ".m4a", ".jpg", ".jpeg", ".png",
    ".html", ".css", ".js", ".py", ".java", ".c", ".cpp",
    ".json", ".xml", ".yaml", ".yml", ".sql", ".zip", ".rar", 
    ".7z", ".tar", ".gz", ".gif", ".bmp", ".webp", ".svg", 
    ".tiff", ".epub", ".ipynb"
  ].join(',');

  const handleDragOver = (event) => { event.preventDefault(); setIsDragging(true); };
  const handleDragLeave = (event) => { event.preventDefault(); setIsDragging(false); };
  
  const handleFileUpload = (event) => {
    const files = Array.from(event.target.files);
    if (files.length) uploadFiles(files);
};

const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    const files = Array.from(event.dataTransfer.files);
    if (files.length) uploadFiles(files);
};

  return (
    <div className="connections-dashboard">
          {activeTab === 'sources' && (
            <div className="dashboard-content">
              <div className="dashboard-column">
                <h3>Manual Uploads</h3>
                <div
                  className={`upload-area ${isDragging ? 'dragging' : ''}`}
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                >
                  <input
                    type="file"
                    multiple
                    ref={fileInputRef}
                    onChange={handleFileUpload}
                    style={{ display: 'none' }}
                    accept={acceptedFiles}
                  />
                  <button
                    className="button-primary"
                    onClick={() => fileInputRef.current.click()}
                  >
                    Upload File
                  </button>
                  <p>or drag and drop here</p>
                </div>
  
                <div className="url-ingest-area">
                  <input
                    type="text"
                    placeholder="Or paste a URL to ingest"
                    value={urlInput}
                    onChange={(e) => setUrlInput(e.target.value)}
                  />
                  <button className="button-primary" onClick={handleUrlIngest}>
                    Ingest URL
                  </button>
                </div>
  
                <div className="source-list">
                  {sourceFiles.map((fileName, index) => (
                    <div key={index} className="source-list-item">
                      <span>{fileName}</span>
                      <button
                        onClick={() => handleDelete(fileName)}
                        className="button-delete-small"
                      >
                        Delete
                      </button>
                    </div>
                  ))}
                </div>
              </div>
  
              <div className="dashboard-column">
                {/* A new, more robust header structure */}
                <div className="drive-header">
                  <span className="drive-header-title">Synced from Google Drive</span>
                  <div className="drive-header-actions">
                    <button className="button-resync" onClick={handleRefresh} title="Refresh">
                      🔄
                    </button>
                    <button className="button-toggle-drive" onClick={() => setIsDriveListOpen(!isDriveListOpen)} title="Toggle list view">
                      <span className={`arrow ${isDriveListOpen ? 'down' : 'right'}`}></span>
                    </button>
                  </div>
                </div>

                {/* The list now appears correctly below the header */}
                {isDriveListOpen && (
                  <div className="synced-sources-list full-height">
                    {driveFiles.length > 0 ? (
                      driveFiles.map((file) => (
                        <FileNode
                          key={file.id}
                          file={file}
                          onActionComplete={() => fetchDriveTree()}
                          setIsSyncing={setIsSyncing}
                          setActiveTaskId={setActiveTaskId}
                        />
                      ))
                    ) : (
                      <div className="synced-list-item-empty">
                        Drive files will be here
                      </div>
                    )}
                  </div>
                )}

                {/* OneDrive Section */}
                <div className="drive-header" style={{marginTop: '20px'}}>
                  <span className="drive-header-title">Synced from OneDrive</span>
                  <div className="drive-header-actions">
                    <button className="button-resync" onClick={handleOneDriveRefresh} title="Refresh">
                      🔄
                    </button>
                    <button className="button-toggle-drive" onClick={() => setIsOneDriveListOpen(!isOneDriveListOpen)} title="Toggle list view">
                      <span className={`arrow ${isOneDriveListOpen ? 'down' : 'right'}`}></span>
                    </button>
                  </div>
                </div>

                {/* OneDrive list */}
                {isOneDriveListOpen && (
                  <div className="synced-sources-list full-height">
                    {oneDriveFiles.length > 0 ? (
                      oneDriveFiles.map((file) => (
                        <OneDriveFileNode
                          key={file.id}
                          file={file}
                          onActionComplete={() => fetchOneDriveTree()}
                          setIsSyncing={setIsSyncing}
                          setActiveTaskId={setActiveTaskId}
                        />
                      ))
                    ) : (
                      <div className="synced-list-item-empty">
                        OneDrive files will be here
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          )}
    </div>
  );
  
}
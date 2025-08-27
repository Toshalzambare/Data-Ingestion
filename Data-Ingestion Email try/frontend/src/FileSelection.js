// In frontend/src/FileSelection.js

import React, { useState, useEffect, useCallback } from 'react';

export default function FileSelection({ currentUser, setIsSyncing }) {
  const [allFiles, setAllFiles] = useState([]);
  const [selectedFileIds, setSelectedFileIds] = useState(new Set());
  const [isLoading, setIsLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');





  const handleSync = async () => {
    setIsSyncing(true); // Show the global progress bar
    
    // Create a map of {id: name} for the selected files
    const selectedNamesMap = {};
    allFiles.forEach(file => {
      if (selectedFileIds.has(file.id)) {
        selectedNamesMap[file.id] = file.name;
      }
    });

    try {
      await fetch(`http://localhost:8000/drive/update-selection`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          selected_ids: Array.from(selectedFileIds),
          selected_names: selectedNamesMap,
        }),
        credentials: 'include'
      });
      // The SSE stream will provide progress updates
    } catch (error) {
      console.error("Failed to start sync:", error);
      alert("Failed to start the sync process. Please try again.");
      setIsSyncing(false);
    }
  };

  const fetchData = useCallback(async () => {
    setIsLoading(true);
    try {
      // Fetch all files from Google Drive
      const filesResponse = await fetch(`http://localhost:8000/drive/all-files`, { credentials: 'include' });
      const filesData = await filesResponse.json();
      setAllFiles(filesData.files || []);

      // Fetch the list of already-synced files
      const selectionResponse = await fetch(`http://localhost:8000/drive/synced-selection`, { credentials: 'include' });
      const selectionData = await selectionResponse.json();
      // Initialize the selection state with the files that are already synced
      setSelectedFileIds(new Set(selectionData.synced_file_ids || []));

    } catch (error) {
      console.error("Failed to fetch data:", error);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleCheckboxChange = (fileId) => {
    const newSelection = new Set(selectedFileIds);
    if (newSelection.has(fileId)) {
      newSelection.delete(fileId);
    } else {
      newSelection.add(fileId);
    }
    setSelectedFileIds(newSelection);
  };

  const filteredFiles = allFiles.filter(file => 
    file.name.toLowerCase().includes(searchTerm.toLowerCase())
  );


  const handleSelectAll = (e) => {
    const newSelection = new Set(selectedFileIds);
    if (e.target.checked) {
      // Add all visible files to the selection
      filteredFiles.forEach(file => newSelection.add(file.id));
    } else {
      // Remove all visible files from the selection
      filteredFiles.forEach(file => newSelection.delete(file.id));
    }
    setSelectedFileIds(newSelection);
  };

  // --- DETERMINE THE CHECKED STATE FOR THE MASTER CHECKBOX ---
  const isAllSelected = filteredFiles.length > 0 && filteredFiles.every(file => selectedFileIds.has(file.id));


  return (
    <div>
      <div className="file-selection-header">
        <p>Select the files you want to include in your knowledge hub. Your choices will override any exclusion rules.</p>
        <button className="button-primary" onClick={handleSync} disabled={isLoading}>
          Sync Selections
        </button>
        <input 
          type="text"
          placeholder="Search all Drive files..."
          className="search-bar"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
        />
      </div>
      <div className="file-list-container">
            {isLoading ? (
                <p>Loading your Drive files...</p>
            ) : (
                <> {/* --- WRAPPER START --- */}
                {filteredFiles.length > 0 && (
                    <div className="file-list-item select-all-item">
                    <input
                        type="checkbox"
                        id="select-all"
                        checked={isAllSelected}
                        onChange={handleSelectAll}
                    />
                    <label htmlFor="select-all">Select All</label>
                    </div>
                )}
                {filteredFiles.map(file => (
                    <div key={file.id} className="file-list-item">
                    <input 
                        type="checkbox"
                        id={file.id}
                        checked={selectedFileIds.has(file.id)}
                        onChange={() => handleCheckboxChange(file.id)}
                    />
                    <label htmlFor={file.id}>{file.name}</label>
                    </div>
                ))}
                </>
            )}
            </div>
    </div>
  );
}
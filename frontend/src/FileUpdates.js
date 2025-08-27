// In frontend/src/FileUpdates.js

import React, { useState, useEffect, useCallback } from 'react';

export default function FileUpdates({ currentUser, refreshTrigger, onUpdateComplete }) {
  const [updates, setUpdates] = useState([]);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [isLoading, setIsLoading] = useState(true);

  const fetchUpdates = useCallback(async () => {
    if (!currentUser) return;
    setIsLoading(true);
    try {
      const response = await fetch('http://localhost:8000/drive/pending-updates', { credentials: 'include' });
      const data = await response.json();
      setUpdates(data.updates || []);
    } catch (error) {
      console.error("Failed to fetch updates:", error);
    } finally {
      setIsLoading(false);
    }
  }, [currentUser]);

  useEffect(() => {
    fetchUpdates();
  }, [fetchUpdates, refreshTrigger]);

  const handleCheckboxChange = (id) => {
    const newSelection = new Set(selectedIds);
    if (newSelection.has(id)) {
      newSelection.delete(id);
    } else {
      newSelection.add(id);
    }
    setSelectedIds(newSelection);
  };

  const handleAction = async (action) => {
    if (selectedIds.size === 0) {
      alert(`Please select updates to ${action}.`);
      return;
    }
    
    const endpoint = action === 'apply' ? '/drive/apply-updates' : '/drive/ignore-updates';
    
    try {
      await fetch(`http://localhost:8000${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ update_ids: Array.from(selectedIds) }),
        credentials: 'include'
      });
      setSelectedIds(new Set()); // Clear selection
      onUpdateComplete(); // Trigger global refresh
    } catch (error) {
      alert(`Failed to ${action} updates.`);
    }
  };

  const getIconForChange = (changeType) => {
    if (changeType === 'deleted') return '–';
    if (changeType === 'modified') return '~';
    return '+';
  };

  return (
    <div>
      <div className="file-selection-header">
        <p>Review changes from your Google Drive. Select the updates you want to apply or ignore.</p>
        <div className="update-actions">
          <button className="button-primary" onClick={() => handleAction('apply')}>Apply Selected</button>
          <button className="button-secondary" onClick={() => handleAction('ignore')}>Ignore Selected</button>
        </div>
      </div>
      <div className="file-list-container">
        {isLoading && <p>Loading updates...</p>}
        {!isLoading && updates.length === 0 && <p>No pending updates from Google Drive.</p>}
        {updates.map(update => (
          <div key={update.id} className={`file-list-item update-${update.change_type}`}>
            <input 
              type="checkbox"
              id={`update-${update.id}`}
              checked={selectedIds.has(update.id)}
              onChange={() => handleCheckboxChange(update.id)}
            />
            <label htmlFor={`update-${update.id}`}>
              <span className="change-icon">{getIconForChange(update.change_type)}</span>
              {update.file_name}
            </label>
            <span className="update-timestamp">
              {new Date(update.timestamp).toLocaleString()}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from './config/api';
import OneDriveFileSelection from './OneDriveFileSelection';
import OneDriveFileUpdates from './OneDriveFileUpdates';
import './App.css';
import './DriveManagement.css';

export default function OneDriveManagement({ currentUser, setIsSyncing, setActiveTaskCount, setCompletedTaskCount, refreshTrigger, setRefreshTrigger, initialTab }) {
  const [activeTab, setActiveTab] = useState(initialTab || 'selection');

  const handleUpdateComplete = () => {
    setRefreshTrigger(prev => !prev);
  };

  useEffect(() => {
    setActiveTab(initialTab);
  }, [initialTab]);

  // Trigger delta sync check when component loads
  useEffect(() => {
    if (currentUser) {
      // Check for OneDrive updates
      fetch(`${API_BASE_URL}/onedrive/check-updates`, { 
        method: 'POST',
        credentials: 'include' 
      }).then(res => res.json())
        .then(data => console.log('OneDrive sync check on mount:', data))
        .catch(err => console.error('Failed to check OneDrive updates:', err));
    }
  }, [currentUser]);

  return (
    <div className="drive-management-view">
      <div className="dashboard-tabs">
        <button
          className={`tab-button ${activeTab === 'selection' ? 'active' : ''}`}
          onClick={() => setActiveTab('selection')}
        >
          File Selection
        </button>
        <button
          className={`tab-button ${activeTab === 'updates' ? 'active' : ''}`}
          onClick={() => setActiveTab('updates')}
        >
          File Updates
        </button>
      </div>

      <div className="dashboard-content">
        {activeTab === 'selection' && (
          <OneDriveFileSelection 
            currentUser={currentUser} 
            setIsSyncing={setIsSyncing} 
            setActiveTaskCount={setActiveTaskCount} 
          />
        )}
        {activeTab === 'updates' && (
          <OneDriveFileUpdates 
            currentUser={currentUser} 
            refreshTrigger={refreshTrigger} 
            onUpdateComplete={handleUpdateComplete} 
            setIsSyncing={setIsSyncing}
            setActiveTaskCount={setActiveTaskCount}
            setCompletedTaskCount={setCompletedTaskCount}
          />
        )}
      </div>
    </div>
  );
}
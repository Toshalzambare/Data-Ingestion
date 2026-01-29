// In frontend/src/DriveManagement.js

import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from './config/api';
import FileSelection from './FileSelection';
import FileUpdates from './FileUpdates';
 // eslint-disable-next-line no-unused-vars
import Settings from './Settings';

export default function DriveManagement({ currentUser, setIsSyncing, setActiveTaskCount, setCompletedTaskCount, refreshTrigger, setRefreshTrigger, initialTab }) {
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
      // Check for Google Drive updates
      fetch(`${API_BASE_URL}/drive/check-updates`, { 
        method: 'POST',
        credentials: 'include' 
      }).then(res => res.json())
        .then(data => console.log('Drive sync check on mount:', data))
        .catch(err => console.error('Failed to check drive updates:', err));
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
        {/*<button
          className={`tab-button ${activeTab === 'rules' ? 'active' : ''}`}
          onClick={() => setActiveTab('rules')}
        >
          Rules
        </button> */}
        <button
          className={`tab-button ${activeTab === 'updates' ? 'active' : ''}`}
          onClick={() => setActiveTab('updates')}
        >
          File Updates
        </button>
      </div>

      <div className="dashboard-content">
      {activeTab === 'selection' && <FileSelection currentUser={currentUser} setIsSyncing={setIsSyncing} setActiveTaskCount={setActiveTaskCount} />}
        {/* Hidden Rules/Settings Tab - Commented out but preserved for future use
        {activeTab === 'rules' && <Settings currentUser={currentUser} />}
        */}
        {activeTab === 'updates' && 
          <FileUpdates 
            currentUser={currentUser} 
            refreshTrigger={refreshTrigger} 
            onUpdateComplete={handleUpdateComplete} 
            setIsSyncing={setIsSyncing}
            setActiveTaskCount={setActiveTaskCount}
            setCompletedTaskCount={setCompletedTaskCount}
          />
        }
      </div>
    </div>
  );
}
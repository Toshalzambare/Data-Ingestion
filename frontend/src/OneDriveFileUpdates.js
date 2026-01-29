import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { API_BASE_URL } from './config/api';
import './App.css';
import './FileUpdates.css';

// Update type icons and colors
const UPDATE_ICONS = {
  added: '➕',      // New file
  modified: '✏️',   // Modified/edited file  
  deleted: '🗑️',    // Deleted file (in recycle bin)
  restored: '♻️',   // Restored from recycle bin
  renamed: '✒️',    // Renamed file
  moved: '📁'      // Moved to different folder
};

const UPDATE_COLORS = {
  added: '#28a745',      // Green
  modified: '#ffc107',   // Yellow/Amber
  deleted: '#dc3545',    // Red
  restored: '#17a2b8',   // Cyan
  renamed: '#6f42c1',    // Purple
  moved: '#fd7e14'       // Orange
};

// Helper function to categorize updates by date
function categorizeUpdatesByDate(updates) {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today);
  yesterday.setDate(yesterday.getDate() - 1);
  
  const categories = {
    today: [],
    yesterday: [],
    older: {} // Grouped by date string
  };
  
  updates.forEach(update => {
    const updateDate = new Date(update.timestamp);
    const updateDateOnly = new Date(updateDate.getFullYear(), updateDate.getMonth(), updateDate.getDate());
    
    if (updateDateOnly.getTime() === today.getTime()) {
      categories.today.push(update);
    } else if (updateDateOnly.getTime() === yesterday.getTime()) {
      categories.yesterday.push(update);
    } else {
      // Group older updates by date
      const dateKey = updateDateOnly.toLocaleDateString('en-US', { 
        month: 'short', 
        day: 'numeric',
        year: updateDateOnly.getFullYear() !== now.getFullYear() ? 'numeric' : undefined
      });
      if (!categories.older[dateKey]) {
        categories.older[dateKey] = [];
      }
      categories.older[dateKey].push(update);
    }
  });
  
  // Sort updates within each category by timestamp (newest first)
  categories.today.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
  categories.yesterday.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
  Object.keys(categories.older).forEach(dateKey => {
    categories.older[dateKey].sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
  });
  
  return categories;
}

// Collapsible category component
function UpdateCategory({ title, updates, selectedIds, onCheckboxChange, isExpanded, onToggle }) {
  if (updates.length === 0) return null;
  
  return (
    <div className="update-category">
      <div className="category-header" onClick={onToggle}>
        <span className="category-toggle">{isExpanded ? '▼' : '▶'}</span>
        <span className="category-title">{title}</span>
        <span className="category-count">({updates.length})</span>
      </div>
      {isExpanded && (
        <div className="category-content">
          {updates.map(update => (
            <UpdateItem 
              key={update.id} 
              update={update} 
              isSelected={selectedIds.has(update.id)}
              onCheckboxChange={onCheckboxChange}
            />
          ))}
        </div>
      )}
    </div>
  );
}

// Individual update item
function UpdateItem({ update, isSelected, onCheckboxChange }) {
  const icon = UPDATE_ICONS[update.change_type] || '📄';
  const color = UPDATE_COLORS[update.change_type] || '#6c757d';
  
  return (
    <div className="update-item">
      <input
        type="checkbox"
        checked={isSelected}
        onChange={() => onCheckboxChange(update.id)}
        className="update-checkbox"
      />
      <span className="update-icon" style={{ color }}>
        {icon}
      </span>
      <div className="update-details">
        <div className="update-filename">{update.file_name}</div>
        <div className="update-meta">
          <span className="update-type">{update.change_type}</span>
          <span className="update-time">
            {new Date(update.timestamp).toLocaleString('en-US', {
              hour: 'numeric',
              minute: '2-digit',
              hour12: true
            })}
          </span>
        </div>
      </div>
    </div>
  );
}

export default function OneDriveFileUpdates({ 
  currentUser, 
  refreshTrigger, 
  onUpdateComplete, 
  setIsSyncing,
  setActiveTaskCount,
  setCompletedTaskCount 
}) {
  const [updates, setUpdates] = useState([]);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [isLoading, setIsLoading] = useState(true);
  const [filterType, setFilterType] = useState('all');
  const [expandedCategories, setExpandedCategories] = useState({
    today: true,
    yesterday: true,
    older: {}
  });

  // Fetch updates from backend
  const fetchUpdates = useCallback(async () => {
    if (!currentUser) {
      setUpdates([]);
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/onedrive/pending-updates`, { 
        credentials: 'include' 
      });
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => null);
        
        // Check if authentication failed
        if (response.status === 401 || (errorData && (errorData.error === 'authentication_failed' || errorData.requiresReconnect))) {
          // Show Windows notification
          if ('Notification' in window && Notification.permission === 'granted') {
            new Notification('OneDrive Authentication Failed', {
              body: 'Your OneDrive authentication has expired. Please reconnect OneDrive from your profile.',
              icon: '/favicon.ico',
              requireInteraction: true
            });
          }
          
          // Show alert as fallback
          alert('OneDrive Authentication Failed!\n\nYour OneDrive authentication has expired. Please reconnect OneDrive from your profile.');
          
          // Redirect to profile page after 3 seconds
          setTimeout(() => {
            window.location.href = '/profile';
          }, 3000);
        }
        
        setUpdates([]);
        return;
      }
      
      const data = await response.json();
      
      // Group updates by file to keep only the latest
      const latestUpdates = {};
      (data.updates || []).forEach(update => {
        const key = update.file_id;
        if (!latestUpdates[key] || new Date(update.timestamp) > new Date(latestUpdates[key].timestamp)) {
          latestUpdates[key] = update;
        }
      });
      
      setUpdates(Object.values(latestUpdates));
    } catch (error) {
      console.error("Failed to fetch OneDrive updates:", error);
      
      // Check if it's an authentication error
      if (error && error.message && (error.message.includes('401') || error.message.includes('authentication'))) {
        // Show Windows notification
        if ('Notification' in window && Notification.permission === 'granted') {
          new Notification('OneDrive Authentication Failed', {
            body: 'Your OneDrive authentication has expired. Please reconnect OneDrive from your profile.',
            icon: '/favicon.ico',
            requireInteraction: true
          });
        }
        
        // Show alert as fallback
        alert('OneDrive Authentication Failed!\n\nYour OneDrive authentication has expired. Please reconnect OneDrive from your profile.');
        
        // Redirect to profile page after 3 seconds
        setTimeout(() => {
          window.location.href = '/profile';
        }, 3000);
      }
    } finally {
      setIsLoading(false);
    }
  }, [currentUser]);

  useEffect(() => {
    fetchUpdates();
  }, [fetchUpdates, refreshTrigger]);

  // Filter updates based on selected type
  const filteredUpdates = useMemo(() => {
    if (filterType === 'all') return updates;
    return updates.filter(update => update.change_type === filterType);
  }, [updates, filterType]);

  // Categorize filtered updates
  const categorizedUpdates = useMemo(() => {
    return categorizeUpdatesByDate(filteredUpdates);
  }, [filteredUpdates]);

  // Toggle category expansion
  const toggleCategory = (category, dateKey = null) => {
    setExpandedCategories(prev => {
      if (dateKey) {
        return {
          ...prev,
          older: {
            ...prev.older,
            [dateKey]: !prev.older[dateKey]
          }
        };
      }
      return {
        ...prev,
        [category]: !prev[category]
      };
    });
  };

  // Handle checkbox changes
  const handleCheckboxChange = (id) => {
    const newSelection = new Set(selectedIds);
    if (newSelection.has(id)) {
      newSelection.delete(id);
    } else {
      newSelection.add(id);
    }
    setSelectedIds(newSelection);
  };

  // Select/Deselect all
  const handleSelectAll = () => {
    if (selectedIds.size === filteredUpdates.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(filteredUpdates.map(u => u.id)));
    }
  };

  // Handle accept action
  const handleAccept = async () => {
    if (selectedIds.size === 0) {
      alert('Please select updates to accept');
      return;
    }
    
    try {
      const response = await fetch(`${API_BASE_URL}/onedrive/apply-updates`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ update_ids: Array.from(selectedIds) }),
        credentials: 'include'
      });
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => null);
        
        // Check if authentication failed
        if (response.status === 401 || (errorData && (errorData.error === 'authentication_failed' || errorData.requiresReconnect))) {
          // Show Windows notification
          if ('Notification' in window && Notification.permission === 'granted') {
            new Notification('OneDrive Authentication Failed', {
              body: 'Your OneDrive authentication has expired. Please reconnect OneDrive from your profile.',
              icon: '/favicon.ico',
              requireInteraction: true
            });
          }
          
          // Show alert as fallback
          alert('OneDrive Authentication Failed!\n\nYour OneDrive authentication has expired. Please reconnect OneDrive from your profile.');
          
          // Redirect to profile page after 3 seconds
          setTimeout(() => {
            window.location.href = '/profile';
          }, 3000);
          return;
        }
        
        throw new Error(`Failed to apply updates: ${response.statusText}`);
      }
      
      const data = await response.json();
      if (data.total_tasks > 0) {
        setCompletedTaskCount(0);
        setActiveTaskCount(data.total_tasks);
        setIsSyncing(true);
      }
      
      // Clear selection and refresh
      setSelectedIds(new Set());
      onUpdateComplete();
    } catch (error) {
      console.error("Failed to apply updates:", error);
      alert('Failed to apply updates');
    }
  };

  // Handle ignore action
  const handleIgnore = async () => {
    if (selectedIds.size === 0) {
      alert('Please select updates to ignore');
      return;
    }
    
    if (!window.confirm(`Are you sure you want to ignore ${selectedIds.size} update(s)?`)) {
      return;
    }
    
    try {
      const response = await fetch(`${API_BASE_URL}/onedrive/ignore-updates`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ update_ids: Array.from(selectedIds) }),
        credentials: 'include'
      });
      
      await response.json();
      
      // Clear selection and refresh
      setSelectedIds(new Set());
      onUpdateComplete();
    } catch (error) {
      console.error('Failed to ignore updates:', error);
      alert('Failed to ignore updates. Please try again.');
    }
  };

  return (
    <div className="file-updates-container">
      {/* Header with legend */}
      <div className="updates-header">
        <h3>OneDrive Updates</h3>
        <p className="updates-description">
          Review changes from your OneDrive. Files are automatically detected when edited, deleted, or added.
        </p>
        
        {/* Legend */}
        <div className="updates-legend">
          <span className="legend-title">Legend:</span>
          {Object.entries(UPDATE_ICONS).map(([type, icon]) => (
            <span key={type} className="legend-item">
              <span style={{ color: UPDATE_COLORS[type] }}>{icon}</span>
              <span className="legend-label">{type}</span>
            </span>
          ))}
        </div>
      </div>

      {/* Filter buttons */}
      <div className="updates-filters">
        <button 
          className={`filter-btn ${filterType === 'all' ? 'active' : ''}`}
          onClick={() => setFilterType('all')}
        >
          All ({updates.length})
        </button>
        <button 
          className={`filter-btn ${filterType === 'added' ? 'active' : ''}`}
          onClick={() => setFilterType('added')}
        >
          New ({updates.filter(u => u.change_type === 'added').length})
        </button>
        <button 
          className={`filter-btn ${filterType === 'modified' ? 'active' : ''}`}
          onClick={() => setFilterType('modified')}
        >
          Modified ({updates.filter(u => u.change_type === 'modified').length})
        </button>
        <button 
          className={`filter-btn ${filterType === 'deleted' ? 'active' : ''}`}
          onClick={() => setFilterType('deleted')}
        >
          Deleted ({updates.filter(u => u.change_type === 'deleted').length})
        </button>
      </div>

      {/* Action buttons */}
      <div className="updates-actions">
        <button className="btn-select-all" onClick={handleSelectAll}>
          {selectedIds.size === filteredUpdates.length ? 'Deselect All' : 'Select All'}
        </button>
        <div className="action-buttons">
          <button 
            className="btn-accept" 
            onClick={handleAccept}
            disabled={selectedIds.size === 0}
          >
            ✓ Accept Selected ({selectedIds.size})
          </button>
          <button 
            className="btn-ignore" 
            onClick={handleIgnore}
            disabled={selectedIds.size === 0}
          >
            ✗ Ignore Selected ({selectedIds.size})
          </button>
        </div>
      </div>

      {/* Updates list */}
      <div className="updates-list">
        {isLoading ? (
          <div className="loading-message">Loading updates...</div>
        ) : filteredUpdates.length === 0 ? (
          <div className="no-updates-message">
            {filterType === 'all' 
              ? 'No pending updates from OneDrive.' 
              : `No ${filterType} updates found.`}
          </div>
        ) : (
          <>
            {/* Today's updates */}
            <UpdateCategory
              title="Today"
              updates={categorizedUpdates.today}
              selectedIds={selectedIds}
              onCheckboxChange={handleCheckboxChange}
              isExpanded={expandedCategories.today}
              onToggle={() => toggleCategory('today')}
            />
            
            {/* Yesterday's updates */}
            <UpdateCategory
              title="Yesterday"
              updates={categorizedUpdates.yesterday}
              selectedIds={selectedIds}
              onCheckboxChange={handleCheckboxChange}
              isExpanded={expandedCategories.yesterday}
              onToggle={() => toggleCategory('yesterday')}
            />
            
            {/* Older updates grouped by date */}
            {Object.entries(categorizedUpdates.older)
              .sort((a, b) => new Date(b[1][0].timestamp) - new Date(a[1][0].timestamp))
              .map(([dateKey, dateUpdates]) => (
                <UpdateCategory
                  key={dateKey}
                  title={dateKey}
                  updates={dateUpdates}
                  selectedIds={selectedIds}
                  onCheckboxChange={handleCheckboxChange}
                  isExpanded={expandedCategories.older[dateKey] || false}
                  onToggle={() => toggleCategory('older', dateKey)}
                />
              ))}
          </>
        )}
      </div>
    </div>
  );
}
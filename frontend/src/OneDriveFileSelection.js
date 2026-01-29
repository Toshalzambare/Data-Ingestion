import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { API_BASE_URL } from './config/api';
import OneDriveSelectionFileNode from './OneDriveSelectionFileNode';
import './App.css';
import './FileSelection.css';

export default function OneDriveFileSelection({ currentUser, setIsSyncing, setActiveTaskCount }) {
  const [driveTree, setDriveTree] = useState([]);
  const [selectedFileIds, setSelectedFileIds] = useState(new Set());
  const [isLoading, setIsLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');

  const itemMap = useMemo(() => {
    const map = new Map();
    const traverse = (nodes) => {
      nodes.forEach(node => {
        map.set(node.id, node);
        if (node.children) traverse(node.children);
      });
    };
    traverse(driveTree);
    return map;
  }, [driveTree]);

  const fetchData = useCallback(async () => {
    setIsLoading(true);
    try {
      const treeResponse = await fetch(`${API_BASE_URL}/onedrive/full-tree`, { credentials: 'include' });
      if (!treeResponse.ok) {
        console.error('Failed to fetch OneDrive tree:', treeResponse.status, treeResponse.statusText);
        const errorData = await treeResponse.json().catch(() => null);
        console.error('Error details:', errorData);
        setDriveTree([]);
      } else {
        const treeData = await treeResponse.json();
        console.log('OneDrive tree data:', treeData);
        
        // Check if authentication failed
        if (treeData.error === 'authentication_failed' || treeData.requiresReconnect) {
          // Show Windows notification
          if ('Notification' in window && Notification.permission === 'granted') {
            new Notification('OneDrive Authentication Failed', {
              body: 'Your OneDrive authentication has expired. Please reconnect OneDrive from your profile.',
              icon: '/favicon.ico',
              requireInteraction: true
            });
          } else if ('Notification' in window && Notification.permission !== 'denied') {
            // Request permission and then show notification
            Notification.requestPermission().then(permission => {
              if (permission === 'granted') {
                new Notification('OneDrive Authentication Failed', {
                  body: 'Your OneDrive authentication has expired. Please reconnect OneDrive from your profile.',
                  icon: '/favicon.ico',
                  requireInteraction: true
                });
              }
            });
          }
          
          // Show alert as fallback
          alert('OneDrive Authentication Failed!\n\nYour OneDrive authentication has expired. Please reconnect OneDrive from your profile.');
          
          // Redirect to profile page after 3 seconds
          setTimeout(() => {
            window.location.href = '/profile';
          }, 3000);
          
          setDriveTree([]);
        } else {
          setDriveTree(treeData.tree || []);
        }
      }

      const selectionResponse = await fetch(`${API_BASE_URL}/onedrive/synced-selection`, { credentials: 'include' });
      if (!selectionResponse.ok) {
        console.error('Failed to fetch synced selection:', selectionResponse.status, selectionResponse.statusText);
        const errorData = await selectionResponse.json().catch(() => null);
        
        // Check if authentication failed
        if (selectionResponse.status === 401 || (errorData && (errorData.error === 'authentication_failed' || errorData.requiresReconnect))) {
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
        setSelectedFileIds(new Set());
      } else {
        const selectionData = await selectionResponse.json();
        console.log('Selection data:', selectionData);
        setSelectedFileIds(new Set(selectionData.synced_file_ids || []));
      }
    } catch (error) {
      console.error("Failed to fetch data:", error);
      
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
      
      setDriveTree([]);
      setSelectedFileIds(new Set());
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const getDescendantFiles = (itemId) => {
    const descendants = [];
    const item = itemMap.get(itemId);
    const traverse = (node) => {
      if (!node.mimeType || !node.mimeType.includes('folder')) {
        descendants.push(node.id);
      }
      if (node.children) {
        node.children.forEach(traverse);
      }
    };
    if (item) traverse(item);
    return descendants;
  };

  const handleSelectionChange = (item, isChecked) => {
    const newSelection = new Set(selectedFileIds);
    const descendantFiles = getDescendantFiles(item.id);

    if (isChecked) {
      descendantFiles.forEach(id => newSelection.add(id));
      if (!item.mimeType || !item.mimeType.includes('folder')) newSelection.add(item.id);
    } else {
      descendantFiles.forEach(id => newSelection.delete(id));
      if (!item.mimeType || !item.mimeType.includes('folder')) newSelection.delete(item.id);
    }
    setSelectedFileIds(newSelection);
  };
  
  const getNodeSelectionState = (item) => {
    if (!item.mimeType || !item.mimeType.includes('folder')) {
      return { isChecked: selectedFileIds.has(item.id), isIndeterminate: false };
    }
    const descendantFiles = getDescendantFiles(item.id);
    if (descendantFiles.length === 0) {
      return { isChecked: false, isIndeterminate: false };
    }
    const selectedCount = descendantFiles.filter(id => selectedFileIds.has(id)).length;
    return {
      isChecked: selectedCount === descendantFiles.length,
      isIndeterminate: selectedCount > 0 && selectedCount < descendantFiles.length
    };
  };

  const handleSync = async () => {
    try {
      // Create mapping of selected file IDs to names
      const selectedNamesMap = {};
      selectedFileIds.forEach(id => {
        if (itemMap.has(id)) {
          selectedNamesMap[id] = itemMap.get(id).name;
        }
      });
      
      const response = await fetch(`${API_BASE_URL}/onedrive/update-selection`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          selected_ids: Array.from(selectedFileIds),
          selected_names: selectedNamesMap,
        }),
        credentials: 'include'
      });
      
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      
      const data = await response.json();
      console.log('Sync response:', data);
 
      if (data.total_tasks > 0) {
        setActiveTaskCount(data.total_tasks);
        setIsSyncing(true);
        console.log('Sync started with task ID:', data.task_id);
      } else {
        alert("Your file selection is already up to date.");
      }
 
    } catch (error) {
      console.error("Failed to start sync:", error);
      alert("An error occurred while starting the sync process: " + error.message);
    }
  };

  const handleSelectAll = () => {
    const allFileIds = Array.from(itemMap.values())
      .filter(item => !item.mimeType || !item.mimeType.includes('folder'))
      .map(item => item.id);
    const areAllSelected = allFileIds.length > 0 && allFileIds.every(id => selectedFileIds.has(id));
    setSelectedFileIds(areAllSelected ? new Set() : new Set(allFileIds));
  };
  
  const filteredDriveTree = useMemo(() => {
    if (!searchTerm.trim()) return driveTree;
    
    const filterTree = (nodes) => {
      return nodes.reduce((acc, node) => {
        const nodeMatches = node.name.toLowerCase().includes(searchTerm.toLowerCase());
        const filteredChildren = node.children ? filterTree(node.children) : [];
        
        if (nodeMatches || filteredChildren.length > 0) {
          acc.push({
            ...node,
            children: filteredChildren
          });
        }
        return acc;
      }, []);
    };
    
    return filterTree(driveTree);
  }, [driveTree, searchTerm]);

  return (
    <div className="file-selection-container">
      <div className="file-selection-header">
        <h2>OneDrive Management</h2>
      </div>
      
      <div className="file-search-container">
        <span className="file-search-icon">🔍</span>
        <input
          type="text"
          placeholder="Search your OneDrive..."
          className="file-search-input"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
        />
      </div>
      
      <div className="file-selection-actions">
        <button className="button-select-all" onClick={handleSelectAll} disabled={isLoading}>
          Select/Deselect All
        </button>
        <button className="button-sync-selection" onClick={handleSync} disabled={isLoading}>
          Sync Selections
        </button>
        <button className="button-refresh" onClick={fetchData} disabled={isLoading} title="Refresh OneDrive List">
          Refresh List
        </button>
      </div>
      
      <div className="file-list-container">
        {isLoading ? (
          <div className="file-loading">
            <div className="file-loading-spinner"></div>
            <p>Loading your OneDrive structure... (This may take a moment)</p>
          </div>
        ) : filteredDriveTree.length === 0 ? (
          <div className="file-empty-state">
            <div className="file-empty-icon">📁</div>
            <p>No files found. Try refreshing or adjusting your search.</p>
          </div>
        ) : (
          <div className="file-tree">
            {filteredDriveTree.map(item => (
              <OneDriveSelectionFileNode
                key={item.id}
                item={item}
                selectionState={getNodeSelectionState(item)}
                onSelectionChange={handleSelectionChange}
                getNodeSelectionState={getNodeSelectionState}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
// --- CHANGE START ---
// REPLACE the entire content of this file with the code below.

import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { API_BASE_URL } from './config/api';
import SelectionFileNode from './SelectionFileNode';
import './FileSelection.css';

export default function FileSelection({ currentUser, setIsSyncing, setActiveTaskCount }) {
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
      const treeResponse = await fetch(`${API_BASE_URL}/drive/full-tree`, { credentials: 'include' });
      if (!treeResponse.ok) {
        console.error('Failed to fetch drive tree:', treeResponse.status, treeResponse.statusText);
        const errorData = await treeResponse.json().catch(() => null);
        console.error('Error details:', errorData);
        setDriveTree([]);
      } else {
        const treeData = await treeResponse.json();
        console.log('Drive tree data:', treeData);
        setDriveTree(treeData.tree || []);
      }

      const selectionResponse = await fetch(`${API_BASE_URL}/drive/synced-selection`, { credentials: 'include' });
      if (!selectionResponse.ok) {
        console.error('Failed to fetch synced selection:', selectionResponse.status, selectionResponse.statusText);
        setSelectedFileIds(new Set());
      } else {
        const selectionData = await selectionResponse.json();
        console.log('Selection data:', selectionData);
        setSelectedFileIds(new Set(selectionData.synced_file_ids || []));
      }
    } catch (error) {
      console.error("Failed to fetch data:", error);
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
      if (!node.mimeType.includes('folder')) {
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
      if (!item.mimeType.includes('folder')) newSelection.add(item.id);
    } else {
      descendantFiles.forEach(id => newSelection.delete(id));
      if (!item.mimeType.includes('folder')) newSelection.delete(item.id);
    }
    setSelectedFileIds(newSelection);
  };
  
  const getNodeSelectionState = (item) => {
    if (!item.mimeType.includes('folder')) {
      return { isChecked: selectedFileIds.has(item.id), isIndeterminate: false };
    }
    const descendantFiles = getDescendantFiles(item.id);
    if (descendantFiles.length === 0) {
      return { isChecked: false, isIndeterminate: false };
    }
    const selectedCount = descendantFiles.filter(id => selectedFileIds.has(id)).length;
    return {
      isChecked: selectedCount === descendantFiles.length,
      isIndeterminate: selectedCount > 0 && selectedCount < descendantFiles.length,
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
         
         const response = await fetch(`${API_BASE_URL}/drive/update-selection`, {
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
      .filter(item => !item.mimeType.includes('folder'))
      .map(item => item.id);
    const areAllSelected = allFileIds.length > 0 && allFileIds.every(id => selectedFileIds.has(id));
    setSelectedFileIds(areAllSelected ? new Set() : new Set(allFileIds));
  };
  
  const filteredDriveTree = useMemo(() => {
    if (!searchTerm) return driveTree;
    const lowerCaseSearchTerm = searchTerm.toLowerCase();
    const filterNodes = (nodes) => {
      const results = [];
      for (const node of nodes) {
        const filteredChildren = Array.isArray(node.children) ? filterNodes(node.children) : [];
        if (node.name.toLowerCase().includes(lowerCaseSearchTerm) || filteredChildren.length > 0) {
          results.push({ ...node, children: filteredChildren });
        }
      }
      return results;
    };
    return filterNodes(driveTree);
  }, [driveTree, searchTerm]);

  return (
    <div className="file-selection-container">
      <div className="file-selection-header">
        <h2>Drive Management</h2>
      </div>
      
      <div className="file-search-container">
        <span className="file-search-icon">🔍</span>
        <input
          type="text"
          placeholder="Search your drive..."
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
        <button className="button-refresh" onClick={fetchData} disabled={isLoading} title="Refresh Drive List">
          Refresh List
        </button>
      </div>
      
      
      <div className="file-list-container">
        {isLoading ? (
          <div className="file-loading">
            <div className="file-loading-spinner"></div>
            <p>Loading your full Drive structure... (This may take a moment)</p>
          </div>
        ) : filteredDriveTree.length === 0 ? (
          <div className="file-empty-state">
            <div className="file-empty-icon">📁</div>
            <p>No files found. Try refreshing or adjusting your search.</p>
          </div>
        ) : (
          <div className="file-tree">
            {filteredDriveTree.map(item => (
              <SelectionFileNode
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
// --- CHANGE END ---
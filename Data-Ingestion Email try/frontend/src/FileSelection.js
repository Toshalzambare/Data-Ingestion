// --- CHANGE START ---

import React, { useState, useEffect, useCallback, useMemo } from 'react';
import SelectionFileNode from './SelectionFileNode';

export default function FileSelection({ currentUser, setIsSyncing }) {
  const [driveTree, setDriveTree] = useState([]);
  const [selectedFileIds, setSelectedFileIds] = useState(new Set());
  const [isLoading, setIsLoading] = useState(true);
  
  // New state to track the loading and expanded/collapsed state of folders
  const [loadingNodes, setLoadingNodes] = useState({});
  const [openNodes, setOpenNodes] = useState({});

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
      // Fetch ONLY the root contents from our new endpoint
      const treeResponse = await fetch(`http://localhost:8000/drive/folder/root`, { credentials: 'include' });
      const treeData = await treeResponse.json();
      
      // Initialize each node with properties needed for lazy loading
      const initialTree = (treeData.items || []).map(item => ({
        ...item,
        // Folders have an empty children array to be populated later; files have null
        children: item.mimeType.includes('folder') ? [] : null,
        // Mark that this node's children have not been loaded yet
        is_loaded: false 
      }));
      setDriveTree(initialTree);

      const selectionResponse = await fetch(`http://localhost:8000/drive/synced-selection`, { credentials: 'include' });
      const selectionData = await selectionResponse.json();
      setSelectedFileIds(new Set(selectionData.synced_file_ids || []));
    } catch (error) {
      console.error("Failed to fetch initial data:", error);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // This new function handles expanding/collapsing a node and fetching its children
  const handleToggleNode = async (nodeId) => {
    setOpenNodes(prev => ({ ...prev, [nodeId]: !prev[nodeId] }));

    const updateAndFetch = async (nodes) => {
      return Promise.all(nodes.map(async (node) => {
        if (node.id === nodeId) {
          if (!node.is_loaded) { // Fetch children only if they haven't been loaded
            setLoadingNodes(prev => ({ ...prev, [nodeId]: true }));
            try {
              const response = await fetch(`http://localhost:8000/drive/folder/${nodeId}`, { credentials: 'include' });
              const data = await response.json();
              const children = (data.items || []).map(child => ({
                ...child,
                children: child.mimeType.includes('folder') ? [] : null,
                is_loaded: false,
              }));
              return { ...node, children, is_loaded: true }; // Return a new node with fetched children
            } catch (error) {
              console.error(`Failed to fetch children for ${nodeId}:`, error);
              return { ...node, is_loaded: true }; // Mark as loaded to prevent re-fetch on error
            } finally {
              setLoadingNodes(prev => ({ ...prev, [nodeId]: false }));
            }
          }
          return node;
        }
        if (node.children) {
          // If not the target, recursively update its children
          const updatedChildren = await updateAndFetch(node.children);
          return { ...node, children: updatedChildren };
        }
        return node;
      }));
    };

    const newTree = await updateAndFetch(driveTree);
    setDriveTree(newTree);
  };

  const getDescendantFiles = (itemId) => {
    const descendants = [];
    const item = itemMap.get(itemId);
    const traverse = (node) => {
      if (node.children === null) { // It's a file if children is null
        descendants.push(node.id);
      }
      if (node.children) {
        node.children.forEach(traverse);
      }
    };
    if (item) traverse(item);
    return descendants;
  };

  const handleSelectionChange = (item, isChecked, isQuery = false) => {
    const newSelection = new Set(selectedFileIds);
    const descendantFiles = getDescendantFiles(item.id);

    if (isQuery) {
      if (descendantFiles.length === 0 && item.children !== null) { // An empty or unloaded folder
         return { isChecked: false, isIndeterminate: false };
      }
      const selectedCount = descendantFiles.filter(id => newSelection.has(id)).length;
      return {
        isChecked: selectedCount === descendantFiles.length && descendantFiles.length > 0,
        isIndeterminate: selectedCount > 0 && selectedCount < descendantFiles.length,
      };
    }
    
    if (isChecked) {
      descendantFiles.forEach(id => newSelection.add(id));
      if (item.children === null) newSelection.add(item.id);
    } else {
      descendantFiles.forEach(id => newSelection.delete(id));
      if (item.children === null) newSelection.delete(item.id);
    }
    setSelectedFileIds(newSelection);
  };

  const handleSync = async () => {
    setIsSyncing(true);
    const selectedNamesMap = {};
    selectedFileIds.forEach(id => {
      if (itemMap.has(id)) {
        selectedNamesMap[id] = itemMap.get(id).name;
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
    } catch (error) {
      console.error("Failed to start sync:", error);
      setIsSyncing(false);
    }
  };

  return (
    <div>
      <div className="file-selection-header">
        <p>Select the files and folders you want to include in your knowledge hub.</p>
        <div className="header-actions">
          <button className="button-primary" onClick={handleSync} disabled={isLoading}>
            Sync Selections
          </button>
          <button className="button-secondary" onClick={fetchData} disabled={isLoading} title="Refresh Drive List">
            🔄 Refresh List
          </button>
          </div>
      </div>
      <div className="file-list-container">
        {isLoading ? (
          <p>Loading your Google Drive files...</p>
        ) : (
          driveTree.map(item => (
            <SelectionFileNode
              key={item.id}
              item={item}
              selectionState={handleSelectionChange(item, null, true)}
              onSelectionChange={handleSelectionChange}
              onToggle={handleToggleNode}
              openNodes={openNodes}
              loadingNodes={loadingNodes}
            />
          ))
        )}
      </div>
    </div>
  );
}

// --- CHANGE END ---
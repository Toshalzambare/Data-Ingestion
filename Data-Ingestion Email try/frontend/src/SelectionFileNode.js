// --- CHANGE START ---

import React, { useRef, useEffect } from 'react';

// The component now receives more props from its parent
export default function SelectionFileNode({ item, selectionState, onSelectionChange, onToggle, openNodes, loadingNodes }) {
  const checkboxRef = useRef(null);

  const isFolder = item.mimeType.includes('folder');
  const { isChecked, isIndeterminate } = selectionState;

  // The indeterminate logic remains, as it's a DOM property
  useEffect(() => {
    if (checkboxRef.current) {
      checkboxRef.current.indeterminate = isIndeterminate;
    }
  }, [isIndeterminate]);

  const isOpen = !!openNodes[item.id];
  const isLoading = !!loadingNodes[item.id];

  return (
    <div className="file-node-container">
      <div className="file-list-item">
        {isFolder && (
          // The button now calls the onToggle function from the parent
          <button className="arrow-toggle" onClick={() => onToggle(item.id)}>
            <span className={`arrow ${isOpen ? 'down' : 'right'}`}></span>
          </button>
        )}
        <input
          type="checkbox"
          ref={checkboxRef}
          id={item.id}
          checked={isChecked}
          onChange={(e) => onSelectionChange(item, e.target.checked)}
        />
        <label htmlFor={item.id}>{item.name}</label>
      </div>
      {isFolder && isOpen && (
        <div className="file-children">
          {/* Show a loading message while children are being fetched */}
          {isLoading && <div className="loading-text">Loading...</div>}
          
          {/* Recursively render child nodes */}
          {!isLoading && item.children.map(child => (
            <SelectionFileNode
              key={child.id}
              item={child}
              selectionState={onSelectionChange(child, null, true)}
              onSelectionChange={onSelectionChange}
              onToggle={onToggle}
              openNodes={openNodes}
              loadingNodes={loadingNodes}
            />
          ))}
        </div>
      )}
    </div>
  );
}

// --- CHANGE END ---
import React, { useRef, useEffect } from 'react';

export default function SelectionFileNode({ item, onSelectionChange, onToggle, openNodes, loadingNodes, selectionState, getNodeSelectionState }) {
  const checkboxRef = useRef(null);

  const isFolder = item.mimeType.includes('folder');
  
  // The component receives its state directly from the parent via the selectionState prop.
  const { isChecked, isIndeterminate } = selectionState;
  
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
          {isLoading && <div className="loading-text">Loading...</div>}
          
          {!isLoading && item.children.map(child => (
            // The recursive call is now much simpler as the parent handles all calculations
            <SelectionFileNode
              key={child.id}
              item={child}
              onSelectionChange={onSelectionChange}
              onToggle={onToggle}
              openNodes={openNodes}
              loadingNodes={loadingNodes}
              selectionState={getNodeSelectionState(child)} 
            />
          ))}
        </div>
      )}
    </div>
  );
}
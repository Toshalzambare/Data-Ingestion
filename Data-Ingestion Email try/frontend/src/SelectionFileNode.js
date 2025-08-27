// --- CHANGE START ---
// REPLACE the entire content of this file with the code below.

import React, { useState, useRef, useEffect } from 'react';

export default function SelectionFileNode({ item, selectionState, onSelectionChange, getNodeSelectionState }) {
  const [isOpen, setIsOpen] = useState(false);
  const checkboxRef = useRef(null);

  const isFolder = item.mimeType.includes('folder');
  const { isChecked, isIndeterminate } = selectionState;

  useEffect(() => {
    if (checkboxRef.current) {
      checkboxRef.current.indeterminate = isIndeterminate;
    }
  }, [isIndeterminate]);

  return (
    <div className="file-node-container">
      <div className="file-list-item">
        {isFolder && (
          <button className="arrow-toggle" onClick={() => setIsOpen(!isOpen)}>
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
          {item.children.map(child => (
            <SelectionFileNode
              key={child.id}
              item={child}
              selectionState={getNodeSelectionState(child)}
              onSelectionChange={onSelectionChange}
              getNodeSelectionState={getNodeSelectionState}
            />
          ))}
        </div>
      )}
    </div>
  );
}
// --- CHANGE END ---
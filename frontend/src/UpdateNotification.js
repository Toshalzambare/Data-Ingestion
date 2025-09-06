import React, { useState, useEffect } from 'react';
import './UpdateNotification.css';

const UpdateNotification = ({ 
  pendingUpdates, 
  isVisible, 
  onClose, 
  onViewDetails,
  autoHideDelay = 5000 
}) => {
  const [isExpanded, setIsExpanded] = useState(false);
  const [shouldAutoHide, setShouldAutoHide] = useState(true);

  useEffect(() => {
    if (isVisible && shouldAutoHide && !isExpanded) {
      const timer = setTimeout(() => {
        onClose();
      }, autoHideDelay);
      return () => clearTimeout(timer);
    }
  }, [isVisible, shouldAutoHide, isExpanded, autoHideDelay, onClose]);

  if (!isVisible || !pendingUpdates || pendingUpdates.length === 0) {
    return null;
  }

  const handleMouseEnter = () => {
    setShouldAutoHide(false);
  };

  const handleMouseLeave = () => {
    setShouldAutoHide(true);
  };

  const handleExpand = () => {
    setIsExpanded(!isExpanded);
    setShouldAutoHide(false);
  };

  const getUpdateSummary = () => {
    const added = pendingUpdates.filter(u => u.change_type === 'added').length;
    const modified = pendingUpdates.filter(u => u.change_type === 'modified').length;
    const deleted = pendingUpdates.filter(u => u.change_type === 'deleted').length;
    
    const parts = [];
    if (added > 0) parts.push(`${added} new`);
    if (modified > 0) parts.push(`${modified} modified`);
    if (deleted > 0) parts.push(`${deleted} deleted`);
    
    return parts.join(', ');
  };
  
  const getServiceNames = () => {
    const hasGoogleDrive = pendingUpdates.some(u => u.source_type === 'google_drive');
    const hasOneDrive = pendingUpdates.some(u => u.source_type === 'onedrive');
    
    if (hasGoogleDrive && hasOneDrive) {
      return 'Drive & OneDrive Updates';
    } else if (hasOneDrive) {
      return 'OneDrive Updates Available';
    } else {
      return 'Drive Updates Available';
    }
  };

  return (
    <div 
      className={`update-notification ${isExpanded ? 'expanded' : ''}`}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
    >
      <div className="notification-header">
        <div className="notification-icon">
          <span className="notification-badge">{pendingUpdates.length}</span>
          🔔
        </div>
        <div className="notification-content">
          <div className="notification-title">{getServiceNames()}</div>
          <div className="notification-summary">{getUpdateSummary()}</div>
        </div>
        <div className="notification-actions">
          <button 
            className="notification-expand-btn"
            onClick={handleExpand}
            title={isExpanded ? "Collapse" : "Expand"}
          >
            {isExpanded ? '▼' : '▲'}
          </button>
          <button 
            className="notification-close-btn"
            onClick={onClose}
            title="Close"
          >
            ×
          </button>
        </div>
      </div>
      
      {isExpanded && (
        <div className="notification-details">
          <div className="notification-updates-list">
            {pendingUpdates.slice(0, 5).map((update, index) => (
              <div key={index} className="notification-update-item">
                <span className={`update-type-indicator ${update.change_type}`}>
                  {update.change_type === 'added' ? '+' : 
                   update.change_type === 'modified' ? '~' : 
                   update.change_type === 'deleted' ? '-' : '?'}
                </span>
                <span className="update-file-name" title={update.file_name}>
                  {update.source_type === 'onedrive' ? '📁 ' : '🗂️ '}
                  {update.file_name}
                </span>
              </div>
            ))}
            {pendingUpdates.length > 5 && (
              <div className="notification-more">
                ...and {pendingUpdates.length - 5} more
              </div>
            )}
          </div>
          <button 
            className="notification-view-btn"
            onClick={onViewDetails}
          >
            View All Updates
          </button>
        </div>
      )}
    </div>
  );
};

export default UpdateNotification;
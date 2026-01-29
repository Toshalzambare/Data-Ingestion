// In frontend/src/EmailNode.js

import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from './config/api';

export default function EmailNode({ email, isSynced, setIsSyncing, onActionComplete }) {
  
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [localSyncState, setLocalSyncState] = useState(isSynced);

  // Update local state when prop changes
  useEffect(() => {
    setLocalSyncState(isSynced);
  }, [isSynced]);

  const handleIngest = async (e) => {
    e.stopPropagation();
    setIsSubmitting(true);
    setIsSyncing(true); // Activate global progress bar
    try {
      const response = await fetch(`${API_BASE_URL}/emails/${email.id}/ingest`, {
        method: 'POST',
        credentials: 'include'
      });
      if (response.ok) {
        // Update local state immediately for better UX
        setLocalSyncState(true);
        // Wait a bit for backend to process, then refresh
        setTimeout(() => {
          onActionComplete();
        }, 1000);
      } else {
        alert('Failed to start ingestion for this email.');
        setIsSyncing(false);
      }
      // The SSE stream in App.js will handle progress and completion
    } catch (error) {
      console.error("Ingest failed:", error);
      alert("Failed to start ingestion for the email.");
      setIsSyncing(false);
    } finally {
        setIsSubmitting(false); 
      }
  };

  const handleDeSync = async (e) => {
    e.stopPropagation();
    if (!window.confirm(`Are you sure you want to de-sync this email? This will also remove its attachments.`)) return;
    setIsSubmitting(true);
    try {
      const response = await fetch(`${API_BASE_URL}/emails/${email.id}`, {
        method: 'DELETE',
        credentials: 'include'
      });
      if (response.ok) {
        setLocalSyncState(false);
        // Refresh the list to get updated state
        onActionComplete();
      } else {
        throw new Error("Failed to de-sync email.");
      }
    } catch (error) {
      console.error("De-sync failed:", error);
      alert(error.message);
    } finally {
        setIsSubmitting(false);
      }
  };

  // Basic parsing for the 'From' header
  const getSenderName = (fromHeader) => {
    if (!fromHeader) return 'Unknown Sender';
    const match = fromHeader.match(/(.*)<.*>/);
    return match ? match[1].trim().replace(/"/g, '') : fromHeader;
  };

  const getSenderEmail = (fromHeader) => {
    if (!fromHeader) return '';
    const match = fromHeader.match(/<(.*)>/);
    return match ? match[1] : fromHeader;
  };

  const getInitials = (name) => {
    return name
      .split(' ')
      .map(word => word[0])
      .join('')
      .toUpperCase()
      .slice(0, 2);
  };

  const formatDate = (dateString) => {
    if (!dateString) return '';
    const date = new Date(dateString);
    const now = new Date();
    const diffTime = Math.abs(now - date);
    const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
    
    if (diffDays === 0) {
      return date.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
    } else if (diffDays === 1) {
      return 'Yesterday';
    } else if (diffDays < 7) {
      return date.toLocaleDateString('en-US', { weekday: 'short' });
    } else {
      return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
    }
  };

  const senderName = getSenderName(email.from);
  const senderEmail = getSenderEmail(email.from);
  
  return (
    <div className="email-card">
      <div className="email-card-header">
        <div className="email-sender">
          <div className="email-avatar">
            {getInitials(senderName)}
          </div>
          <div className="email-sender-info">
            <div className="email-sender-name">{senderName}</div>
            <div className="email-sender-address">{senderEmail}</div>
          </div>
        </div>
        <div className="email-date">
          {formatDate(email.date)}
        </div>
      </div>
      
      <div className="email-subject">
        {email.subject || '(No Subject)'}
        {email.labelIds && email.labelIds.includes('IMPORTANT') && (
          <span className="email-label">Important</span>
        )}
      </div>
      
      <div className="email-snippet">
        {email.snippet || 'No preview available'}
      </div>
      
      <div className="email-footer">
        <div className="email-tags">
          {email.labelIds && email.labelIds.map(label => (
            <span key={label} className="email-tag">
              {label.replace('CATEGORY_', '').toLowerCase()}
            </span>
          )).slice(0, 3)}
        </div>
        <div className="email-actions">
          {localSyncState ? (
            <button 
              onClick={handleDeSync} 
              className="email-action-btn synced" 
              title="De-sync this email" 
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Processing...' : 'De-sync'}
            </button>
          ) : (
            <button 
              onClick={handleIngest} 
              className="email-action-btn sync" 
              title="Sync this email" 
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Syncing...' : 'Sync'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
// In frontend/src/EmailNode.js

import React, { useState } from 'react';

export default function EmailNode({ email, isSynced, setIsSyncing, onActionComplete }) {
  
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleIngest = async (e) => {
    e.stopPropagation();
    setIsSubmitting(true);
    setIsSyncing(true); // Activate global progress bar
    try {
      const response = await fetch(`http://localhost:8000/emails/${email.id}/ingest`, {
        method: 'POST',
        credentials: 'include'
      });
      if (!response.ok) {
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
      const response = await fetch(`http://localhost:8000/emails/${email.id}`, {
        method: 'DELETE',
        credentials: 'include'
      });
      if (!response.ok) {
        throw new Error("Failed to de-sync email.");
      }
      alert('Email de-synced successfully.');
      onActionComplete(); // Refresh the list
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
  
  return (
    <div className={`email-node-item ${isSynced ? 'synced' : 'not-synced'}`}>
        <div className="email-details">
            <span className="email-sender">{getSenderName(email.from)}</span>
            <span className="email-subject">{email.subject}</span>
            <span className="email-snippet">{email.snippet}</span>
        </div>
        <div className="email-item-actions">
            {isSynced ? (
          <button onClick={handleDeSync} className="action-button desync" title="De-sync this email" disabled={isSubmitting}>-</button>
        ) : (
          <button onClick={handleIngest} className="action-button ingest" title="Ingest this email" disabled={isSubmitting}>+</button>
        )}
        </div>
    </div>
  );
}
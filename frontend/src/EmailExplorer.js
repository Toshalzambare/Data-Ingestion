// In frontend/src/EmailExplorer.js

import React, { useState, useEffect, useCallback, useMemo } from 'react'; // <-- ADD useMemo
import { API_BASE_URL } from './config/api';
import EmailThreadNode from './EmailThreadNode';

export default function EmailExplorer({ currentUser, setIsSyncing, refreshTrigger }) {
  const [emails, setEmails] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [category, setCategory] = useState('INBOX');
  const [syncedIds, setSyncedIds] = useState(new Set());
  const [currentPageToken, setCurrentPageToken] = useState(null);
  const [nextPageToken, setNextPageToken] = useState(null);
  const [pageHistory, setPageHistory] = useState([]);
  const [searchTerm, setSearchTerm] = useState('');


  const handleNextPage = () => {
    setPageHistory([...pageHistory, currentPageToken]);
    fetchEmails(nextPageToken);
  };

  const handlePrevPage = () => {
    const newHistory = [...pageHistory];
    const prevToken = newHistory.pop();
    setPageHistory(newHistory);
    fetchEmails(prevToken);
  };

  const handleSyncAll = async () => {
    setIsSyncing(true);
    try {
        await fetch(`${API_BASE_URL}/emails/sync-all`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ category: category }),
            credentials: 'include'
        });
        // The SSE stream will show the progress
    } catch (error) {
        console.error("Failed to start sync all:", error);
        alert("Failed to start bulk sync.");
        setIsSyncing(false);
    }
};

const handleDeSyncAll = async () => {
    if (!window.confirm("Are you sure you want to de-sync ALL emails and their attachments? This action cannot be undone.")) {
        return;
    }
    setIsSyncing(true);
    try {
        await fetch(`${API_BASE_URL}/emails/desync-all`, {
            method: 'POST',
            credentials: 'include'
        });
        // The SSE stream will show the progress
    } catch (error) {
        console.error("Failed to start de-sync all:", error);
        alert("Failed to start bulk de-sync.");
        setIsSyncing(false);
    }
};


const fetchEmails = useCallback(async (token = null) => { // FIX #1: Accepts a token for pagination
  if (!currentUser) return;
  setIsLoading(true);
  setSyncedIds(new Set());
  setCurrentPageToken(token);
  
  const url = `${API_BASE_URL}/emails/list/${category}${token ? `?page_token=${token}` : ''}`; // FIX #2: URL is now dynamic

  try {
    const response = await fetch(url, { credentials: 'include' });
    const data = await response.json();
    const fetchedEmails = data.emails || []; // FIX #3: 'fetchedEmails' is declared here so it's available below
    setEmails(fetchedEmails);
    setNextPageToken(data.nextPageToken || null); 

    // This part will now work correctly without a ReferenceError
    if (fetchedEmails.length > 0) {
      const emailIds = fetchedEmails.map(e => e.id);
      const statusResponse = await fetch(`${API_BASE_URL}/emails/status`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email_ids: emailIds }),
          credentials: 'include'
      });
      const statusData = await statusResponse.json();
      setSyncedIds(new Set(statusData.synced_ids || []));
    }
  } catch (error) {
    console.error("Error fetching emails:", error);
    setEmails([]);
  } finally {
    setIsLoading(false);
  }
}, [currentUser, category]);

useEffect(() => {
  // This effect now correctly resets everything when the category changes
  setPageHistory([]);
  setCurrentPageToken(null);
  setNextPageToken(null);
  fetchEmails(null);
}, [fetchEmails, refreshTrigger]);

  const categories = ['INBOX', 'SENT', 'STARRED', 'SPAM'];

  const emailThreads = useMemo(() => {
    if (!emails || emails.length === 0) return [];
    
    // Filter emails based on search term
    const filteredEmails = searchTerm
      ? emails.filter(email => 
          email.subject?.toLowerCase().includes(searchTerm.toLowerCase()) ||
          email.from?.toLowerCase().includes(searchTerm.toLowerCase()) ||
          email.snippet?.toLowerCase().includes(searchTerm.toLowerCase())
        )
      : emails;
    
    const threads = filteredEmails.reduce((acc, email) => {
      const threadId = email.threadId;
      if (!acc[threadId]) {
        acc[threadId] = [];
      }
      acc[threadId].push(email);
      return acc;
    }, {});
    
    // Return an array of threads (which are arrays of emails)
    return Object.values(threads);
  }, [emails, searchTerm]);

  const isSyncedMap = useMemo(() => new Map(emails.map(e => [e.id, syncedIds.has(e.id)])), [emails, syncedIds]);

  return (
    <div className="email-explorer">
      <div className="email-header">
        <h2>Email Explorer</h2>
        <div className="email-controls">
            <button className="button-secondary" onClick={handleSyncAll} disabled={isLoading}>Sync All in '{category}'</button>
            <button className="button-delete" onClick={handleDeSyncAll} disabled={isLoading}>De-sync All Emails</button>
        </div>
      </div>
      
      {/* Email Search Bar */}
      <div className="email-search">
        <span className="email-search-icon">🔍</span>
        <input
          type="text"
          className="email-search-input"
          placeholder="Search emails by subject, sender, or content..."
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
        />
      </div>
      
      <div className="email-category-filters">
        {categories.map(cat => (
          <button 
            key={cat} 
            className={`tab-button ${category === cat ? 'active' : ''}`}
            onClick={() => setCategory(cat)}
          >
            {cat}
          </button>
        ))}
      </div>
      <div className="email-list-container">
        {isLoading ? (
          <div className="email-loading">
            <div className="email-loading-spinner"></div>
            <p>Loading emails...</p>
            <div className="email-loading-skeleton">
              <div className="loading-skeleton-item"></div>
              <div className="loading-skeleton-item"></div>
              <div className="loading-skeleton-item"></div>
              <div className="loading-skeleton-item"></div>
              <div className="loading-skeleton-item"></div>
            </div>
          </div>
        ) : (
          emailThreads.map(thread => ( 
            <EmailThreadNode
              key={thread[0].threadId}
              thread={thread}
              isSyncedMap={isSyncedMap}
              setIsSyncing={setIsSyncing}
              onActionComplete={fetchEmails}
            />
          ))
        )}
        {!isLoading && emails.length === 0 && <p>No emails found in this category.</p>}
      </div>
      <div className="pagination-controls">
        <button onClick={handlePrevPage} disabled={pageHistory.length === 0 || isLoading}>
          &larr; Previous
        </button>
        <button onClick={handleNextPage} disabled={!nextPageToken || isLoading}>
          Next &rarr;
        </button>
      </div>
    </div>
  );
}
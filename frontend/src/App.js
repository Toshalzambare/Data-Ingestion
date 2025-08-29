import React, { useState, useEffect, useRef, useCallback  } from 'react';
import './App.css';
import './UpdateNotification.css';
import FocusTray from './FocusTray';
import ExplorerView from './ExplorerView';
import EmailExplorer from './EmailExplorer';
import ConnectionsDashboard from './ConnectionsDashboard';
import { fetchEventSource } from '@microsoft/fetch-event-source';
import DriveManagement from './DriveManagement';
function App() {
  // --- Global State ---
  const [messages, setMessages] = useState(() => {
    const saved = localStorage.getItem('chatHistory');
    try {
      // Safely parse the saved chat history, falling back to default if it's invalid
      return saved ? JSON.parse(saved) : [{ text: "Hello! Please sign in to begin.", sender: 'bot' }];
    } catch (e) {
      console.error("Could not parse chat history from localStorage", e);
      return [{ text: "Hello! Please sign in to begin.", sender: 'bot' }];
    }
  });
  const [citations, setCitations] = useState([]);
  const [input, setInput] = useState('');
  const [currentUser, setCurrentUser] = useState(null);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [progressMessage, setProgressMessage] = useState('');
  const [activeView, setActiveView] = useState('chat');
  const [refreshTrigger, setRefreshTrigger] = useState(false);
  // eslint-disable-next-line no-unused-vars
  const [activeTaskId, setActiveTaskId] = useState(null);
  // eslint-disable-next-line no-unused-vars
  const [activeTaskCount, setActiveTaskCount] = useState(0);
   // eslint-disable-next-line no-unused-vars
  const [completedTaskCount, setCompletedTaskCount] = useState(0);
  const [activeFiles, setActiveFiles] = useState([]);
  const [isFocusMode, setIsFocusMode] = useState(false);
  const [initialDriveTab, setInitialDriveTab] = useState('selection');
  const [pendingUpdateCount, setPendingUpdateCount] = useState(0);
  const [showUpdateNotification, setShowUpdateNotification] = useState(false);
  const [notificationDismissed, setNotificationDismissed] = useState(false);
  const notificationTimeoutRef = useRef(null);

  const messagesEndRef = useRef(null);

  // --- Global Handlers & Functions ---
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  const addFileToFocus = (file) => {
    // Avoid adding duplicate files
    if (!activeFiles.some(f => (f.google_file_id || f.fileName) === (file.google_file_id || file.fileName))) {
      setActiveFiles(prev => [...prev, file]);
    }
  };

  const removeFileFromFocus = (file) => {
    setActiveFiles(prev => prev.filter(f => (f.google_file_id || f.fileName) !== (file.google_file_id || file.fileName)));
  };

  const toggleFocusMode = () => {
    setIsFocusMode(prev => !prev);
    // Clear the chat for a clean slate when entering or exiting focus mode
    setMessages([{ text: `Focus mode ${!isFocusMode ? 'activated' : 'deactivated'}.`, sender: 'bot' }]);
  };
  
  const handleStopSync = async () => {
    try {
      // This function can only be called when isSyncing is already true,
      // so we don't need to set it again.
      await fetch('http://localhost:8000/sync/stop', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_id: activeTaskId }),
        credentials: 'include'
      });
      setActiveTaskId(null);
      // We intentionally DO NOT call setIsSyncing(false) here.
      // We will let the background task send its final "cancelled" message,
      // and our existing SSE listener will correctly close the progress bar.
      // This prevents the UI from closing the bar before the backend has confirmed the cancellation.
    } catch (error) {
      console.error("Failed to send stop sync request:", error);
      // If the API call itself fails, then we should hide the bar.
      setIsSyncing(false);
    }
  };


  const handleSend = async (query) => {
    // If a query is passed as an argument, use it. Otherwise, use the text from the input box.
    const searchQuery = query || input;
    if (!searchQuery.trim()) return;

    const userMessage = { text: searchQuery, sender: 'user' };
    const history = messages.slice(-4);
    
    setMessages(prev => [...prev, userMessage]);
    setInput(''); // Always clear the input box

    try {
      const response = await fetch('http://localhost:8000/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          question: searchQuery, // Use the versatile searchQuery variable
          chat_history: history,
          active_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : [] 
        }),
        credentials: 'include'
      });

      if (!response.ok) throw new Error('Network response was not ok');
      const data = await response.json();
      
      const botMessage = { text: data.answer, sender: 'bot' };
      setMessages(prev => [...prev, botMessage]);

      if (data.results && data.results.length > 0) {
        // ... (This citation processing logic is the same as in your file)
        const groupedCitations = data.results.reduce((acc, doc) => {
          const fileName = doc.metadata.file_name;
          if (!acc[fileName]) {
            acc[fileName] = { fileName: doc.metadata.file_name, sourceUrl: doc.metadata.source, chunks: [] };
          }
          acc[fileName].chunks.push(doc);
          return acc;
        }, {});
        setCitations(Object.values(groupedCitations));
      } else {
        setCitations([]);
      }
    } catch (error) {
      console.error('Error fetching data:', error);
      const errorMessage = { text: "Sorry, I encountered an error.", sender: 'bot' };
      setMessages(prev => [...prev, errorMessage]);
    }
  };

  const handleTagSearch = (tagName) => {
    // Switch the view back to the chat interface
    setActiveView('chat');
    // Immediately trigger a search for the tag that was clicked
    handleSend(tagName);
  };


  const handleRedirectToUpdates = () => {
    setInitialDriveTab('updates'); // Tell the component to open the 'updates' tab
    setActiveView('drive_management');
    setPendingUpdateCount(0);
    setShowUpdateNotification(false);
    setNotificationDismissed(false);
  };
  
  const handleDismissNotification = () => {
    setShowUpdateNotification(false);
    setNotificationDismissed(true);
    // Reset dismissed state after 5 minutes
    setTimeout(() => {
      setNotificationDismissed(false);
    }, 300000);
  };

  // Add this handler function inside your App component

  const handleDeleteFromCitation = async (citation) => {
    if (!window.confirm(`Are you sure you want to delete ${citation.fileName}?`)) return;
    
    try {
      let response;
      // If it has a google_file_id, it's a Drive file
      if (citation.google_file_id) {
        response = await fetch(`http://localhost:8000/drive/files/${citation.google_file_id}`, { 
          method: 'DELETE', 
          credentials: 'include' 
        });
      } else { // Otherwise, it's a manual upload
        response = await fetch('http://localhost:8000/delete', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ filename: citation.fileName }),
          credentials: 'include'
        });
      }

      if (!response.ok) {
        throw new Error("Failed to delete the file.");
      }

      // Trigger a global refresh and clear citations
      setRefreshTrigger(prev => !prev);
      setCitations([]);
      alert(`${citation.fileName} deleted successfully.`);

    } catch (error) {
      console.error('Error deleting file from citation:', error);
      alert('Error deleting file.');
    }
  };
  
  const handleClearChat = () => {
    setMessages([{ text: "Chat history cleared. Ask me a new question!", sender: 'bot' }]);
  };
  
  const handleClearCitations = () => { setCitations([]); };

  const handleSignOut = async () => {
    try {
      await fetch('http://localhost:8000/logout', { method: 'POST', credentials: 'include' });
      setCurrentUser(null);
      setIsProfileOpen(false);
      setMessages([{ text: "You have been signed out.", sender: 'bot' }]);
      setActiveView('chat');
    } catch (error) { console.error("Error signing out:", error); }
  };

  const checkCurrentUser = useCallback(async () => {
    try {
      const response = await fetch('http://localhost:8000/users/me', { credentials: 'include' });
      if (response.ok) {
        const userData = await response.json();
        if (!userData.error) {
          setCurrentUser(userData);
          if (!userData.is_initial_sync_complete) {
            setActiveView('connections');
          }
          // Don't automatically set syncing to true 
        }
      }
    } catch (error) {
      console.error("Error checking user status:", error);
    }
  }, []);
  
  // --- Global Effects ---
  useEffect(scrollToBottom, [messages]);
  
  useEffect(() => {
    checkCurrentUser();
  }, [checkCurrentUser]);


  useEffect(() => {
    // This effect redirects new users to the Drive Management screen for their initial setup.
    if (currentUser && !currentUser.is_initial_sync_complete) {
      setActiveView('drive_management');
    }
  }, [currentUser]);
  
  useEffect(() => {
    if (!currentUser) return;

    const checkForUpdates = async () => {
      try {
        const response = await fetch('http://localhost:8000/drive/pending-updates-count', { credentials: 'include' });
        if (response.ok) {
          const data = await response.json();
          setPendingUpdateCount(data.count || 0);
        }
      } catch (error) {
        console.error("Failed to check for pending updates:", error);
      }
    };

    checkForUpdates(); // Check immediately on load/login
    const interval = setInterval(checkForUpdates, 120000); // And check every 2 minutes

    return () => clearInterval(interval); // Cleanup on unmount
  }, [currentUser, refreshTrigger]);



  useEffect(() => {
    if (currentUser) {  // Remove isSyncing check to always listen for progress
      const abortController = new AbortController();
      fetchEventSource('http://localhost:8000/progress/stream', {
        credentials: 'include',
        signal: abortController.signal,
        onopen(response) {
          if (response.ok) { return; } 
          else if (response.status >= 400 && response.status < 500 && response.status !== 429) {
            throw new Error("Client-side error connecting to progress stream.");
          }
        },
        onmessage(event) {
          const data = JSON.parse(event.data);
          if (data.event === "refresh_ui") {
            setRefreshTrigger(prev => !prev); // This triggers the UI refresh
          }

          if (data.event === "updates_pending") {
            setRefreshTrigger(prev => !prev);
            // Show notification popup for new updates
            if (!notificationDismissed) {
              setShowUpdateNotification(true);
              // Auto-hide after 10 seconds
              if (notificationTimeoutRef.current) {
                clearTimeout(notificationTimeoutRef.current);
              }
              notificationTimeoutRef.current = setTimeout(() => {
                setShowUpdateNotification(false);
              }, 10000);
            }
          }
          if (data.message && data.message.toLowerCase().startsWith("error:")) {
            alert(data.message);
        }
          // Only show progress bar if we're actually processing something
          if (!data.is_done && (data.progress > 0 || data.message)) {
            if (!isSyncing) setIsSyncing(true);
          }
          
          setProgress(data.progress);
          setProgressMessage(data.message);
          
          if (data.is_done) {
            // Always hide the progress bar when a task is done
            setTimeout(() => {
              setRefreshTrigger(prev => !prev);
              setIsSyncing(false);
              setActiveTaskId(null);
              setActiveTaskCount(0);
              setCompletedTaskCount(0);
            }, 1000); // Keep bar visible for 1s for the final message
          }
        },
        onerror(err) {
          setIsSyncing(false);
          abortController.abort();
          throw err;
        }
      });
      return () => {
        abortController.abort();
      };
    }
  }, [currentUser, checkCurrentUser, isSyncing]);

  useEffect(() => { localStorage.setItem('chatHistory', JSON.stringify(messages)); }, [messages]);
  useEffect(() => { const savedTheme = localStorage.getItem('theme') || 'dark'; document.body.className = savedTheme; }, []);

  return (
    <div className="App">
      <div className="panel left-panel">
        <div className="panel-header">
          <h2>Data Hub</h2>
          {currentUser && (
            <div className="profile-container">
              <button onClick={() => setIsProfileOpen(!isProfileOpen)} className="profile-button">
                <img src={currentUser.picture} alt={currentUser.name} />
              </button>
            </div>
          )}
        </div>
        
        {currentUser ? (
          <div className="navigation">
            <button className={`nav-button ${activeView === 'chat' ? 'active' : ''}`} onClick={() => setActiveView('chat')}>
              Chat
            </button>
            <button className={`nav-button ${activeView === 'connections' ? 'active' : ''}`} onClick={() => setActiveView('connections')}>
              Connections
            </button>
            <button className={`nav-button ${activeView === 'email' ? 'active' : ''}`} onClick={() => setActiveView('email')}>
              Email
            </button>
            <button 
              className={`nav-button ${activeView === 'drive_management' ? 'active' : ''}`} 
              onClick={() => {
                setInitialDriveTab('selection'); // Always default to 'selection' tab
                setActiveView('drive_management');
              }}>
              Drive Management
            </button>
            <button className={`nav-button ${activeView === 'explorer' ? 'active' : ''}`} onClick={() => setActiveView('explorer')}>
              Explorer
            </button>

          </div>
        ) : (
          <div className="login-prompt">
            <p>Please sign in to manage your data sources and start a conversation.</p>
            <a href="http://localhost:8000/login/google" style={{textDecoration: "none"}}>
              <button className="button-primary">Sign In with Google</button>
            </a>
          </div>
        )}

        {isSyncing && (
          <div className="progress-container">
            <div className="progress-header">
              <div className="progress-message">{progressMessage}</div>
              <button onClick={handleStopSync} className="button-stop-sync">Stop</button>
            </div>
            <div className="progress-bar-outer">
              <div className="progress-bar-inner" style={{ width: `${progress}%` }}>
                {progress > 5 && `${progress}%`}
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="main-content-area">
        {activeView === 'chat' && currentUser && (
          <>
            <div className={`panel middle-panel ${isFocusMode ? 'full-width' : ''}`}>
              <FocusTray
                activeFiles={activeFiles}
                onRemoveFile={removeFileFromFocus}
                onClearAll={() => setActiveFiles([])}
                isFocusMode={isFocusMode}         
                onToggleFocusMode={toggleFocusMode}
              />
              <div className="chat-window">
                <div className="messages">
                  {messages.map((msg, index) => (
                    <div key={index} className={`message ${msg.sender}`}><p>{msg.text}</p></div>
                  ))}
                  <div ref={messagesEndRef} />
                </div>
                <div className="input-area">
                  <button className="button-clear" onClick={handleClearChat} title="Clear Chat">✖</button>
                  <input type="text" value={input} onChange={(e) => setInput(e.target.value)} onKeyPress={(e) => e.key === 'Enter' && handleSend()} placeholder="Ask a question..."/>
                  <button className="button-primary" onClick={() => handleSend()}>Send</button>
                </div>
              </div>
            </div>
            {!isFocusMode && (
              <div className="panel right-panel">
                <div className="panel-header">
                  <h2>Citations</h2>
                  {citations.length > 0 && (
                    <button onClick={handleClearCitations} className="button-clear" title="Clear Citations">✖</button>
                  )}
                </div>
                <div className="citations-area">
                  {citations.map((sourceGroup, index) => (
                    <div key={index} className="source-card">
                      <div className="source-card-header"> 
                        <h4>{sourceGroup.fileName}</h4>
                        <button onClick={() => addFileToFocus(sourceGroup)} className="button-pin" title="Add to Focus Context">📌</button>
                      </div>
                      <p><strong>Location:</strong> {sourceGroup.sourceUrl}</p>
                      {sourceGroup.lastModified && (
                        <p><strong>Modified:</strong> {new Date(sourceGroup.lastModified * 1000).toLocaleString()}</p>
                      )}
                      <p><strong>Found {sourceGroup.chunks.length} relevant results in this file.</strong></p>
                      {sourceGroup.chunks.map((chunk, chunkIndex) => (
                        <div key={chunkIndex} className="citation-chunk">
                          {chunk.metadata.content_type === 'image' && (
                            <img src={chunk.metadata.source} alt={chunk.metadata.file_name} className="citation-image" />
                          )}
                          {chunk.metadata.content_type === 'video' && (
                            <p className="chunk-detail">↳ Found a matching video frame at number {chunk.metadata.frame}</p>
                          )}
                          {chunk.metadata.content_type === 'text' && (
                            <p className="chunk-detail">↳ Found text: "{chunk.page_content}"</p>
                          )}
                        </div>
                      ))}
                      <div className="button-group">
                        {sourceGroup.sourceUrl && sourceGroup.sourceUrl.startsWith('https://mail.google.com') ? (
                        <a href={sourceGroup.sourceUrl} target="_blank" rel="noopener noreferrer" className="button-secondary">Open in Gmail</a>
                        ) : (
                          <a href={sourceGroup.sourceUrl} target="_blank" rel="noopener noreferrer" className="button-secondary">Download</a>
                        )}
                        <button onClick={() => handleDeleteFromCitation(sourceGroup)} className="button-delete">Delete</button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
        {activeView === 'connections' && currentUser && (
          <ConnectionsDashboard 
            currentUser={currentUser} 
            setIsSyncing={setIsSyncing} 
            refreshTrigger={refreshTrigger}
            setActiveTaskId={setActiveTaskId}
            setActiveTaskCount={setActiveTaskCount}
          />
        )}
        {activeView === 'email' && currentUser && (
          <EmailExplorer 
          currentUser={currentUser} 
          setIsSyncing={setIsSyncing} 
          refreshTrigger={refreshTrigger}
        />
        )}
        {activeView === 'drive_management' && currentUser && (
          <DriveManagement 
          currentUser={currentUser} 
          setIsSyncing={setIsSyncing} 
          setActiveTaskCount={setActiveTaskCount}
          setCompletedTaskCount={setCompletedTaskCount}
          refreshTrigger={refreshTrigger} 
          setRefreshTrigger={setRefreshTrigger}
          initialTab={initialDriveTab} 
        />
        )}
        {activeView === 'explorer' && currentUser && (
          <ExplorerView onTagClick={handleTagSearch} />
        )}
      </div>
      
      {/* Update Notification Popup */}
      {showUpdateNotification && pendingUpdateCount > 0 && (
        <div className="update-notification-popup">
          <div className="notification-content">
            <button onClick={handleDismissNotification} className="notification-close">×</button>
            <div className="notification-text">
              <strong>Drive Updates</strong>
              <p>{pendingUpdateCount} pending file update{pendingUpdateCount > 1 ? 's' : ''} from Google Drive</p>
            </div>
            <div className="notification-actions">
              <button onClick={handleRedirectToUpdates} className="notification-btn-primary">
                Review
              </button>
              <button onClick={handleDismissNotification} className="notification-btn-secondary">
                Dismiss
              </button>
            </div>
          </div>
        </div>
      )}
      
      {isProfileOpen && currentUser && (
        <div className="profile-popup">
          <div className="popup-header">
            <img src={currentUser.picture} alt={currentUser.name} />
            <div className="popup-user-info">
              <strong>{currentUser.name}</strong>
              <span>{currentUser.email}</span>
            </div>
          </div>
          <button onClick={handleSignOut} className="button-delete">Sign Out</button>
        </div>
      )}
      {pendingUpdateCount > 0 && (
        <div className="update-notification-popup">
          <p>You have {pendingUpdateCount} pending file updates from Google Drive.</p>
          <div className="popup-actions">
            <button className="button-primary" onClick={handleRedirectToUpdates}>
              Review
            </button>
            <button className="button-secondary" onClick={() => setPendingUpdateCount(0)}>
              Dismiss
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;

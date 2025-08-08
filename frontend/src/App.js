import React, { useState, useEffect, useRef, useCallback } from 'react';
import './App.css';
import FileNode from './FileNode';
import { fetchEventSource } from '@microsoft/fetch-event-source';

function App() {
  // --- 1. STATE & REFS ---
  const [messages, setMessages] = useState(() => {
    const saved = localStorage.getItem('chatHistory');
    return saved ? JSON.parse(saved) : [{ text: "Hello! Please sign in to begin.", sender: 'bot' }];
  });
  const [citations, setCitations] = useState([]);
  const [sourceFiles, setSourceFiles] = useState([]);
  const [input, setInput] = useState('');
  const [urlInput, setUrlInput] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);
  const [currentUser, setCurrentUser] = useState(null);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [driveFiles, setDriveFiles] = useState([]);
  const [isDriveListOpen, setIsDriveListOpen] = useState(true);
  const [isSyncing, setIsSyncing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [progressMessage, setProgressMessage] = useState('');

  // --- 2. HELPER/HANDLER FUNCTIONS ---
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  const fetchSources = useCallback(async () => {
    if (!currentUser) return;
    try {
      const response = await fetch('http://localhost:8000/sources', { credentials: 'include' });
      const data = await response.json();
      setSourceFiles(data.sources || []);
    } catch (error) {
      console.error('Error fetching sources:', error);
    }
  }, [currentUser]);

  const fetchDriveTree = useCallback(async () => {
    if (!currentUser) return;
    setDriveFiles([]); 
    try {
      const response = await fetch('http://localhost:8000/drive/tree/root', { credentials: 'include' });
      if (response.ok) {
        const data = await response.json();
        const sortedFiles = (data.files || []).sort((a, b) => {
          const aIsFolder = a.mimeType.includes('folder');
          const bIsFolder = b.mimeType.includes('folder');
          if (aIsFolder && !bIsFolder) return -1;
          if (!aIsFolder && bIsFolder) return 1;
          return a.name.localeCompare(b.name);
        });
        setDriveFiles(sortedFiles);
      }
    } catch (error) {
      console.error("Error fetching drive tree:", error);
    }
  }, [currentUser]);

  const uploadFile = async (file) => {
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    try {
      setIsSyncing(true);
      setProgress(0);
      setProgressMessage(`Uploading: ${file.name}`);
      const response = await fetch('http://localhost:8000/upload', { 
        method: 'POST', body: formData, credentials: 'include' 
      });
      if (!response.ok) throw new Error('Upload failed.');
    } catch (error) {
      console.error('Error uploading file:', error);
      alert('Error uploading file. Please make sure you are signed in.');
      setIsSyncing(false);
    }
  };

  const handleUrlIngest = async () => {
    if (!urlInput.trim()) return;
    try {
      setIsSyncing(true);
      setProgress(0);
      setProgressMessage(`Ingesting URL: ${urlInput}`);
      const response = await fetch('http://localhost:8000/ingest_url', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: urlInput }), credentials: 'include'
      });
      if (!response.ok) throw new Error('URL ingest failed.');
      setUrlInput('');
    } catch (error) {
      console.error('Error ingesting URL:', error);
      alert('Error ingesting URL. Please make sure you are signed in.');
      setIsSyncing(false);
    }
  };

  const acceptedFiles = [
    ".pdf", ".docx", ".doc", ".txt", ".rtf", ".md", ".odt",
    ".xlsx", ".xls", ".csv", ".pptx", ".ppt", ".mp4", ".mov", 
    ".avi", ".mp3", ".wav", ".m4a", ".jpg", ".jpeg", ".png",
    ".html", ".css", ".js", ".py", ".java", ".c", ".cpp",
    ".json", ".xml", ".yaml", ".yml", ".sql", ".zip", ".rar", 
    ".7z", ".tar", ".gz", ".gif", ".bmp", ".webp", ".svg", 
    ".tiff", ".epub", ".ipynb"
  ].join(',');

  const handleFileUpload = (event) => { uploadFile(event.target.files[0]); };
  const handleDragOver = (event) => { event.preventDefault(); setIsDragging(true); };
  const handleClearCitations = () => { setCitations([]); };
  const handleDragLeave = (event) => { event.preventDefault(); setIsDragging(false); };
  const handleDrop = (event) => { event.preventDefault(); setIsDragging(false); uploadFile(event.dataTransfer.files[0]); };

  const handleDelete = async (fileName) => {
    if (!window.confirm(`Are you sure you want to delete ${fileName}?`)) return;
    try {
      await fetch('http://localhost:8000/delete', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: fileName }), credentials: 'include'
      });
      alert(`${fileName} deleted successfully.`);
      fetchSources();
      setCitations([]);
    } catch (error) {
      console.error('Error deleting file:', error);
      alert('Error deleting file.');
    }
  };

  const handleSend = async () => {
    if (!input.trim()) return;
    const userMessage = { text: input, sender: 'user' };
    setMessages(prev => [...prev, userMessage]);
    setInput('');
    try {
      const response = await fetch('http://localhost:8000/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: input }),
      });
      if (!response.ok) throw new Error('Network response was not ok');
      const data = await response.json();
      
      const groupedCitations = data.results.reduce((acc, doc) => {
        const fileName = doc.metadata.file_name;
        if (!acc[fileName]) {
          acc[fileName] = {
            fileName: fileName,
            sourceUrl: doc.metadata.source, 
            lastModified: doc.metadata.last_modified,
            chunks: []
          };
        }
        acc[fileName].chunks.push(doc);
        return acc;
      }, {});
      
      setCitations(Object.values(groupedCitations));
      
      const firstTextResult = data.results.find(doc => doc.metadata.content_type === 'text');
      const botResponseText = firstTextResult?.page_content || "Found relevant content. See citations.";
      const botMessage = { text: botResponseText, sender: 'bot' };
      setMessages(prev => [...prev, botMessage]);

    } catch (error) {
      console.error('Error fetching data:', error);
      const errorMessage = { text: "Sorry, something went wrong.", sender: 'bot' };
      setMessages(prev => [...prev, errorMessage]);
    }
  };
  
  const handleClearChat = () => {
    setMessages([{ text: "Chat history cleared. Ask me a new question!", sender: 'bot' }]);
  };
  
  const handleSignOut = async () => {
    try {
      await fetch('http://localhost:8000/logout', { method: 'POST', credentials: 'include' });
      setCurrentUser(null);
      setIsProfileOpen(false);
      setDriveFiles([]);
      setSourceFiles([]);
      setMessages([{ text: "You have been signed out.", sender: 'bot' }]);
    } catch (error) {
      console.error("Error signing out:", error);
    }
  };

  // --- 3. EFFECTS ---
  useEffect(scrollToBottom, [messages]);

  useEffect(() => {
    if (currentUser && isSyncing) {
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
          setProgress(data.progress);
          setProgressMessage(data.message);
          if (data.is_done) {
            setIsSyncing(false);
            fetchDriveTree();
            fetchSources();
            abortController.abort();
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
  }, [currentUser, isSyncing, fetchDriveTree, fetchSources]);

  useEffect(() => {
    const checkCurrentUser = async () => {
      try {
        const response = await fetch('http://localhost:8000/users/me', { credentials: 'include' });
        if (response.ok) {
          const userData = await response.json();
          if (!userData.error) {
            setCurrentUser(userData);
          }
        }
      } catch (error) {
        console.error("Error checking user status:", error);
      }
    };
    checkCurrentUser();
  }, []);

  useEffect(() => {
    // This effect runs whenever the currentUser state changes
    if (currentUser) {
      // If a user is logged in, fetch their sources and drive tree
      fetchSources();
      fetchDriveTree();
      // Assume a delta sync might be running, so listen for progress
      setIsSyncing(true);
    }
  }, [currentUser, fetchSources, fetchDriveTree]);

  useEffect(() => {
    localStorage.setItem('chatHistory', JSON.stringify(messages));
  }, [messages]);

  useEffect(() => {
    const savedTheme = localStorage.getItem('theme') || 'dark';
    document.body.className = savedTheme;
  }, []);

  return (
    <div className="App">
      <div className="panel left-panel">
        <div className="panel-header">
          <h2>Sources</h2>
          {currentUser ? (
            <div className="profile-container">
              <button onClick={() => setIsProfileOpen(!isProfileOpen)} className="profile-button">
                <img src={currentUser.picture} alt={currentUser.name} />
              </button>
            </div>
          ) : (
            <a href="http://localhost:8000/login/google" style={{textDecoration: "none"}}>
              <button className="button-primary">Sign In with Google</button>
            </a>
          )}
        </div>
        
        {currentUser && (
          <>
            <div
              className={`upload-area ${isDragging ? 'dragging' : ''}`}
              onDragOver={handleDragOver} onDragLeave={handleDragLeave} onDrop={handleDrop}
            >
              <input type="file" ref={fileInputRef} onChange={handleFileUpload} style={{ display: 'none' }} accept={acceptedFiles}/>
              <button className="button-primary" onClick={() => fileInputRef.current.click()}>Upload File</button>
              <p>or drag and drop here</p>
            </div>
            <div className="url-ingest-area">
              <input type="text" placeholder="Or paste a URL to ingest" value={urlInput} onChange={(e) => setUrlInput(e.target.value)} />
              <button className="button-primary" onClick={handleUrlIngest}>Ingest URL</button>
            </div>
          </>
        )}

        {currentUser && (
          <div className="synced-sources-container">
            <button className="sources-toggle-button" onClick={() => setIsDriveListOpen(!isDriveListOpen)}>
              <span>Synced from Google Drive</span>
              <span className={`arrow ${isDriveListOpen ? 'down' : 'right'}`}></span>
            </button>
            {isDriveListOpen && (
              <div className="synced-sources-list">
                {driveFiles.length > 0 ? (
                  driveFiles.map((file) => <FileNode key={file.id} file={file} onActionComplete={fetchDriveTree} setIsSyncing={setIsSyncing} />)
                ) : (
                  <div className="synced-list-item-empty">Loading Drive files...</div>
                )}
              </div>
            )}
          </div>
        )}
        
        <div className="source-list">
          {sourceFiles.map((fileName, index) => (
            <div key={index} className="source-list-item">
              <span>{fileName}</span>
              <button onClick={() => handleDelete(fileName)} className="button-delete-small">Delete</button>
            </div>
          ))}
        </div>

        {isSyncing && (
          <div className="progress-container">
            <div className="progress-message">{progressMessage}</div>
            <div className="progress-bar-outer">
              <div className="progress-bar-inner" style={{ width: `${progress}%` }}>
                {progress > 5 && `${progress}%`}
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="panel middle-panel">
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
            <button className="button-primary" onClick={handleSend}>Send</button>
          </div>
        </div>
      </div>

      <div className="panel right-panel">
        <div className="panel-header">
          <h2>Citations</h2>
          {citations.length > 0 && (
            <button
              onClick={handleClearCitations}
              className="button-clear"
              title="Clear Citations"
            >
              ✖
            </button>
          )}
        </div>
        <div className="citations-area">
          {citations.map((sourceGroup, index) => (
            <div key={index} className="source-card">
              <h4>{sourceGroup.fileName}</h4>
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
                <a href={sourceGroup.sourceUrl} target="_blank" rel="noopener noreferrer" className="button-secondary">Download</a>
                <button onClick={() => handleDelete(sourceGroup.fileName)} className="button-delete">Delete</button>
              </div>
            </div>
          ))}
        </div>
      </div>
      
      {isProfileOpen && currentUser && (
        <div className="profile-popup">
          <div className="popup-header">
            <img src={currentUser.picture} alt={currentUser.name} />
            <div className="popup-user-info">
              <strong>{currentUser.name}</strong>
              <span>{currentUser.email}</span>
            </div>
          </div>
          <button onClick={handleSignOut} className="button-delete">
            Sign Out
          </button>
        </div>
      )}
    </div>
  );
}

export default App;

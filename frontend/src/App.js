import React, { useState, useEffect, useRef } from 'react';
import './App.css';
import FileNode from './FileNode';

function App() {
  const [messages, setMessages] = useState(() => {
    const saved = localStorage.getItem('chatHistory');
    return saved ? JSON.parse(saved) : [{ text: "Hello! Upload a file or paste a URL to begin.", sender: 'bot' }];
  });
  const [citations, setCitations] = useState([]);
  const [sourceFiles, setSourceFiles] = useState([]);
  const [input, setInput] = useState('');
  const [urlInput, setUrlInput] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);
  const [currentUser, setCurrentUser] = useState(null);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  
  const [driveFiles, setDriveFiles] = useState([]);

  const [isDriveListOpen, setIsDriveListOpen] = useState(true);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };
  useEffect(scrollToBottom, [messages]);

  // --- ADDED: This hook checks if a user is already logged in when the app loads ---
  useEffect(() => {
    const checkCurrentUser = async () => {
      try {
        const response = await fetch('http://localhost:8000/users/me', { credentials: 'include' });
        if (response.ok) {
          const userData = await response.json();
          if (!userData.error) {
            setCurrentUser(userData);
            fetchDriveTree();
          }
        }
      } catch (error) {
        console.error("Error checking user status:", error);
      }
    };
    checkCurrentUser();
  }, []);

  const fetchSources = async () => {
    try {
      // --- CHANGE THIS LINE ---
      const response = await fetch('http://localhost:8000/sources', { credentials: 'include' });
      
      const data = await response.json();
      setSourceFiles(data.sources || []);
    } catch (error) {
      console.error('Error fetching sources:', error);
    }
  };

  useEffect(() => {
    fetchSources();
  }, []);

  useEffect(() => {
    localStorage.setItem('chatHistory', JSON.stringify(messages));
  }, [messages]);

  useEffect(() => {
    const savedTheme = localStorage.getItem('theme') || 'dark';
    document.body.className = savedTheme;
  }, []);

  useEffect(() => {
    if (isProcessing) {
      const interval = setInterval(fetchSources, 3000);
      const timeout = setTimeout(() => {
        clearInterval(interval);
        setIsProcessing(false);
      }, 30000);
      return () => {
        clearInterval(interval);
        clearTimeout(timeout);
      };
    }
  }, [isProcessing]);

  const uploadFile = async (file) => {
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    try {
      setIsProcessing(true);
      // The two fixes are applied here:
      const response = await fetch('http://localhost:8000/upload', { 
        method: 'POST', 
        body: formData,
        credentials: 'include' // 1. Send the session cookie
      });

      // 2. Check if the server responded with an error
      if (!response.ok) {
        throw new Error('Upload failed. Are you signed in?');
      }

      alert('File upload accepted! Processing in the background.');
    } catch (error) {
      console.error('Error uploading file:', error);
      // This will now correctly show an error message.
      alert('Error uploading file. Please make sure you are signed in.');
      setIsProcessing(false);
    }
  };

  const acceptedFiles = [
    // Documents & Text
    ".pdf", ".docx", ".doc", ".txt", ".rtf", ".md", ".odt",
    ".xlsx", ".xls", ".csv",
    ".pptx", ".ppt",
    // Media
    ".mp4", ".mov", ".avi",
    ".mp3", ".wav", ".m4a",
    ".jpg", ".jpeg", ".png",
    // Code & Structured Data
    ".html", ".css", ".js", ".py", ".java", ".c", ".cpp",
    ".json", ".xml", ".yaml", ".yml", ".sql",
    //Archives
    ".zip", ".rar", ".7z", ".tar", ".gz",
    // Other Media and E-books
    ".gif", ".bmp", ".webp", ".svg", ".tiff",
    ".epub",".ipynb"
    ].join(',');

  const handleFileUpload = (event) => {
    const file = event.target.files[0];
    uploadFile(file);
  };

  const handleDragOver = (event) => {
    event.preventDefault();
    setIsDragging(true);
  };

  const handleClearCitations = () => {
    setCitations([]);
  };

  const handleDragLeave = (event) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files[0];
    uploadFile(file);
  };



  const fetchDriveTree = async () => {
    try {
      const response = await fetch('http://localhost:8000/drive/tree/root', { credentials: 'include' });
      if (response.ok) {
        const data = await response.json();
        // We'll sort it so folders appear before files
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
  };


  const handleUrlIngest = async () => {
    if (!urlInput.trim()) return;
    try {
      setIsProcessing(true);
      // The two fixes are applied here as well:
      const response = await fetch('http://localhost:8000/ingest_url', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: urlInput }),
        credentials: 'include' // 1. Send the session cookie
      });

      // 2. Check if the server responded with an error
      if (!response.ok) {
        throw new Error('URL ingest failed. Are you signed in?');
      }

      alert('URL accepted! Processing in the background.');
      setUrlInput('');
    } catch (error) {
      console.error('Error ingesting URL:', error);
      // This will now correctly show an error message.
      alert('Error ingesting URL. Please make sure you are signed in.');
      setIsProcessing(false);
    }
  };

  const handleDelete = async (fileName) => {
    if (!window.confirm(`Are you sure you want to delete ${fileName}?`)) return;
    try {
      // --- UPDATE THIS FETCH CALL ---
      await fetch('http://localhost:8000/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: fileName }),
        credentials: 'include' // <-- ADD THIS LINE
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
  
  // --- ADDED: This function handles the user sign-out process ---
  const handleSignOut = async () => {
    try {
      await fetch('http://localhost:8000/logout', { method: 'POST', credentials: 'include' });
      setCurrentUser(null);
      setIsProfileOpen(false);
      setMessages([{ text: "You have been signed out.", sender: 'bot' }]);
    } catch (error) {
      console.error("Error signing out:", error);
    }
  };

  return (
    <div className="App">
      <div className="panel left-panel">
        {/* --- MODIFIED: This header now conditionally shows the profile or the sign-in button --- */}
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
        <div
          className={`upload-area ${isDragging ? 'dragging' : ''}`}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
        >
          <input type="file" ref={fileInputRef} onChange={handleFileUpload} style={{ display: 'none' }} accept={acceptedFiles}/>
          <button className="button-primary" onClick={() => fileInputRef.current.click()}>Upload File</button>
          <p>or drag and drop here</p>
        </div>
        <div className="url-ingest-area">
          <input type="text" placeholder="Or paste a URL to ingest" value={urlInput} onChange={(e) => setUrlInput(e.target.value)} />
          <button className="button-primary" onClick={handleUrlIngest}>Ingest URL</button>
        </div>
        {currentUser && (
          <div className="synced-sources-container">
            <button 
              className="sources-toggle-button" 
              onClick={() => setIsDriveListOpen(!isDriveListOpen)}
            >
              <span>Synced from Google Drive</span>
              <span className={`arrow ${isDriveListOpen ? 'down' : 'right'}`}></span>
            </button>
            {isDriveListOpen && (
              <div className="synced-sources-list">
                {driveFiles.length > 0 ? (
                  driveFiles.map((file) => <FileNode key={file.id} file={file} onActionComplete={fetchDriveTree} />)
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
      
      {/* --- ADDED: This is the profile popup, it only shows when isProfileOpen is true --- */}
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
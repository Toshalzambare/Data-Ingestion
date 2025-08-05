import React, { useState, useEffect, useRef } from 'react';
import './App.css';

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

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };
  useEffect(scrollToBottom, [messages]);

  const fetchSources = async () => {
    try {
      const response = await fetch('http://localhost:8000/sources');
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
      await fetch('http://localhost:8000/upload', { method: 'POST', body: formData });
      alert('File upload accepted! Processing in the background.');
    } catch (error) {
      console.error('Error uploading file:', error);
      alert('Error uploading file.');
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
    //Zipp
    ".zip", ".rar", ".7z", ".tar", ".gz",
    // --- ADD NEW IMAGE AND E-BOOK EXTENSIONS ---
    ".gif", ".bmp", ".webp", ".svg", ".tiff",
    ".epub"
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

  const handleUrlIngest = async () => {
    if (!urlInput.trim()) return;
    try {
      setIsProcessing(true);
      await fetch('http://localhost:8000/ingest_url', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: urlInput }),
      });
      alert('URL accepted! Processing in the background.');
      setUrlInput('');
    } catch (error) {
      console.error('Error ingesting URL:', error);
      alert('Error ingesting URL.');
      setIsProcessing(false);
    }
  };

  const handleDelete = async (fileName) => {
    if (!window.confirm(`Are you sure you want to delete ${fileName}?`)) return;
    try {
      await fetch('http://localhost:8000/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: fileName }),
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

      // --- START: ADDED GROUPING LOGIC ---
      // This groups all the individual results from the backend by their parent filename.
      const groupedCitations = data.results.reduce((acc, doc) => {
        const fileName = doc.metadata.file_name;
        // If we haven't seen this file yet, create a new group for it.
        if (!acc[fileName]) {
          acc[fileName] = {
            fileName: fileName,
            sourceUrl: doc.metadata.source, 
            lastModified: doc.metadata.last_modified,
            chunks: [] // This will hold all the relevant chunks for this file.
          };
        }
        // Add the current result (chunk) to its corresponding file group.
        acc[fileName].chunks.push(doc);
        return acc;
      }, {});
      
      // Convert the grouped object into an array and set it as the new citations state.
      setCitations(Object.values(groupedCitations));
      // --- END: ADDED GROUPING LOGIC ---

      // This part for the bot's chat message remains the same.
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

  return (
    <div className="App">
      <div className="panel left-panel">
        <div className="panel-header">
          <h2>Sources</h2>
              {/* --- ADD THIS SIGN-IN LINK --- */}
              <a href="http://localhost:8000/login/google" style={{textDecoration: "none"}}>
            <button className="button-primary">Sign In with Google</button>
          </a>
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
        {/* This header div is essential for alignment */}
        <div className="panel-header">
          <h2>Citations</h2>
          {/* The button is placed here, next to the title */}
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

        {/* This part remains unchanged */}
        <div className="citations-area">
          {citations.map((sourceGroup, index) => (
            <div key={index} className="source-card">
              {/* Main file info */}
              <h4>{sourceGroup.fileName}</h4>
              <p><strong>Location:</strong> {sourceGroup.sourceUrl}</p>
              {sourceGroup.lastModified && (
                  <p><strong>Modified:</strong> {new Date(sourceGroup.lastModified * 1000).toLocaleString()}</p>
              )}
              <p><strong>Found {sourceGroup.chunks.length} relevant results in this file.</strong></p>

              {/* List of individual chunks/frames */}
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
    </div>
  );
}

export default App;
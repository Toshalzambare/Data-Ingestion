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

      const firstTextResult = data.results.find(doc => doc.metadata.content_type === 'text');
      const botResponseText = firstTextResult?.page_content || "Found relevant content. See citations.";
      const botMessage = { text: botResponseText, sender: 'bot' };
      setMessages(prev => [...prev, botMessage]);

      setCitations(data.results || []);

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
        </div>
        <div
          className={`upload-area ${isDragging ? 'dragging' : ''}`}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
        >
          <input type="file" ref={fileInputRef} onChange={handleFileUpload} style={{ display: 'none' }} accept=".pdf,.mp3,.wav,.m4a,.mp4,.docx,.jpg,.jpeg,.png,.txt,.xlsx,.xls,.pptx,.csv"/>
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
          {citations.map((source, index) => (
            <div key={index} className="source-card">
              <h4>{source.metadata.file_name}</h4>

              {source.metadata.content_type === 'image' && (
                <img src={source.metadata.source} alt={source.metadata.file_name} className="citation-image" />
              )}
              
              <p><strong>Location:</strong> {source.metadata.source}</p>
              <p><strong>Format:</strong> {source.metadata.content_type}</p>

              {source.metadata.last_modified && (
                <p><strong>Modified:</strong> {new Date(source.metadata.last_modified * 1000).toLocaleString()}</p>
              )}

              <div className="button-group">
                <a href={source.metadata.source} target="_blank" rel="noopener noreferrer" className="button-secondary">Download</a>
                <button onClick={() => handleDelete(source.metadata.file_name)} className="button-delete">Delete</button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default App;
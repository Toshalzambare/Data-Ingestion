import React, { useState, useEffect, useRef } from 'react';
import './App.css';

function App() {
  const [messages, setMessages] = useState([
    { text: "Hello! Upload a PDF and ask me anything about it.", sender: 'bot' }
  ]);
  const [citations, setCitations] = useState([]);
  const [sourceFiles, setSourceFiles] = useState([]);
  const [input, setInput] = useState('');
  const fileInputRef = useRef(null);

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

  const handleFileUpload = async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    try {
      const response = await fetch('http://localhost:8000/upload', { method: 'POST', body: formData });
      const data = await response.json();
      alert(`${data.filename} uploaded successfully!`);
      fetchSources();
    } catch (error) {
      console.error('Error uploading file:', error);
      alert('Error uploading file.');
    }
  };

  const handleDelete = async (fileName) => {
    if (!window.confirm(`Are you sure you want to delete ${fileName}?`)) {
      return;
    }
    try {
      await fetch('http://localhost:8000/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: fileName }),
      });
      alert(`${fileName} deleted successfully.`);
      fetchSources();
      setCitations(prevCitations => prevCitations.filter(c => c.fileName !== fileName));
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
      
      const botResponseText = data.results[0]?.page_content || "Sorry, I couldn't find an answer.";
      const botMessage = { text: botResponseText, sender: 'bot' };
      setMessages(prev => [...prev, botMessage]);
      
      const groupedSources = data.results.reduce((acc, doc) => {
        const { file_name, source } = doc.metadata;
        if (!acc[file_name]) {
          acc[file_name] = {
            fileName: file_name,
            url: source,
            chunks: []
          };
        }
        acc[file_name].chunks.push(doc);
        return acc;
      }, {});
      setCitations(Object.values(groupedSources));
    } catch (error) {
      console.error('Error fetching data:', error);
      const errorMessage = { text: "Sorry, something went wrong.", sender: 'bot' };
      setMessages(prev => [...prev, errorMessage]);
    }
  };

  return (
    <div className="App">
      {/* Left Panel */}
      <div className="panel left-panel">
        <h2>Sources</h2>
        <div className="upload-area">
          <input type="file" ref={fileInputRef} onChange={handleFileUpload} style={{ display: 'none' }} accept=".pdf"/>
          <button onClick={() => fileInputRef.current.click()}>Upload PDF</button>
        </div>
        <div className="source-list">
          {sourceFiles.map((fileName, index) => (
            <div key={index} className="source-list-item">
              <span>{fileName}</span>
              {/* DELETE BUTTON IS REMOVED FROM HERE */}
            </div>
          ))}
        </div>
      </div>

      {/* Middle Panel */}
      <div className="panel middle-panel">
        <div className="chat-window">
          <div className="messages">
            {messages.map((msg, index) => (
              <div key={index} className={`message ${msg.sender}`}><p>{msg.text}</p></div>
            ))}
          </div>
          <div className="input-area">
            <input type="text" value={input} onChange={(e) => setInput(e.target.value)} onKeyPress={(e) => e.key === 'Enter' && handleSend()} placeholder="Ask a question..."/>
            <button onClick={handleSend}>Send</button>
          </div>
        </div>
      </div>

      {/* Right Panel */}
      <div className="panel right-panel">
        <h2>Citations</h2>
        <div className="citations-area">
          {citations.map((source, index) => (
            <div key={index} className="source-card">
              <h4>{source.fileName}</h4>
              <p><strong>Location:</strong> {source.url}</p>
              <p><strong>Last Modified:</strong> {new Date(source.chunks[0].metadata.last_modified * 1000).toLocaleString()}</p>
              <p>Found {source.chunks.length} relevant chunk(s)</p>
              <a href={source.url} target="_blank" rel="noopener noreferrer" className="download-button">
                Download Original File
              </a>
              {/* THE DELETE BUTTON IS NOW HERE */}
              <button onClick={() => handleDelete(source.fileName)} className="delete-button">
                Delete File
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default App;
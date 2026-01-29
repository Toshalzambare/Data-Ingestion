import React, { useState, useEffect, useRef, useCallback } from 'react';
import ChatHistorySidebar from '../shared/ChatHistorySidebar';
import GeneralCitationPanel from './GeneralCitationPanel';
import FilePreviewModal from '../shared/FilePreviewModal';
import FilePreviewWindow from '../shared/FilePreviewWindow';
import ChatExportMenu from '../shared/ChatExportMenu';
import { useChatState } from '../hooks/useChatState';
import { API_BASE_URL } from '../../config/api';
import './GeneralChatView.css';

const GeneralChatView = ({ setIsLoading: setParentLoading }) => {
  const {
    sessions,
    currentSession,
    messages,
    isLoading,
    error,
    loadSessions,
    createSession,
    loadSession,
    deleteSession,
    renameSession,
    sendMessage,
    getFilePreview,
    setError
  } = useChatState('general');

  const [inputValue, setInputValue] = useState('');
  const [selectedCitations, setSelectedCitations] = useState([]);
  // eslint-disable-next-line no-unused-vars
  const [allCitations, setAllCitations] = useState([]); // Store ALL citations from the session
  const [previewFile, setPreviewFile] = useState(null);
  const [windowPreviewFile, setWindowPreviewFile] = useState(null);
  const [isTyping, setIsTyping] = useState(false);
  const [expandedCitations, setExpandedCitations] = useState(new Set());
  const [citationLoading, setCitationLoading] = useState(false);
  const [currentQuestion, setCurrentQuestion] = useState(null);
  const [previewWindows, setPreviewWindows] = useState(new Map()); // Track open preview windows
  
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);
  const citationMapRef = useRef(new Map());

  // Load sessions on mount
  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  // Update parent loading state
  useEffect(() => {
    setParentLoading(isLoading);
  }, [isLoading, setParentLoading]);

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Update citation map when messages change
  useEffect(() => {
    citationMapRef.current.clear();
    messages.forEach(msg => {
      if (msg.citations && msg.citations.length > 0) {
        msg.citations.forEach(citation => {
          citationMapRef.current.set(`${msg.id}-${citation.id}`, citation);
        });
      }
    });
  }, [messages]);

  // Handle session selection
  const handleSelectSession = async (session) => {
    if (session.id !== currentSession?.id) {
      const loadedSession = await loadSession(session.id);
      
      // Restore ALL citations from the session
      if (loadedSession && loadedSession.messages) {
        const allSessionCitations = [];
        
        // Collect all citations from all messages, maintaining their question context
        loadedSession.messages.forEach(msg => {
          if (msg.sender === 'assistant' && msg.citations?.length > 0) {
            // Find the previous user message to get the question
            const msgIndex = loadedSession.messages.indexOf(msg);
            const previousUserMsg = msgIndex > 0 ? loadedSession.messages[msgIndex - 1] : null;
            const question = previousUserMsg?.sender === 'user' ? previousUserMsg.content : null;
            
            msg.citations.forEach(citation => {
              allSessionCitations.push({
                ...citation,
                score: citation.score || 0.95,
                question: question,
                messageId: msg.id,
                timestamp: msg.timestamp
              });
            });
          }
        });
        
        // Set all citations (newest first)
        setAllCitations(allSessionCitations.reverse());
        setSelectedCitations(allSessionCitations);
      } else {
        setAllCitations([]);
        setSelectedCitations([]);
      }
      
      setExpandedCitations(new Set());
    }
  };

  // Handle new chat
  const handleNewChat = async () => {
    const newSession = await createSession('New Conversation');
    if (newSession) {
      setSelectedCitations([]);
      setAllCitations([]);
      setExpandedCitations(new Set());
      // Close all preview windows
      previewWindows.forEach((window) => {
        if (window && !window.closed) {
          window.close();
        }
      });
      setPreviewWindows(new Map());
    }
  };

  // Handle send message
  const handleSendMessage = async () => {
    if (!inputValue.trim() || isLoading) return;

    const question = inputValue.trim();
    setInputValue('');
    setIsTyping(false);
    setCurrentQuestion(question); // Store the current question
    
    // Create session if needed
    let session = currentSession;
    if (!session) {
      session = await createSession('New Conversation');
      if (!session) return;
    }

    // Build chat history
    const chatHistory = messages
      .filter(m => m.message_type !== 'file_search')
      .map(m => ({
        sender: m.sender,
        content: m.content
      }));

    try {
      const result = await sendMessage(question, chatHistory);
      
      // Handle citations - accumulate them instead of replacing
      if (result?.citations?.length > 0) {
        // Extract citation numbers from the answer text
        const citationRegex = /\[(\d+)\]/g;
        const usedCitationNumbers = new Set();
        let match;
        
        while ((match = citationRegex.exec(result.answer)) !== null) {
          usedCitationNumbers.add(parseInt(match[1]));
        }
        
        // Filter citations to only show the ones that are referenced
        const referencedCitations = result.citations.filter(citation => 
          usedCitationNumbers.has(citation.id)
        );
        
        // Add question context to citations and ensure they have content
        const newCitations = (referencedCitations.length > 0 ? referencedCitations : result.citations.slice(0, 3))
          .map(citation => ({
            ...citation,
            question: question,  // Store question with each citation
            messageId: result.message_id,
            timestamp: new Date().toISOString(),
            // Ensure chunk_content exists and is meaningful
            chunk_content: citation.chunk_content && 
                          citation.chunk_content !== "No relevant sentences found" && 
                          citation.chunk_content.length > 10 
                            ? citation.chunk_content 
                            : citation.content || citation.text || "Full content available in preview"
          }));
        
        // Accumulate citations - add new ones to the beginning (most recent first)
        setAllCitations(prev => [...newCitations, ...prev]);
        setSelectedCitations(prev => [...newCitations, ...prev]);
      }
    } catch (err) {
      console.error('Failed to send message:', err);
    }
  };

  // Handle citation click from inline text
  // eslint-disable-next-line no-unused-vars
  const handleInlineCitationClick = useCallback((messageId, citationNumber) => {
    const message = messages.find(m => m.id === messageId);
    if (!message || !message.citations) return;

    const citation = message.citations.find(c => c.id === citationNumber);
    if (citation) {
      handleCitationClick(citation);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages]);

  // Toggle citation expansion
  // eslint-disable-next-line no-unused-vars
  const toggleCitationExpansion = (citationKey) => {
    const newExpanded = new Set(expandedCitations);
    if (newExpanded.has(citationKey)) {
      newExpanded.delete(citationKey);
    } else {
      newExpanded.add(citationKey);
    }
    setExpandedCitations(newExpanded);
  };

  // Handle citation click
  const handleCitationClick = async (citation, openInWindow = true) => {
    console.log('Citation clicked:', citation);
    
    // Show loading animation
    setCitationLoading(true);
    
    // Ensure we have proper citation data
    const citationData = {
      ...citation,
      file_id: citation.file_id || citation.google_file_id,
      file_name: citation.file_name || citation.fileName,
      chunk_content: citation.chunk_content || citation.content || citation.text || '',
      question: citation.question  // Include question for context-aware highlighting
    };
    
    // If it has a file_id, show preview (even if chunk_content is empty, we'll fetch it)
    if (citationData.file_id) {
      if (openInWindow) {
        // Open in new window - keep reference to manage loading state
        setWindowPreviewFile(citationData);
        // Keep loading animation until window is actually opened
        // The FilePreviewWindow component will handle setting loading to false
      } else {
        // Open in modal (fallback)
        try {
          const preview = await getFilePreview(
            citationData.file_id,
            citationData.chunk_content,
            20
          );
          
          if (preview && preview.status === 'success') {
            setPreviewFile({
              ...citationData,
              ...preview,
              highlight_text: citationData.chunk_content
            });
          }
        } catch (err) {
          console.error('Failed to get file preview:', err);
          // Try opening with just the citation data
          setPreviewFile(citationData);
        }
      }
    } else {
      console.warn('Citation missing required data:', citationData);
      // Still try to show what we have
      if (openInWindow) {
        setWindowPreviewFile(citationData);
        setTimeout(() => setWindowPreviewFile(null), 500);
      } else {
        setPreviewFile(citationData);
      }
    }
  };

  // Handle removing a single citation
  const handleRemoveCitation = useCallback(async (citationId, fileName) => {
    // Call backend to delete citation
    try {
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/citations/${citationId}`, {
        method: 'DELETE',
        credentials: 'include'
      });
      
      if (response.ok) {
        // Update frontend state only after successful backend deletion
        setSelectedCitations(prev => {
          const updated = prev.filter(c => !((c.db_id || c.id) === citationId && c.file_name === fileName));
          return updated;
        });
        setAllCitations(prev => {
          const updated = prev.filter(c => !((c.db_id || c.id) === citationId && c.file_name === fileName));
          return updated;
        });
      } else {
        console.error('Failed to delete citation from backend');
      }
    } catch (error) {
      console.error('Error deleting citation:', error);
      // Still update frontend state for better UX
      setSelectedCitations(prev => {
        const updated = prev.filter(c => !((c.db_id || c.id) === citationId && c.file_name === fileName));
        return updated;
      });
      setAllCitations(prev => {
        const updated = prev.filter(c => !((c.db_id || c.id) === citationId && c.file_name === fileName));
        return updated;
      });
    }
  }, []);

  // Handle removing all citations from a file
  const handleRemoveFile = useCallback(async (fileName) => {
    // Call backend to delete all citations from this file
    if (currentSession?.id) {
      try {
        const response = await fetch(
          `${API_BASE_URL}/api/v2/chat/citations/file/${currentSession.id}/${encodeURIComponent(fileName)}`,
          {
            method: 'DELETE',
            credentials: 'include'
          }
        );
        
        if (response.ok) {
          // Update frontend state after successful backend deletion
          setSelectedCitations(prev => prev.filter(c => c.file_name !== fileName));
          setAllCitations(prev => prev.filter(c => c.file_name !== fileName));
        } else {
          console.error('Failed to delete file citations from backend');
        }
      } catch (error) {
        console.error('Error deleting file citations:', error);
        // Still update frontend for better UX
        setSelectedCitations(prev => prev.filter(c => c.file_name !== fileName));
        setAllCitations(prev => prev.filter(c => c.file_name !== fileName));
      }
    } else {
      // No session, just update frontend
      setSelectedCitations(prev => prev.filter(c => c.file_name !== fileName));
      setAllCitations(prev => prev.filter(c => c.file_name !== fileName));
    }
  }, [currentSession]);

  // Handle key press
  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  // Parse message content for inline citations
  const parseMessageContent = (content, messageId) => {
    const citationRegex = /\[(\d+)\]/g;
    const parts = [];
    let lastIndex = 0;
    let match;

    while ((match = citationRegex.exec(content)) !== null) {
      // Add text before citation
      if (match.index > lastIndex) {
        parts.push({
          type: 'text',
          content: content.slice(lastIndex, match.index)
        });
      }
      
      // Add citation
      parts.push({
        type: 'citation',
        number: parseInt(match[1]),
        content: match[0],
        messageId: messageId
      });
      
      lastIndex = match.index + match[0].length;
    }

    // Add remaining text
    if (lastIndex < content.length) {
      parts.push({
        type: 'text',
        content: content.slice(lastIndex)
      });
    }

    return parts.length > 0 ? parts : [{ type: 'text', content }];
  };

  // Render message with citations
  const renderMessage = (message) => {
    const parts = parseMessageContent(message.content, message.id);
    
    return (
      <div className="message-content">
        {parts.map((part, index) => {
          if (part.type === 'citation') {
            const citation = message.citations?.find(c => c.id === part.number);
            return (
              <span
                key={index}
                className="inline-citation"
                onClick={() => citation && handleCitationClick(citation)}
                title={citation?.file_name || `Citation ${part.number}`}
              >
                {part.content}
              </span>
            );
          }
          
          // Format text with markdown-like styling
          let formattedContent = part.content;
          
          // Bold text
          formattedContent = formattedContent.replace(
            /\*\*(.*?)\*\*/g,
            '<strong>$1</strong>'
          );
          
          // Italic text
          formattedContent = formattedContent.replace(
            /\*(.*?)\*/g,
            '<em>$1</em>'
          );
          
          // Code blocks
          formattedContent = formattedContent.replace(
            /`(.*?)`/g,
            '<code>$1</code>'
          );
          
          // Line breaks
          formattedContent = formattedContent.replace(/\n/g, '<br/>');
          
          return (
            <span 
              key={index} 
              dangerouslySetInnerHTML={{ __html: formattedContent }}
            />
          );
        })}
      </div>
    );
  };

  return (
    <div className="general-chat-view">
      <ChatHistorySidebar
        sessions={sessions}
        currentSession={currentSession}
        onSelectSession={handleSelectSession}
        onNewChat={handleNewChat}
        onDeleteSession={deleteSession}
        onRenameSession={renameSession}
        mode="general"
      />

      <div className="chat-main-panel">
        {currentSession && (
          <div className="chat-panel-header">
            <div className="chat-title">{currentSession.title}</div>
            <ChatExportMenu
              sessionId={currentSession.id}
              sessionTitle={currentSession.title}
              messages={messages}
              citations={selectedCitations}
            />
          </div>
        )}
        <div className="chat-messages">
          {!currentSession && !messages.length ? (
            <div className="chat-welcome">
              <h2>Welcome to General Chat</h2>
              <p>Ask questions across your entire knowledge base</p>
              <p>Start by typing a question below or selecting a previous conversation</p>
            </div>
          ) : (
            <>
              {messages.map((message) => (
                <div
                  key={message.id}
                  className={`chat-message ${message.sender}`}
                >
                  <div className="message-header">
                    <span className="message-sender">
                      {message.sender === 'user' ? 'You' : 'Assistant'}
                    </span>
                    <span className="message-time">
                      {new Date(message.timestamp).toLocaleTimeString()}
                    </span>
                  </div>
                  {renderMessage(message)}
                  {message.citations && message.citations.length > 0 && (
                    <div className="message-citations">
                      <div className="citations-header">
                        Sources ({message.citations.length})
                      </div>
                      {message.citations.map((citation) => (
                        <div
                          key={citation.id}
                          className="citation-item"
                          onClick={() => handleCitationClick(citation)}
                        >
                          <span className="citation-number">[{citation.id}]</span>
                          <span className="citation-file">{citation.file_name}</span>
                          {expandedCitations.has(`${message.id}-${citation.id}`) && (
                            <div className="citation-content">
                              {citation.chunk_content}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              
              {isLoading && (
                <div className="chat-message assistant loading">
                  <div className="message-header">
                    <span className="message-sender">Assistant</span>
                    <span className="message-time">
                      {new Date().toLocaleTimeString()}
                    </span>
                  </div>
                  <div className="typing-indicator">
                    <span></span>
                    <span></span>
                    <span></span>
                  </div>
                </div>
              )}
              
              <div ref={messagesEndRef} />
            </>
          )}
        </div>

        <div className="chat-input-container">
          {error && (
            <div className="chat-error">
              {error}
              <button onClick={() => setError(null)}>×</button>
            </div>
          )}
          
          <div className="chat-input-wrapper">
            <textarea
              ref={inputRef}
              className="chat-input"
              value={inputValue}
              onChange={(e) => {
                setInputValue(e.target.value);
                setIsTyping(true);
              }}
              onKeyPress={handleKeyPress}
              placeholder="Ask a question..."
              disabled={isLoading}
              rows={3}
            />
            <button
              className="chat-send-button"
              onClick={handleSendMessage}
              disabled={!inputValue.trim() || isLoading}
            >
              {isLoading ? (
                <div className="loading-spinner">
                  <div className="spinner"></div>
                </div>
              ) : (
                'Send'
              )}
            </button>
          </div>
          
          {isTyping && inputValue.trim() && (
            <div className="typing-hint">Press Enter to send, Shift+Enter for new line</div>
          )}
        </div>
      </div>

      <div className="citation-panel-container">
        <GeneralCitationPanel
          citations={selectedCitations}
          onCitationClick={handleCitationClick}
          currentQuestion={currentQuestion}
          onRemoveCitation={handleRemoveCitation}
          onRemoveFile={handleRemoveFile}
        />
      </div>

      {/* Citation Loading Overlay */}
      {citationLoading && (
        <div className="citation-loading-overlay">
          <div className="citation-loading-spinner">
            <div className="spinner-ring"></div>
            <div className="loading-text">Opening Citation Preview...</div>
          </div>
        </div>
      )}
      
      {/* File Preview Window */}
      {windowPreviewFile && (
        <FilePreviewWindow
          file={windowPreviewFile}
          getFilePreview={getFilePreview}
          onWindowOpen={(window) => {
            // Store reference to the window
            setPreviewWindows(prev => new Map(prev).set(windowPreviewFile.file_id, window));
            // Hide loading after window opens
            setTimeout(() => setCitationLoading(false), 300);
          }}
          onWindowClose={() => {
            // Clean up when window closes
            setWindowPreviewFile(null);
            setCitationLoading(false);
          }}
        />
      )}
      
      {/* File Preview Modal (fallback) */}
      {previewFile && (
        <FilePreviewModal
          file={previewFile}
          onClose={() => setPreviewFile(null)}
        />
      )}
    </div>
  );
};

export default GeneralChatView;
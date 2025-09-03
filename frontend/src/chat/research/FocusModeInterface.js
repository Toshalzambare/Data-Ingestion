import React, { useState, useRef, useEffect } from 'react';
import FocusTray from './FocusTray';
import CitationCard from '../shared/CitationCard';
import FilePreviewModal from '../shared/FilePreviewModal';
import './FocusModeInterface.css';

const FocusModeInterface = ({
  focusSession,
  messages,
  isLoading,
  onSendMessage,
  onExitFocus,
  onAddFiles,
  getFilePreview
}) => {
  const [inputValue, setInputValue] = useState('');
  const [selectedCitations, setSelectedCitations] = useState([]);
  const [previewFile, setPreviewFile] = useState(null);
  const [expandedCitations, setExpandedCitations] = useState(new Set());
  
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Focus input on mount
  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  // Handle send message
  const handleSendMessage = async () => {
    if (!inputValue.trim() || isLoading) return;

    const question = inputValue.trim();
    setInputValue('');
    
    try {
      const result = await onSendMessage(question);
      
      // Show latest citations
      if (result?.citations?.length > 0) {
        const newCitations = result.citations.map(c => ({
          ...c,
          messageId: result.messageId,
          questionText: question
        }));
        setSelectedCitations(newCitations);
      }
    } catch (err) {
      console.error('Failed to send message:', err);
    }
  };

  // Handle key press
  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  // Handle citation click
  const handleCitationClick = async (citation) => {
    // Toggle expanded state
    const citationKey = `${citation.messageId}-${citation.id}`;
    const newExpanded = new Set(expandedCitations);
    if (newExpanded.has(citationKey)) {
      newExpanded.delete(citationKey);
    } else {
      newExpanded.add(citationKey);
    }
    setExpandedCitations(newExpanded);

    // Show file preview if chunk content is available
    if (citation.file_id && citation.chunk_content) {
      try {
        const preview = await getFilePreview(
          citation.file_id,
          citation.chunk_content,
          20
        );
        
        if (preview && preview.status === 'success') {
          setPreviewFile({
            ...citation,
            ...preview,
            highlight_text: citation.chunk_content
          });
        }
      } catch (err) {
        console.error('Failed to get file preview:', err);
      }
    }
  };

  // Handle inline citation click from message text
  const handleInlineCitationClick = (messageId, citationIndex) => {
    const message = messages.find(m => m.id === messageId);
    if (!message || !message.citations) return;
    
    const citation = message.citations[citationIndex];
    if (citation) {
      handleCitationClick({
        ...citation,
        messageId: message.id
      });
    }
  };

  // Parse message content for inline citations
  const parseMessageContent = (content, messageId) => {
    // Look for citation patterns like [1], [2], etc.
    const citationPattern = /\[(\d+)\]/g;
    const parts = [];
    let lastIndex = 0;
    let match;

    while ((match = citationPattern.exec(content)) !== null) {
      // Add text before citation
      if (match.index > lastIndex) {
        parts.push({
          type: 'text',
          content: content.substring(lastIndex, match.index)
        });
      }
      
      // Add citation link
      parts.push({
        type: 'citation',
        content: match[0],
        index: parseInt(match[1]) - 1  // Zero-indexed
      });
      
      lastIndex = match.index + match[0].length;
    }
    
    // Add remaining text
    if (lastIndex < content.length) {
      parts.push({
        type: 'text',
        content: content.substring(lastIndex)
      });
    }

    return parts.map((part, idx) => {
      if (part.type === 'text') {
        return <span key={idx}>{part.content}</span>;
      } else {
        return (
          <a
            key={idx}
            className="inline-citation"
            href="#"
            onClick={(e) => {
              e.preventDefault();
              handleInlineCitationClick(messageId, part.index);
            }}
          >
            {part.content}
          </a>
        );
      }
    });
  };

  // Filter messages for this focus session
  const focusMessages = messages.filter(m => 
    m.focus_session_id === focusSession.id
  );

  return (
    <div className="focus-mode-interface">
      <div className="focus-mode-header">
        <div className="focus-session-info">
          <h3>{focusSession.name}</h3>
          <span className="focus-file-count">
            {focusSession.focus_files?.length || 0} files in focus
          </span>
        </div>
        <div className="focus-actions">
          {onAddFiles && (
            <button 
              className="add-files-btn"
              onClick={onAddFiles}
              title="Add more files to this focus session"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                  d="M12 4v16m8-8H4" />
              </svg>
              Add Files
            </button>
          )}
          <button 
            className="exit-focus-btn"
            onClick={onExitFocus}
            title="Exit focus mode"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M6 18L18 6M6 6l12 12" />
            </svg>
            Exit Focus
          </button>
        </div>
      </div>

      <FocusTray
        pinnedFiles={focusSession.focus_files || []}
        onUnpin={null}  // Files can't be unpinned in focus mode
        onStartFocus={null}  // Already in focus mode
        isReadOnly={true}
      />

      <div className="focus-mode-content">
        <div className="focus-chat-panel">
          <div className="focus-messages">
            {focusMessages.length === 0 ? (
              <div className="focus-welcome">
                <h3>Focus Mode Active</h3>
                <p>You're now in focused research mode. All questions will be answered using only the {focusSession.focus_files?.length || 0} files you've selected.</p>
                <div className="focus-files-list">
                  <h4>Files in focus:</h4>
                  <ul>
                    {focusSession.focus_files?.map((file, idx) => (
                      <li key={idx}>
                        <span className="file-icon">📄</span>
                        {file.file_name}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : (
              <>
                {focusMessages.map((message) => (
                  <div
                    key={message.id}
                    className={`focus-message ${message.sender}`}
                  >
                    <div className="message-header">
                      <span className="message-sender">
                        {message.sender === 'user' ? 'You' : 'Assistant'}
                      </span>
                      <span className="message-time">
                        {new Date(message.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <div className="message-content">
                      {message.sender === 'assistant' ? 
                        parseMessageContent(message.content, message.id) : 
                        message.content
                      }
                    </div>
                    {message.citations && message.citations.length > 0 && (
                      <div className="message-citations">
                        <span className="citations-label">Sources:</span>
                        {message.citations.map((citation, idx) => (
                          <span 
                            key={idx}
                            className="citation-ref"
                            onClick={() => handleCitationClick({
                              ...citation,
                              messageId: message.id
                            })}
                          >
                            [{idx + 1}] {citation.file_name}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                
                {isLoading && (
                  <div className="focus-message assistant loading">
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

          <div className="focus-input-container">
            <textarea
              ref={inputRef}
              className="focus-input"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyPress={handleKeyPress}
              placeholder="Ask about the focused files..."
              disabled={isLoading}
              rows={2}
            />
            <button
              className="focus-send-button"
              onClick={handleSendMessage}
              disabled={!inputValue.trim() || isLoading}
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                  d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
              </svg>
            </button>
          </div>
        </div>

        <div className="focus-citations-panel">
          <div className="citations-header">
            <h3>Citations</h3>
            {selectedCitations.length > 0 && (
              <span className="citation-count">{selectedCitations.length} sources</span>
            )}
          </div>
          
          <div className="citations-list">
            {selectedCitations.length === 0 ? (
              <div className="no-citations">
                <p>Citations will appear here when the assistant references specific sources.</p>
              </div>
            ) : (
              selectedCitations.map((citation, idx) => (
                <CitationCard
                  key={`${citation.messageId}-${citation.id}`}
                  citation={citation}
                  index={idx + 1}
                  isExpanded={expandedCitations.has(`${citation.messageId}-${citation.id}`)}
                  onClick={() => handleCitationClick(citation)}
                  onOpen={() => handleCitationClick(citation)}
                  onToggleExpand={() => {
                    const citationKey = `${citation.messageId}-${citation.id}`;
                    const newExpanded = new Set(expandedCitations);
                    if (newExpanded.has(citationKey)) {
                      newExpanded.delete(citationKey);
                    } else {
                      newExpanded.add(citationKey);
                    }
                    setExpandedCitations(newExpanded);
                  }}
                  questionText={citation.questionText}
                />
              ))
            )}
          </div>
        </div>
      </div>

      {previewFile && (
        <FilePreviewModal
          file={previewFile}
          onClose={() => setPreviewFile(null)}
          getFilePreview={getFilePreview}
        />
      )}
    </div>
  );
};

export default FocusModeInterface;
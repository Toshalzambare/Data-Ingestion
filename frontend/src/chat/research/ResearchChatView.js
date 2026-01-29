import React, { useState, useEffect, useRef, useCallback } from 'react';
import ChatHistorySidebar from '../shared/ChatHistorySidebar';
import FocusTray from './FocusTray';
import FileSearchPanel from './FileSearchPanel';
import FocusCitationPanel from './FocusCitationPanel';
import FilePreviewModal from '../shared/FilePreviewModal';
import FilePreviewWindow from '../shared/FilePreviewWindow';
import { useChatState } from '../hooks/useChatState';
import { API_BASE_URL } from '../../config/api';
import './ResearchChatView.css';

const ResearchChatView = ({ setIsLoading: setParentLoading }) => {
  const {
    sessions,
    currentSession,
    messages,
    focusSessions,
    activeFocusSession,
    isLoading,
    error,
    loadSessions,
    createSession,
    loadSession,
    deleteSession,
    renameSession,
    sendMessage,
    searchFiles,
    createFocusSession,
    closeFocusSession,
    deleteFocusSession,
    reenterFocusSession,
    addFilesToFocusSession,
    getFilePreview,
    setError,
    setMessages,  // Add setMessages to destructured values
    setFocusSessions  // Add setFocusSessions to update focus sessions
  } = useChatState('research');

  const [inputValue, setInputValue] = useState('');
  const [pinnedFiles, setPinnedFiles] = useState([]);
  const [searchResults, setSearchResults] = useState([]);
  const [searchResultsHistory, setSearchResultsHistory] = useState({}); // Store search results per session
  const [focusCitationsMap, setFocusCitationsMap] = useState({});
  // eslint-disable-next-line no-unused-vars
  const [_allCitationsMap, setAllCitationsMap] = useState({}); // Store ALL citations per focus session
  const [previewFile, setPreviewFile] = useState(null);
  const [windowPreviewFile, setWindowPreviewFile] = useState(null);
  const [previewWindows, setPreviewWindows] = useState(new Map()); // Track open preview windows
  const [isInFocusMode, setIsInFocusMode] = useState(false);
  const [showFocusNameDialog, setShowFocusNameDialog] = useState(false);
  const [focusName, setFocusName] = useState('');
  const [showAddFilesDialog, setShowAddFilesDialog] = useState(false);
  const [sessionToResume, setSessionToResume] = useState(null);
  const [selectedFilesToAdd, setSelectedFilesToAdd] = useState([]);
  const [panelTransition, setPanelTransition] = useState(false);
  const [citationLoading, setCitationLoading] = useState(false);
  
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);

  // Load sessions on mount
  useEffect(() => {
    loadSessions(15);
  }, [loadSessions]);

  // Update parent loading state
  useEffect(() => {
    setParentLoading(isLoading);
  }, [isLoading, setParentLoading]);

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);
  
  // Debug search results changes
  useEffect(() => {
    console.log('Search results state changed:', searchResults);
    console.log('Search results length:', searchResults.length);
  }, [searchResults]);
  
  // Debug active focus session changes
  useEffect(() => {
    console.log('Active focus session changed:', activeFocusSession);
    if (activeFocusSession) {
      console.log('Focus session files:', activeFocusSession.focus_files);
    }
  }, [activeFocusSession]);

  // Save search results to backend
  const saveSearchResults = async (sessionId, results) => {
    try {
      const API_BASE_URL = process.env.REACT_APP_API_URL || '';
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/sessions/${sessionId}/search-results`,
        {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({ search_results: results })
        }
      );
      if (!response.ok) {
        console.error('Failed to save search results');
      }
    } catch (err) {
      console.error('Error saving search results:', err);
    }
  };

  // Handle session selection
  const handleSelectSession = async (session) => {
    if (session.id !== currentSession?.id) {
      // Save current search results to backend before switching
      if (currentSession?.id && searchResults.length > 0) {
        await saveSearchResults(currentSession.id, searchResults);
      }
      
      const sessionData = await loadSession(session.id);
      
      // Restore search results from the loaded session data
      if (sessionData?.search_results) {
        console.log('Restoring search results for session:', session.id, sessionData.search_results);
        setSearchResults(sessionData.search_results);
      } else {
        setSearchResults([]);
      }
      
      setPinnedFiles([]);
      setIsInFocusMode(false);
      
      // Check if there's an active focus session and restore it
      if (focusSessions?.length > 0) {
        const active = focusSessions.find(fs => fs.state === 'active');
        if (active) {
          setIsInFocusMode(true);
          // Restore citations for the active focus session
          const focusMessages = messages.filter(m => m.focus_session_id === active.id);
          const citations = focusMessages
            .filter(m => m.citations && m.citations.length > 0)
            .flatMap(m => m.citations);
          setFocusCitationsMap({ [active.id]: citations });
          setAllCitationsMap({ [active.id]: citations });
        } else {
          // Clear citations map if no active focus session
          setFocusCitationsMap({});
          setAllCitationsMap({});
        }
      } else {
        setFocusCitationsMap({});
        setAllCitationsMap({});
      }
    }
  };

  // Handle new chat
  const handleNewChat = async () => {
    const newSession = await createSession('New Research');
    if (newSession) {
      setSearchResults([]);
      setPinnedFiles([]);
      setFocusCitationsMap({});
      setAllCitationsMap({});
      setIsInFocusMode(false);
      // Close all preview windows
      previewWindows.forEach((window) => {
        if (window && !window.closed) {
          window.close();
        }
      });
      setPreviewWindows(new Map());
    }
  };

  // Handle input submission
  const handleSubmit = async () => {
    if (!inputValue.trim() || isLoading) return;

    const query = inputValue.trim();
    setInputValue('');
    
    // Create session if needed
    let session = currentSession;
    if (!session) {
      session = await createSession('Research: ' + query.substring(0, 30));
      if (!session) return;
    }

    // In Research Mode, not in focus mode = always do file search
    if (!isInFocusMode) {
      // Always perform file search in research mode when not in focus
      const chatHistory = messages
        .filter(m => !m.focus_session_id)
        .slice(-5)
        .map(m => ({
          sender: m.sender,
          content: m.content
        }));

      try {
        const result = await searchFiles(query, chatHistory);
        
        if (result?.status === 'success' && result.files?.length > 0) {
          // Filter results by relevance (show >50% relevance for better results)
          const relevantFiles = result.files.filter(file => {
            const score = file.score || file.relevance_score || 0;
            return score > 0.5;
          });
          
          if (relevantFiles.length > 0) {
            // Update search results in the citation panel - STACK them
            const processedResults = relevantFiles.map(file => ({
              ...file,
              relevance_score: file.score || file.relevance_score,
              description: file.chunk_content || file.description || '',
              searchId: `${Date.now()}_${Math.random()}_${file.file_id}` // Add unique ID for stacking
            }));
            
            // Stack new results with existing ones
            console.log('BEFORE setSearchResults - current searchResults:', searchResults);
            console.log('BEFORE setSearchResults - new processedResults:', processedResults);
            
            setSearchResults(prev => {
              console.log('INSIDE setSearchResults - Previous search results:', prev);
              console.log('INSIDE setSearchResults - New processed results:', processedResults);
              
              // Use file_name for deduplication since file_id is often empty
              // Create a unique key from file_name (and file_id if available)
              const getUniqueKey = (r) => r.file_name || r.file_id || JSON.stringify(r);
              
              const existingKeys = new Set(prev.map(getUniqueKey));
              console.log('Existing file keys:', Array.from(existingKeys));
              
              const newResults = processedResults.filter(r => !existingKeys.has(getUniqueKey(r)));
              console.log('Filtered new results (no duplicates):', newResults);
              
              // Stack new results FIRST (at the beginning), then old results
              const stacked = [...newResults, ...prev];
              console.log('FINAL Stacked results (recent first):', stacked);
              console.log('FINAL Stacked results length:', stacked.length);
              
              // Auto-save search results after update
              if (currentSession?.id) {
                setTimeout(() => {
                  saveSearchResults(currentSession.id, stacked);
                }, 500);
              }
              
              return stacked;
            });
          
            // No longer need local history since we're saving to backend
            
            // Add detailed message about search results
            const foundMessage = {
              id: Date.now() + 2,
              content: result.llm_response || `I found ${relevantFiles.length} relevant document(s) for: "${query}"\n\nThese files appear to contain information related to your search. You can:\n• Pin files to focus on them exclusively\n• Open files directly from MinIO\n• Preview file contents`,
              sender: 'assistant',
              timestamp: new Date().toISOString(),
              message_type: 'normal'
            };
            // Add messages array - simulate proper message flow
            const messages = [
              {
                id: Date.now(),
                content: query,
                sender: 'user',
                timestamp: new Date().toISOString()
              },
              foundMessage
            ];
            messages.forEach(msg => {
              setTimeout(() => {
                setMessages(prev => [...prev, msg]);
              }, 100);
            });
          } else {
            // No highly relevant files found for this search, but DON'T clear existing results
            // Just don't add any new results
            console.log('No highly relevant files found for this search, keeping existing results');
            
            // Add message about no relevant results
            const messages = [
              {
                id: Date.now(),
                content: query,
                sender: 'user',
                timestamp: new Date().toISOString()
              },
              {
                id: Date.now() + 1,
                content: result.llm_response || `No highly relevant files found for your query. Try refining your search terms or using different keywords.`,
                sender: 'assistant',
                timestamp: new Date().toISOString()
              }
            ];
            messages.forEach(msg => {
              setTimeout(() => {
                setMessages(prev => [...prev, msg]);
              }, 100);
            });
          }
        } else {
          // No results at all from search - but don't clear existing results
          console.log('No files found at all, keeping existing search results');
          
          // Add message about no results
          const messages = [
            {
              id: Date.now(),
              content: query,
              sender: 'user',
              timestamp: new Date().toISOString()
            },
            {
              id: Date.now() + 1,
              content: 'No files found matching your search query. Please try different search terms.',
              sender: 'assistant',
              timestamp: new Date().toISOString()
            }
          ];
          messages.forEach(msg => {
            setTimeout(() => {
              setMessages(prev => [...prev, msg]);
            }, 100);
          });
        }
      } catch (err) {
        console.error('Failed to search files:', err);
        setError('Failed to search files. Please try again.');
      }
    } else {
      // In focus mode - send message with focus context
      const chatHistory = messages
        .filter(m => m.focus_session_id === activeFocusSession.id)
        .map(m => ({ sender: m.sender, content: m.content }));

      try {
        const result = await sendMessage(
          query, 
          chatHistory,
          activeFocusSession.id
        );
        
        // Update focus citations for this specific focus session
        // Add new citations at the beginning (most recent first) with timestamps and question
        if (result?.citations?.length > 0) {
          const timestampedCitations = result.citations.map(c => ({
            ...c,
            timestamp: Date.now(),
            question: query  // Store the question with each citation
          }));
          // Accumulate citations instead of replacing
          setFocusCitationsMap(prev => ({
            ...prev,
            [activeFocusSession.id]: [...timestampedCitations, ...(prev[activeFocusSession.id] || [])]
          }));
          setAllCitationsMap(prev => ({
            ...prev,
            [activeFocusSession.id]: [...timestampedCitations, ...(prev[activeFocusSession.id] || [])]
          }));
        }
      } catch (err) {
        console.error('Failed to send message:', err);
        setError('Failed to send message. Please try again.');
      }
    }
  };

  // Handle pin file
  const handlePinFile = (file) => {
    if (!pinnedFiles.some(f => f.file_id === file.file_id)) {
      setPinnedFiles([...pinnedFiles, {
        file_id: file.file_id,
        file_name: file.file_name,
        file_type: file.file_name?.split('.').pop() || 'unknown'
      }]);
    }
  };

  // Handle unpin file
  const handleUnpinFile = (fileId) => {
    setPinnedFiles(pinnedFiles.filter(f => f.file_id !== fileId));
  };

  // Handle start focus mode
  const handleStartFocus = () => {
    if (pinnedFiles.length === 0) {
      alert('Please pin at least one file to start focus mode');
      return;
    }
    setShowFocusNameDialog(true);
    setFocusName(`Focus ${new Date().toLocaleTimeString()}`);
  };

  // Confirm focus session creation
  const handleConfirmFocusCreation = async () => {
    if (!focusName.trim()) {
      alert('Please enter a name for this focus session');
      return;
    }

    const result = await createFocusSession(focusName, pinnedFiles);
    if (result) {
      // Animate panel transition
      setPanelTransition(true);
      setTimeout(() => {
        setIsInFocusMode(true);
        setPinnedFiles([]);
        // Initialize empty citations for this focus session
        setFocusCitationsMap(prev => ({ ...prev, [result.id]: [] }));
        setAllCitationsMap(prev => ({ ...prev, [result.id]: [] }));
        setPanelTransition(false);
      }, 300);
      
      setShowFocusNameDialog(false);
      setFocusName('');
      
      // System message is handled by backend
    }
  };

  // Handle stop focus mode
  const handleStopFocus = async () => {
    if (activeFocusSession) {
      await closeFocusSession(activeFocusSession.id);
      
      // Animate panel transition
      setPanelTransition(true);
      setTimeout(() => {
        setIsInFocusMode(false);
        setPanelTransition(false);
      }, 300);
      
      // Don't clear citations - they're preserved for the session
      // System message is handled by backend
    }
  };

  // Handle focus session resume
  const handleResumeSession = (session) => {
    setSessionToResume(session);
    setSelectedFilesToAdd([]);
    setShowAddFilesDialog(true);
  };

  // Handle confirm resume
  const handleConfirmResume = async () => {
    // Re-enter the focus session to activate it
    console.log('Resuming focus session:', sessionToResume.id);
    const reenteredSession = await reenterFocusSession(sessionToResume.id);
    console.log('Re-entered focus session:', reenteredSession);
    
    // Animate panel transition
    setPanelTransition(true);
    setTimeout(() => {
      setIsInFocusMode(true);
      setPanelTransition(false);
    }, 300);
    
    // Restore citations for this focus session if they exist
    if (!focusCitationsMap[sessionToResume.id]) {
      // Load citations from messages history for this focus session
      const focusMessages = messages.filter(m => m.focus_session_id === sessionToResume.id);
      const citations = focusMessages
        .filter(m => m.citations && m.citations.length > 0)
        .flatMap(m => m.citations);
      setFocusCitationsMap(prev => ({ ...prev, [sessionToResume.id]: citations }));
      setAllCitationsMap(prev => ({ ...prev, [sessionToResume.id]: citations }));
    }
    
    setShowAddFilesDialog(false);
    setSessionToResume(null);
    setSelectedFilesToAdd([]);
  };

  // Handle add files only (without resuming)
  const handleAddFilesOnly = async () => {
    if (selectedFilesToAdd.length > 0 && sessionToResume) {
      // Format files properly for backend
      const filesToAdd = selectedFilesToAdd.map(f => ({
        file_id: f.file_id || f.file_name, // Still use file_name as fallback for compatibility
        file_name: f.file_name,
        file_type: f.file_name?.split('.').pop() || 'unknown'
      }));
      
      // Add files to the focus session
      console.log('Adding files to focus session:', sessionToResume.id, 'Files:', filesToAdd);
      const updatedSession = await addFilesToFocusSession(sessionToResume.id, filesToAdd);
      if (!updatedSession) {
        console.error('Failed to add files to focus session');
      } else {
        console.log('Successfully added files! Updated focus session:', updatedSession);
        
        // Update the sessionToResume with the new files to reflect in the UI immediately
        setSessionToResume(updatedSession);
        
        // Also update the focus sessions list
        setFocusSessions(prev => prev.map(fs => 
          fs.id === updatedSession.id ? updatedSession : fs
        ));
      }
      
      // Clear selected files after adding
      setSelectedFilesToAdd([]);
    }
  };

  // Handle removing search result
  const handleRemoveSearchResult = useCallback(async (index) => {
    const updatedResults = searchResults.filter((_, i) => i !== index);
    setSearchResults(updatedResults);
    
    // Update backend with new search results
    if (currentSession) {
      const updatedHistory = { ...searchResultsHistory };
      updatedHistory[currentSession.id] = updatedResults;
      setSearchResultsHistory(updatedHistory);
      
      // Save to backend
      await saveSearchResults(currentSession.id, updatedResults);
    }
  }, [searchResults, currentSession, searchResultsHistory]);

  // Handle removing a single citation from focus mode
  const handleRemoveFocusCitation = useCallback(async (citationId, fileName) => {
    if (activeFocusSession) {
      // Call backend to delete citation
      try {
        const response = await fetch(`${API_BASE_URL}/api/v2/chat/citations/${citationId}`, {
          method: 'DELETE',
          credentials: 'include'
        });
        
        if (response.ok) {
          // Update frontend state after successful deletion
          setFocusCitationsMap(prev => ({
            ...prev,
            [activeFocusSession.id]: prev[activeFocusSession.id]?.filter(
              c => !((c.db_id || c.id) === citationId && c.file_name === fileName)
            ) || []
          }));
          setAllCitationsMap(prev => ({
            ...prev,
            [activeFocusSession.id]: prev[activeFocusSession.id]?.filter(
              c => !((c.db_id || c.id) === citationId && c.file_name === fileName)
            ) || []
          }));
        }
      } catch (error) {
        console.error('Error deleting focus citation:', error);
        // Still update frontend for UX
        setFocusCitationsMap(prev => ({
          ...prev,
          [activeFocusSession.id]: prev[activeFocusSession.id]?.filter(
            c => !((c.db_id || c.id) === citationId && c.file_name === fileName)
          ) || []
        }));
        setAllCitationsMap(prev => ({
          ...prev,
          [activeFocusSession.id]: prev[activeFocusSession.id]?.filter(
            c => !(c.id === citationId && c.file_name === fileName)
          ) || []
        }));
      }
    }
  }, [activeFocusSession]);

  // Handle removing all citations from a file in focus mode
  const handleRemoveFocusFile = useCallback(async (fileName) => {
    if (activeFocusSession && currentSession) {
      // Call backend to delete all citations from this file
      try {
        const response = await fetch(
          `${API_BASE_URL}/api/v2/chat/citations/file/${currentSession.id}/${encodeURIComponent(fileName)}`,
          {
            method: 'DELETE',
            credentials: 'include'
          }
        );
        
        if (response.ok) {
          // Update frontend state after successful deletion
          setFocusCitationsMap(prev => ({
            ...prev,
            [activeFocusSession.id]: prev[activeFocusSession.id]?.filter(
              c => c.file_name !== fileName
            ) || []
          }));
          setAllCitationsMap(prev => ({
            ...prev,
            [activeFocusSession.id]: prev[activeFocusSession.id]?.filter(
              c => c.file_name !== fileName
            ) || []
          }));
        }
      } catch (error) {
        console.error('Error deleting file citations:', error);
        // Still update frontend for UX
        setFocusCitationsMap(prev => ({
          ...prev,
          [activeFocusSession.id]: prev[activeFocusSession.id]?.filter(
            c => c.file_name !== fileName
          ) || []
        }));
        setAllCitationsMap(prev => ({
          ...prev,
          [activeFocusSession.id]: prev[activeFocusSession.id]?.filter(
            c => c.file_name !== fileName
          ) || []
        }));
      }
    }
  }, [activeFocusSession, currentSession]);

  // Handle citation click with full file preview and highlighting (like Tab 1)
  const handleCitationClick = async (citation, openInWindow = true) => {
    console.log('Citation clicked:', citation);
    
    // Show loading animation
    setCitationLoading(true);
    
    // Ensure we have proper citation data
    const citationData = {
      ...citation,
      file_id: citation.file_id || citation.google_file_id,
      file_name: citation.file_name || citation.fileName,
      chunk_content: citation.chunk_content || citation.content || citation.description || '',
      file_url: `/api/v2/files/download/${encodeURIComponent(citation.file_name || citation.fileName || '')}`
    };
    
    // Always show preview with highlighted text if we have chunk_content
    if (citationData.chunk_content) {
      // Always open in window for preview with highlighting
      setWindowPreviewFile(null);
      setTimeout(() => {
        setWindowPreviewFile(citationData);
        // Hide loading after a delay to ensure window is opening
        setTimeout(() => {
          setCitationLoading(false);
        }, 500);
      }, 50);
    } else if (citationData.file_id) {
      // If no chunk_content but has file_id, just open the file directly
      await handleOpenFile(citationData);
      setCitationLoading(false);
    } else {
      setCitationLoading(false);
    }
  };
  
  // Handle file open/download - Use backend endpoint for proper content types
  const handleOpenFile = async (file) => {
    try {
      const API_BASE_URL = process.env.REACT_APP_API_URL || '';
      
      // Construct file URL using backend download endpoint
      const fileName = file.file_name || file.name || file.file_id || '';
      const fileUrl = `${API_BASE_URL}/api/v2/files/download/${encodeURIComponent(fileName)}`;
      
      // Open file through backend endpoint which sets proper content-type
      window.open(fileUrl, '_blank');
      
    } catch (error) {
      console.error('Error opening file:', error);
      setError('Failed to open file. Please try again.');
    }
  };

  // Parse message content for citations with clickable links (like Tab 1)
  const renderMessageContent = (content, message) => {
    // Look for citation patterns like [1], [2], etc and make them clickable
    const citationPattern = /\[(\d+)\]/g;
    const parts = [];
    let lastIndex = 0;
    let match;

    while ((match = citationPattern.exec(content)) !== null) {
      if (match.index > lastIndex) {
        parts.push(content.substring(lastIndex, match.index));
      }
      
      const citationNumber = parseInt(match[1]);
      const citation = message?.citations?.find(c => c.id === citationNumber);
      
      parts.push(
        <span 
          key={match.index} 
          className="inline-citation"
          onClick={() => citation && handleCitationClick(citation)}
          title={citation?.file_name || `Citation ${citationNumber}`}
          style={{ cursor: 'pointer' }}
        >
          {match[0]}
        </span>
      );
      lastIndex = match.index + match[0].length;
    }
    
    if (lastIndex < content.length) {
      parts.push(content.substring(lastIndex));
    }

    return parts.length > 0 ? parts : content;
  };

  return (
    <div className="research-chat-view">
      {/* Left Sidebar - Chat History */}
      <ChatHistorySidebar
        sessions={sessions}
        currentSession={currentSession}
        onSelectSession={handleSelectSession}
        onNewChat={handleNewChat}
        onDeleteSession={deleteSession}
        onRenameSession={renameSession}
        mode="research"
      />

      {/* Center Panel - Main Chat */}
      <div className="chat-main-panel">
        {/* Focus Tray - Always visible when files are pinned */}
        {pinnedFiles.length > 0 && !isInFocusMode && (
          <FocusTray
            pinnedFiles={pinnedFiles}
            onUnpin={handleUnpinFile}
            onStartFocus={handleStartFocus}
          />
        )}

        {/* Active Focus Mode Banner */}
        {isInFocusMode && activeFocusSession && (
          <div className="focus-mode-banner">
            <div className="focus-info">
              <span className="focus-icon">🎯</span>
              <span className="focus-name">{activeFocusSession.name}</span>
              <span className="focus-files">
                ({activeFocusSession.focus_files?.length || 0} files)
              </span>
            </div>
            <button className="stop-focus-btn" onClick={handleStopFocus}>
              Stop Focus
            </button>
          </div>
        )}

        {/* Removed Focus Sessions List from here - moved to right panel */}

        {/* Chat Messages */}
        <div className="chat-messages">
          {/* Show welcome screen when no messages */}
          {messages.filter(m => isInFocusMode 
            ? m.focus_session_id === activeFocusSession?.id
            : !m.focus_session_id
          ).length === 0 && !isLoading && (
            <div className="chat-welcome">
              <h2>Welcome to Research Mode</h2>
              <p>Start by searching for files relevant to your research topic.</p>
              <div className="research-tips">
                <div className="tip">
                  <span className="tip-icon">🔍</span>
                  <div>
                    <strong>Step 1: Search for Files</strong>
                    <p>Enter your search query below to find relevant documents</p>
                  </div>
                </div>
                <div className="tip">
                  <span className="tip-icon">📌</span>
                  <div>
                    <strong>Step 2: Pin Important Files</strong>
                    <p>Click "Pin to Focus" on files you want to work with</p>
                  </div>
                </div>
                <div className="tip">
                  <span className="tip-icon">🎯</span>
                  <div>
                    <strong>Step 3: Start Focus Mode</strong>
                    <p>Enter focus mode to chat exclusively with your pinned files</p>
                  </div>
                </div>
              </div>
            </div>
          )}
          
          {messages
            .filter(m => isInFocusMode 
              ? m.focus_session_id === activeFocusSession?.id
              : !m.focus_session_id
            )
            .map((message) => {
              // Handle system messages differently
              if (message.sender === 'system' || message.message_type === 'system') {
                return (
                  <div key={message.id} className="system-message">
                    <div className="system-message-content">
                      <span className="system-icon">ℹ️</span>
                      {message.content}
                    </div>
                  </div>
                );
              }
              
              // Handle file search results
              if (message.message_type === 'file_search' || message.message_type === 'search_result') {
                return (
                  <div key={message.id} className="system-message search-result">
                    <div className="system-message-content">
                      <span className="system-icon">🔍</span>
                      {message.content}
                    </div>
                  </div>
                );
              }
              
              // Regular user/assistant messages
              return (
                <div
                  key={message.id}
                  className={`chat-message ${message.sender}`}
                >
                  <div className="message-header">
                    <span className="message-sender">
                      {message.sender === 'user' ? 'You' : 'Assistant'}
                    </span>
                    <span className="message-time">
                      {new Date(message.timestamp || Date.now()).toLocaleTimeString()}
                    </span>
                  </div>
                  <div className="message-content">
                    {renderMessageContent(message.content, message)}
                  </div>
                  {message.citations && message.citations.length > 0 && (
                    <div className="message-citations">
                      <span className="citations-label">Sources:</span>
                      {message.citations.map((citation, idx) => (
                        <span 
                          key={idx}
                          className="citation-chip"
                          onClick={() => handleCitationClick(citation)}
                        >
                          [{idx + 1}] {citation.file_name}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          
          {isLoading && (
            <div className="chat-message assistant loading">
              <div className="message-header">
                <span className="message-sender">Assistant</span>
              </div>
              <div className="typing-indicator">
                <span></span>
                <span></span>
                <span></span>
              </div>
            </div>
          )}
          
          <div ref={messagesEndRef} />
        </div>

        {/* Input Area */}
        <div className="chat-input-container">
          <input
            ref={inputRef}
            type="text"
            className="chat-input"
            placeholder={
              isInFocusMode 
                ? `Ask questions about ${activeFocusSession?.name || 'focused files'}...`
                : searchResults.length > 0
                  ? "Ask questions about the search results or search for more files..."
                  : "Search for files (e.g., 'Find all presentations about Project Phoenix')..."
            }
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyPress={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSubmit();
              }
            }}
            disabled={isLoading}
          />
          <button
            className="send-button"
            onClick={handleSubmit}
            disabled={isLoading || !inputValue.trim()}
          >
            {isLoading ? (
              <div className="loading-spinner"></div>
            ) : (
              'Send'
            )}
          </button>
        </div>
      </div>

      {/* Right Panel - Dynamic Citation Panel with Animation */}
      <div className={`research-right-panel ${panelTransition ? 'transitioning' : ''}`}>
        {isInFocusMode ? (
          <div className="panel-container focus-panel">
            <FocusCitationPanel
              focusSession={activeFocusSession}
              citations={focusCitationsMap[activeFocusSession?.id] || []}
              onCitationClick={handleCitationClick}
              onExitFocus={handleStopFocus}
              onRemoveCitation={handleRemoveFocusCitation}
              onRemoveFile={handleRemoveFocusFile}
            />
          </div>
        ) : (
          <div className="panel-container search-panel">
            <FileSearchPanel
              searchResults={searchResults}
              focusSessions={focusSessions}
              onCitationClick={handleCitationClick}
              onPinFile={handlePinFile}
              pinnedFiles={pinnedFiles}
              onResumeSession={handleResumeSession}
              onDeleteSession={deleteFocusSession}
              onOpenFile={handleOpenFile}
              onRemoveSearchResult={handleRemoveSearchResult}
            />
          </div>
        )}
      </div>

      {/* Focus Name Dialog */}
      {showFocusNameDialog && (
        <div className="modal-overlay" onClick={() => setShowFocusNameDialog(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <h2>Name Your Focus Session</h2>
            <p>You're about to start a focused research session with {pinnedFiles.length} files.</p>
            <input
              type="text"
              placeholder="Enter session name..."
              value={focusName}
              onChange={(e) => setFocusName(e.target.value)}
              onKeyPress={(e) => {
                if (e.key === 'Enter') {
                  handleConfirmFocusCreation();
                }
              }}
              autoFocus
            />
            <div className="modal-files">
              <h4>Files in this session:</h4>
              {pinnedFiles.map((file, idx) => (
                <div key={idx} className="modal-file">
                  📄 {file.file_name}
                </div>
              ))}
            </div>
            <div className="modal-actions">
              <button onClick={() => setShowFocusNameDialog(false)}>
                Cancel
              </button>
              <button className="primary" onClick={handleConfirmFocusCreation}>
                Begin Focus
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Resume Session Dialog */}
      {showAddFilesDialog && sessionToResume && (
        <div className="modal-overlay" onClick={() => setShowAddFilesDialog(false)}>
          <div className="modal-content modal-add-files" onClick={(e) => e.stopPropagation()}>
            <h2>Resume '{sessionToResume.name}' Session</h2>
            <p className="session-info">
              This session contains {sessionToResume.focus_files?.length || 0} files. 
              {searchResults.length > 0 ? 'You can add more files from your current search results before resuming.' : 'Resume with existing files or search for new files to add.'}
            </p>
            
            <div className="current-files">
              <h4>Current files in session:</h4>
              <div className="files-list" style={{ maxHeight: '150px', overflowY: 'auto' }}>
                {sessionToResume.focus_files?.length > 0 ? (
                  sessionToResume.focus_files.map((file, idx) => (
                    <div key={idx} className="file-item current">
                      <span className="file-icon">📄</span>
                      <span className="file-name">{file.file_name}</span>
                    </div>
                  ))
                ) : (
                  <div className="no-files">No files in this session yet</div>
                )}
              </div>
            </div>
            
            {(() => {
              if (searchResults.length === 0) {
                return (
                  <div className="no-new-files">
                    <p>No search results available. Search for files first if you want to add more to this session.</p>
                  </div>
                );
              }
              
              // Create a set of existing file names and IDs for better matching
              // Use file_ids for deduplication (now guaranteed to exist)
              const existingFileIds = new Set(sessionToResume.focus_files?.map(f => f.file_id) || []);
              
              // Filter available files by checking file_id
              const availableFiles = searchResults.filter(f => {
                const fileId = f.file_id || f.file_name; // Fallback for compatibility
                return !existingFileIds.has(fileId);
              });
              
              if (availableFiles.length === 0) {
                return (
                  <div className="no-new-files">
                    <p>All files from current search are already in this session.</p>
                  </div>
                );
              }
              
              return (
                <div className="available-files">
                  <h4>Add files from your search results ({availableFiles.length} available):</h4>
                  <div className="files-list selectable" style={{ maxHeight: '200px', overflowY: 'auto' }}>
                    {availableFiles.map((file, index) => {
                      const fileId = file.file_id || file.file_name; // Fallback for compatibility
                      const isChecked = selectedFilesToAdd.some(f => (f.file_id || f.file_name) === fileId);
                      return (
                        <label key={fileId || `file_${index}`} className="file-item available">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setSelectedFilesToAdd([...selectedFilesToAdd, file]);
                              } else {
                                const fileId = file.file_id || file.file_name;
                                setSelectedFilesToAdd(selectedFilesToAdd.filter(f => (f.file_id || f.file_name) !== fileId));
                              }
                            }}
                          />
                          <span className="file-icon">📄</span>
                          <span className="file-name">{file.file_name}</span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              );
            })()}
            
            <div className="modal-actions">
              <button onClick={() => {
                setShowAddFilesDialog(false);
                setSelectedFilesToAdd([]);
              }}>
                Cancel
              </button>
              {selectedFilesToAdd.length > 0 && (
                <button className="add-only" onClick={handleAddFilesOnly}>
                  Add {selectedFilesToAdd.length} File{selectedFilesToAdd.length > 1 ? 's' : ''}
                </button>
              )}
              <button className="primary" onClick={handleConfirmResume}>
                Resume Session
              </button>
            </div>
          </div>
        </div>
      )}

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
        />
      )}
      
      {/* File Preview Modal */}
      {previewFile && (
        <FilePreviewModal
          file={previewFile}
          onClose={() => setPreviewFile(null)}
        />
      )}

      {/* Error Toast */}
      {error && (
        <div className="error-toast">
          <span>{error}</span>
          <button onClick={() => setError(null)}>✕</button>
        </div>
      )}
    </div>
  );
};

export default ResearchChatView;
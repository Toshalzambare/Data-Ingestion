import React, { useState, useEffect, useRef, useCallback  } from 'react';
import { Routes, Route, useLocation } from 'react-router-dom';
import './App.css';
import './UpdateNotification.css';
import UpdateNotification from './UpdateNotification';
import FocusTray from './FocusTray';
import ExplorerView from './ExplorerView';
import EmailExplorer from './EmailExplorer';
import ConnectionsDashboard from './ConnectionsDashboard';
import NavigationMenu from './NavigationMenu';
import ChatHistoryPanel from './ChatHistoryPanel';
import ChatShare from './ChatShare';
import ChatExport from './ChatExport';
import FocusModeManager from './FocusModeManager';
import ShareViewer from './ShareViewer';
import CitationPanel from './CitationPanel';
import { fetchEventSource } from '@microsoft/fetch-event-source';
import DriveManagement from './DriveManagement';
function App() {
  const location = useLocation();
  
  // --- Global State (MUST be declared before any returns) ---
  const [messages, setMessages] = useState(() => {
    // Don't load from localStorage anymore to prevent stale data
    return [{ text: "Hello! Please sign in to begin.", sender: 'bot', citations: [] }];
  });
  const [citations, setCitations] = useState([]);
  const [messageCitations, setMessageCitations] = useState({}); // Store citations per message
  const [input, setInput] = useState('');
  const [currentUser, setCurrentUser] = useState(null);
  const [isSyncing, setIsSyncing] = useState(false);
  const [loadingChatId, setLoadingChatId] = useState(null);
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
  const [pendingUpdates, setPendingUpdates] = useState([]);
  const [showUpdateNotification, setShowUpdateNotification] = useState(false);
  const [notificationDismissed, setNotificationDismissed] = useState(false);
  
  // --- Navigation State ---
  const [isNavMenuOpen, setIsNavMenuOpen] = useState(false);
  
  // --- Chat History State ---
  const [chatSessions, setChatSessions] = useState([]);
  const [activeChatId, setActiveChatId] = useState(null);
  const [currentChatId, setCurrentChatId] = useState(null);
  const [isLoadingChats, setIsLoadingChats] = useState(false);
  const [chatError, setChatError] = useState(null);
  const [migrationComplete, setMigrationComplete] = useState(false);
  
  // New modal states
  const [showShareModal, setShowShareModal] = useState(false);
  const [showExportModal, setShowExportModal] = useState(false);
  const [showFocusManager, setShowFocusManager] = useState(false);
  const [shareChat, setShareChat] = useState(null);
  const [exportChat, setExportChat] = useState(null);

  const messagesEndRef = useRef(null);

  // --- API Helper Functions (define as regular functions, not hooks) ---
  const apiCall = async (url, options = {}, retries = 3) => {
    // Don't retry for DELETE operations or 404 errors
    const shouldRetry = options.method !== 'DELETE';
    const maxRetries = shouldRetry ? retries : 0;
    
    for (let i = 0; i <= maxRetries; i++) {
      try {
        const response = await fetch(url, {
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
            ...options.headers
          },
          ...options
        });
        
        if (!response.ok) {
          const error = new Error(`HTTP ${response.status}: ${response.statusText}`);
          error.status = response.status;
          
          // Don't retry on 404 (Not Found) or 422 (Unprocessable Entity)
          if (response.status === 404 || response.status === 422) {
            throw error;
          }
          
          // For other errors, allow retry
          if (i === maxRetries) {
            throw error;
          }
        } else {
          return await response.json();
        }
      } catch (error) {
        // If it's an abort error, don't retry
        if (error.name === 'AbortError') {
          console.log('Request was aborted');
          throw error;
        }
        
        // Don't retry on specific status codes
        if (error.status === 404 || error.status === 422) {
          console.error(`API call failed with status ${error.status}:`, error.message);
          throw error;
        }
        
        if (i === maxRetries) {
          console.error(`API call failed after ${maxRetries + 1} attempts:`, error);
          throw error;
        }
        
        // Exponential backoff with max delay of 8 seconds
        const delay = Math.min(Math.pow(2, i) * 1000, 8000);
        console.log(`Retrying API call in ${delay}ms...`);
        await new Promise(resolve => setTimeout(resolve, delay));
      }
    }
  };

  const showErrorNotification = (message, duration = 5000, isSuccess = false) => {
    setChatError(isSuccess ? null : message);
    if (isSuccess) {
      // Show success notification in a different way
      console.log('Success:', message);
    }
    setTimeout(() => setChatError(null), duration);
  };

  // --- Chat Helper Functions (define as regular functions, not hooks) ---
  const generateChatId = () => {
    return 'chat_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
  };

  const generateChatTitle = (messagesParam) => {
    if (!messagesParam || messagesParam.length === 0) return 'New Chat';
    
    // Find first user message
    const firstUserMessage = messagesParam.find(msg => msg.sender === 'user');
    if (firstUserMessage && firstUserMessage.text && typeof firstUserMessage.text === 'string') {
      // Truncate to reasonable length and clean up
      const title = firstUserMessage.text.trim().replace(/\n/g, ' ');
      return title.length > 50 ? title.substring(0, 50) + '...' : title;
    }
    
    return 'New Chat';
  };

  // --- API Chat Functions (using useCallback hooks) ---
  const fetchChatSessions = useCallback(async () => {
    if (!currentUser) return;
    
    setIsLoadingChats(true);
    try {
      const data = await apiCall('http://localhost:8000/chats');
      setChatSessions(data.sessions || []);
      setChatError(null);
    } catch (error) {
      console.error('Failed to fetch chat sessions:', error);
      showErrorNotification('Failed to load chat history');
      // Fallback to localStorage if API fails
      const localSessions = localStorage.getItem('chatSessions');
      if (localSessions) {
        try {
          setChatSessions(JSON.parse(localSessions));
        } catch (e) {
          console.error('Failed to parse local chat sessions:', e);
        }
      }
    } finally {
      setIsLoadingChats(false);
    }
  }, [currentUser]);

  const saveChatSession = useCallback(async (chatData) => {
    if (!currentUser || !chatData) return null;
    
    try {
      // Check if this is an update (has numeric id) or new session
      const isUpdate = chatData.id && (typeof chatData.id === 'number' || 
        (typeof chatData.id === 'string' && !chatData.id.startsWith('chat_')));
      
      // If updating, verify the chat still exists
      if (isUpdate) {
        const chatExists = chatSessions.some(chat => chat.id === chatData.id);
        if (!chatExists) {
          console.log(`Chat ${chatData.id} no longer exists, skipping save`);
          return null;
        }
      }
      
      const endpoint = isUpdate 
        ? `http://localhost:8000/chats/${chatData.id}`
        : 'http://localhost:8000/chats';
      
      const method = isUpdate ? 'PUT' : 'POST';
      
      const requestData = {
        title: chatData.title || 'New Conversation',
        is_focus_mode: chatData.is_focus_mode || false,
        focus_files: chatData.focus_files || []
      };
      
      const response = await apiCall(endpoint, {
        method,
        body: JSON.stringify(requestData)
      });
      
      return response.id;
    } catch (error) {
      console.error('Failed to save chat session:', error);
      showErrorNotification('Failed to save chat session');
      // Fallback to localStorage
      const existingLocal = JSON.parse(localStorage.getItem('chatSessions') || '[]');
      const updated = existingLocal.some(chat => chat.id === chatData.id)
        ? existingLocal.map(chat => chat.id === chatData.id ? chatData : chat)
        : [chatData, ...existingLocal];
      localStorage.setItem('chatSessions', JSON.stringify(updated));
      return chatData.id;
    }
  }, [currentUser]);

  const saveMessage = useCallback(async (sessionId, messageContent, sender = 'user', metadata = {}) => {
    if (!currentUser || !sessionId) return null;
    
    try {
      const response = await apiCall(`http://localhost:8000/chats/${sessionId}/messages`, {
        method: 'POST',
        body: JSON.stringify({
          content: messageContent,
          sender: sender === 'bot' ? 'assistant' : sender,  // Normalize 'bot' to 'assistant'
          message_type: 'text',
          // Include focus mode metadata if present
          focus_mode: metadata.focus_mode,
          focus_files: metadata.focus_files,
          focusModeEnded: metadata.focusModeEnded,
          focusFiles: metadata.focusFiles
        })
      });
      return response;  // Return the response which includes message ID
    } catch (error) {
      console.error('Failed to save message:', error);
      showErrorNotification('Failed to save message');
      return null;
    }
  }, [currentUser]);

  const deleteChatSession = useCallback(async (chatId) => {
    if (!currentUser || !chatId) return false;
    
    try {
      await apiCall(`http://localhost:8000/chats/${chatId}`, { method: 'DELETE' });
      
      // Immediately update local state
      setChatSessions(prev => prev.filter(chat => chat.id !== chatId));
      
      // If deleting the current chat, clear it immediately
      if (chatId === currentChatId) {
        setCurrentChatId(null);
        setMessages([]);
      }
      
      // If deleting the active chat, clear it
      if (chatId === activeChatId) {
        setActiveChatId(null);
      }
      
      return true;
    } catch (error) {
      console.error('Failed to delete chat session:', error);
      showErrorNotification('Failed to delete chat session');
      return false;
    }
  }, [currentUser, currentChatId, activeChatId]);

  const loadChatSession = useCallback(async (chatId) => {
    if (!currentUser || !chatId) return null;
    
    try {
      const data = await apiCall(`http://localhost:8000/chats/${chatId}`);
      // Ensure we have properly formatted data
      return {
        ...data,
        id: data.id,
        title: data.title || 'Untitled Chat',
        messages: data.messages || [],
        is_focus_mode: data.is_focus_mode || false,
        focus_files: data.focus_files || [],
        created_at: data.created_at,
        updated_at: data.updated_at
      };
    } catch (error) {
      console.error('Failed to load chat session:', error);
      showErrorNotification('Failed to load chat session');
      // Fallback to local data
      const localSession = chatSessions.find(chat => chat.id === chatId);
      return localSession || null;
    }
  }, [currentUser, chatSessions]);

  const saveCurrentChat = useCallback(async () => {
    if (!currentChatId || messages.length <= 1) return null; // Don't save empty chats
    
    // Check if the chat still exists (for non-temp IDs)
    const isTempId = typeof currentChatId === 'string' && currentChatId.startsWith('chat_');
    if (!isTempId) {
      const chatExists = chatSessions.some(chat => chat.id === currentChatId);
      if (!chatExists) {
        console.log(`Chat ${currentChatId} no longer exists, skipping auto-save`);
        return null;
      }
    }
    
    const chatData = {
      id: currentChatId,
      title: generateChatTitle(messages),
      is_focus_mode: isFocusMode,
      focus_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : [],
      messages: messages  // Include messages in the data
    };

    const savedSessionId = await saveChatSession(chatData);
    
    // If we got a new ID from the backend (happens when temp ID is replaced with real ID)
    if (savedSessionId && savedSessionId !== currentChatId) {
      const oldId = currentChatId;
      setCurrentChatId(savedSessionId);
      setActiveChatId(savedSessionId);
      
      // Update the chat sessions to replace temp ID with real ID
      setChatSessions(prev => {
        const hasOldId = prev.some(chat => chat.id === oldId);
        if (hasOldId) {
          return prev.map(chat => chat.id === oldId ? { ...chat, id: savedSessionId } : chat);
        }
        return prev;
      });
      
      // Save all messages to the backend
      if (currentUser && typeof savedSessionId === 'number') {
        for (const msg of messages) {
          if (msg.text && msg.sender) {
            const msgSender = msg.sender === 'bot' ? 'assistant' : msg.sender;
            await saveMessage(savedSessionId, msg.text, msgSender);
          }
        }
      }
    }
    
    // Update local state
    setChatSessions(prev => {
      const finalId = savedSessionId || currentChatId;
      const existing = prev.find(chat => chat.id === finalId);
      const updatedChat = {
        ...chatData,
        id: finalId,
        messages: messages,
        created_at: existing?.created_at || new Date().toISOString(),
        updated_at: new Date().toISOString()
      };
      
      if (existing) {
        return prev.map(chat => chat.id === finalId ? updatedChat : chat);
      } else {
        return [updatedChat, ...prev];
      }
    });
    
    return savedSessionId || currentChatId;
  }, [currentChatId, messages, isFocusMode, activeFiles, saveChatSession, chatSessions, currentUser, saveMessage]);

  // --- Global Handlers & Functions ---
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  const addFileToFocus = (file) => {
    // Normalize the file object
    const normalizedFile = {
      google_file_id: file.google_file_id || file.file_id || file.id,
      fileName: file.fileName || file.file_name || file.name || 'Unknown File',
      type: file.type || 'document'
    };
    
    // Avoid adding duplicate files
    if (!activeFiles.some(f => (f.google_file_id || f.fileName) === (normalizedFile.google_file_id || normalizedFile.fileName))) {
      setActiveFiles(prev => [...prev, normalizedFile]);
      
      // Show a notification that file was added
      showErrorNotification(`Added "${normalizedFile.fileName}" to focus`, 2000);
    } else {
      showErrorNotification(`File already in focus`, 2000);
    }
  };

  const removeFileFromFocus = (file) => {
    setActiveFiles(prev => prev.filter(f => (f.google_file_id || f.fileName) !== (file.google_file_id || file.fileName)));
  };

  const toggleFocusMode = () => {
    const newFocusMode = !isFocusMode;
    setIsFocusMode(newFocusMode);
    
    // When deactivating focus mode, mark the last message and save focus session info
    if (!newFocusMode && messages.length > 0) {
      const updatedMessages = [...messages];
      const lastBotMessageIndex = updatedMessages.findLastIndex(msg => msg.sender === 'bot');
      if (lastBotMessageIndex !== -1) {
        updatedMessages[lastBotMessageIndex] = {
          ...updatedMessages[lastBotMessageIndex],
          focusModeEnded: true,
          focusFiles: [...activeFiles]
        };
        setMessages(updatedMessages);
      }
      
      // Save focus mode session to current chat
      if (currentChatId && currentUser) {
        const chatData = {
          id: currentChatId,
          title: generateChatTitle(messages),
          is_focus_mode: false, // Ending focus mode
          focus_files: activeFiles.map(f => f.google_file_id || f.fileName),
          messages: updatedMessages
        };
        saveChatSession(chatData);
      }
    } else if (newFocusMode) {
      // Starting focus mode - save this state
      if (currentChatId && currentUser) {
        const chatData = {
          id: currentChatId,
          title: generateChatTitle(messages),
          is_focus_mode: true,
          focus_files: activeFiles.map(f => f.google_file_id || f.fileName),
          messages: messages
        };
        saveChatSession(chatData);
      }
    }
    
    // Add a status message
    const statusMessage = { 
      text: `Focus mode ${newFocusMode ? 'activated' : 'deactivated'}.`, 
      sender: 'bot',
      isStatusMessage: true
    };
    setMessages(prev => [...prev, statusMessage]);
  };
  
  const handleReuseCurrentFocusMode = async () => {
    if (activeFiles.length === 0) {
      showErrorNotification('No files currently in focus mode to reuse');
      return;
    }
    
    // Save current chat if it has content
    if (messages.length > 1) {
      await saveCurrentChat();
    }
    
    try {
      // Create new chat in backend with focus mode
      const response = await apiCall('http://localhost:8000/chats', {
        method: 'POST',
        body: JSON.stringify({ 
          title: `Focus Mode: ${activeFiles.length} file${activeFiles.length > 1 ? 's' : ''}`,
          is_focus_mode: true,
          focus_files: activeFiles.map(f => f.google_file_id || f.fileName)
        })
      });
      
      if (response && response.id) {
        const newChat = {
          id: response.id,
          title: response.title,
          messages: [{ 
            text: `New chat started with focus mode using ${activeFiles.length} file${activeFiles.length > 1 ? 's' : ''}. Ask me anything about these files.`, 
            sender: 'bot' 
          }],
          created_at: response.created_at,
          updated_at: response.updated_at,
          is_focus_mode: true,
          focus_files: activeFiles.map(f => f.google_file_id || f.fileName)
        };
        
        // Add to chat sessions
        setChatSessions(prev => [newChat, ...prev]);
        
        // Set as current chat
        setCurrentChatId(response.id);
        setActiveChatId(response.id);
        setIsFocusMode(true);
        // Keep the same activeFiles
        setMessages([{ 
          text: `New chat started with focus mode using ${activeFiles.length} file${activeFiles.length > 1 ? 's' : ''}. Ask me anything about these files.`, 
          sender: 'bot' 
        }]);
        setCitations([]);
      }
    } catch (error) {
      console.error('Failed to create new focus mode chat:', error);
      showErrorNotification('Failed to create new focus mode chat');
    }
  };
  
  const handleRestoreFocusModeFromChat = (chatData) => {
    if (chatData.is_focus_mode && chatData.focus_files && chatData.focus_files.length > 0) {
      setIsFocusMode(true);
      // You might want to restore actual file objects here
      // This is a simplified version that creates basic file objects
      const restoredFiles = chatData.focus_files.map(fileId => {
        // Try to find the file in existing citations or create a basic object
        const existingFile = citations.find(c => c.google_file_id === fileId || c.fileName === fileId);
        return existingFile || { 
          google_file_id: fileId, 
          fileName: fileId.includes('/') ? fileId.split('/').pop() : fileId 
        };
      });
      setActiveFiles(restoredFiles);
      return true;
    }
    return false;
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


  // --- localStorage Migration Functions ---
  const migrateLocalStorageChats = useCallback(async () => {
    if (!currentUser || migrationComplete) return;
    
    try {
      const localSessions = localStorage.getItem('chatSessions');
      
      if (localSessions) {
        const sessions = JSON.parse(localSessions);
        
        if (sessions.length > 0) {
          console.log(`Migrating ${sessions.length} chat sessions from localStorage...`);
          
          let migratedCount = 0;
          for (const session of sessions) {
            try {
              // Create the session in the backend
              const sessionData = {
                title: session.title || 'Migrated Chat',
                is_focus_mode: session.is_focus_mode || false,
                focus_files: session.focus_files || []
              };
              
              const savedSessionId = await saveChatSession(sessionData);
              
              // Migrate messages if they exist
              if (session.messages && session.messages.length > 0 && savedSessionId) {
                for (const message of session.messages) {
                  if (message.text && message.sender) {
                    await saveMessage(savedSessionId, message.text, message.sender);
                  }
                }
              }
              
              migratedCount++;
            } catch (error) {
              console.error('Failed to migrate chat session:', session.id, error);
            }
          }
          
          console.log(`Successfully migrated ${migratedCount} chat sessions`);
          showErrorNotification(`Migrated ${migratedCount} chat sessions from local storage`, 3000);
          
          // Clear localStorage after successful migration
          localStorage.removeItem('chatSessions');
          localStorage.removeItem('activeChatId');
        }
      }
      
      setMigrationComplete(true);
    } catch (error) {
      console.error('Failed to migrate localStorage chats:', error);
      showErrorNotification('Failed to migrate local chat history');
    }
  }, [currentUser, migrationComplete, saveChatSession, saveMessage]);

  // Chat management functions
  const handlePinChat = useCallback(async (chatId) => {
    try {
      await apiCall(`http://localhost:8000/chats/${chatId}/pin`, { method: 'POST' });
      setChatSessions(prev => prev.map(chat => 
        chat.id === chatId ? { ...chat, is_pinned: !chat.is_pinned, updated_at: new Date().toISOString() } : chat
      ));
    } catch (error) {
      console.error('Failed to pin chat:', error);
      showErrorNotification('Failed to pin chat');
    }
  }, []);

  const handleUnpinChat = useCallback(async (chatId) => {
    try {
      await apiCall(`http://localhost:8000/chats/${chatId}/pin`, { method: 'DELETE' });
      setChatSessions(prev => prev.map(chat => 
        chat.id === chatId ? { ...chat, is_pinned: false, updated_at: new Date().toISOString() } : chat
      ));
    } catch (error) {
      console.error('Failed to unpin chat:', error);
      showErrorNotification('Failed to unpin chat');
    }
  }, []);

  const handleAddTag = useCallback(async (chatId, tag) => {
    try {
      await apiCall(`http://localhost:8000/chats/${chatId}/tags`, {
        method: 'POST',
        body: JSON.stringify({ tag })
      });
      setChatSessions(prev => prev.map(chat => {
        if (chat.id === chatId) {
          const tags = chat.tags || [];
          return { ...chat, tags: tags.includes(tag) ? tags : [...tags, tag], updated_at: new Date().toISOString() };
        }
        return chat;
      }));
    } catch (error) {
      console.error('Failed to add tag:', error);
      showErrorNotification('Failed to add tag');
    }
  }, []);

  const handleRemoveTag = useCallback(async (chatId, tag) => {
    try {
      await apiCall(`http://localhost:8000/chats/${chatId}/tags/${tag}`, { method: 'DELETE' });
      setChatSessions(prev => prev.map(chat => 
        chat.id === chatId ? { 
          ...chat, 
          tags: (chat.tags || []).filter(t => t !== tag),
          updated_at: new Date().toISOString() 
        } : chat
      ));
    } catch (error) {
      console.error('Failed to remove tag:', error);
      showErrorNotification('Failed to remove tag');
    }
  }, []);

  // Modal handlers
  const handleShareChat = (chat = null) => {
    const chatToShare = chat || chatSessions.find(c => c.id === activeChatId);
    if (!chatToShare) {
      showErrorNotification('No chat selected to share');
      return;
    }
    
    // Check if it's a temporary ID
    const isTempId = typeof chatToShare.id === 'string' && chatToShare.id.startsWith('chat_');
    if (isTempId) {
      showErrorNotification('Please save the chat first by sending a message');
      return;
    }
    
    setShareChat(chatToShare);
    setShowShareModal(true);
  };

  const handleExportChat = (chat = null) => {
    const chatToExport = chat || chatSessions.find(c => c.id === activeChatId);
    if (!chatToExport) {
      showErrorNotification('No chat selected to export');
      return;
    }
    
    // Check if it's a temporary ID
    const isTempId = typeof chatToExport.id === 'string' && chatToExport.id.startsWith('chat_');
    if (isTempId) {
      showErrorNotification('Please save the chat first by sending a message');
      return;
    }
    
    setExportChat(chatToExport);
    setShowExportModal(true);
  };

  const handleOpenFocusManager = () => {
    setShowFocusManager(true);
  };

  const handleLoadFocusTemplate = (templateFiles) => {
    const files = templateFiles.map(file => ({
      google_file_id: file.id,
      fileName: file.name,
      type: file.type || 'document'
    }));
    setActiveFiles(files);
    setIsFocusMode(true);
    setMessages([{ 
      text: `Focus mode activated with ${files.length} file${files.length > 1 ? 's' : ''} from template.`, 
      sender: 'bot' 
    }]);
  };

  const handleSend = async (query) => {
    // If a query is passed as an argument, use it. Otherwise, use the text from the input box.
    const searchQuery = query || input;
    if (!searchQuery.trim()) return;

    const userMessage = { 
      text: searchQuery, 
      sender: 'user',
      focus_mode: isFocusMode,
      focus_files: isFocusMode ? activeFiles.map(f => ({
        id: f.google_file_id || f.fileName,
        name: f.fileName || f.google_file_id
      })) : []
    };
    const history = messages.slice(-4);
    
    setMessages(prev => [...prev, userMessage]);
    setInput(''); // Always clear the input box
    setLoadingChatId(currentChatId); // Start loading animation for current chat
    
    // Create/update the session first, then save the user message
    let sessionId = currentChatId;
    if (currentUser && currentChatId) {
      // Check if this is a temporary chat ID (string starting with 'chat_') or a backend ID (number)
      const isTemporaryId = typeof currentChatId === 'string' && currentChatId.startsWith('chat_');
      
      if (isTemporaryId) {
        // This is a new session that hasn't been saved yet
        const tempSession = {
          id: currentChatId,
          title: generateChatTitle([...messages, userMessage]),
          is_focus_mode: isFocusMode,
          focus_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : []
        };
        sessionId = await saveChatSession(tempSession);
        if (sessionId && sessionId !== currentChatId) {
          // Update the local chat session with the new ID
          const oldId = currentChatId;
          setCurrentChatId(sessionId);
          setActiveChatId(sessionId);
          
          // Update chat sessions to replace temp ID with real ID
          setChatSessions(prev => prev.map(chat => 
            chat.id === oldId ? { ...chat, id: sessionId, title: tempSession.title } : chat
          ));
        }
      } else {
        // Check if this is the first user message and update title
        const userMessagesCount = messages.filter(m => m.sender === 'user').length;
        if (userMessagesCount === 0) {
          // This is the first user message, update the title
          const newTitle = generateChatTitle([...messages, userMessage]);
          await apiCall(`http://localhost:8000/chats/${currentChatId}`, {
            method: 'PUT',
            body: JSON.stringify({ title: newTitle })
          });
          
          // Update local chat session title
          setChatSessions(prev => prev.map(chat => 
            chat.id === currentChatId ? { ...chat, title: newTitle } : chat
          ));
        }
      }
    }
    
    // Save the user message with focus mode metadata
    if (sessionId && currentUser && typeof sessionId === 'number') {
      await saveMessage(sessionId, searchQuery, 'user', {
        focus_mode: isFocusMode,
        focus_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : []
      });
    }

    try {
      const response = await fetch('http://localhost:8000/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          question: searchQuery, // Use the versatile searchQuery variable
          chat_history: history,
          active_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : [],
          session_id: typeof sessionId === 'number' ? sessionId : null
        }),
        credentials: 'include'
      });

      if (!response.ok) throw new Error('Network response was not ok');
      const data = await response.json();
      
      setLoadingChatId(null); // Stop loading animation
      
      // Process citations from the response
      let processedCitations = [];
      if (data.results && data.results.length > 0) {
        // Group citations by file
        const groupedCitations = data.results.reduce((acc, doc) => {
          const fileName = doc.metadata.file_name;
          if (!acc[fileName]) {
            acc[fileName] = { 
              fileName: doc.metadata.file_name, 
              sourceUrl: doc.metadata.source,
              google_file_id: doc.metadata.file_id,
              chunks: [] 
            };
          }
          acc[fileName].chunks.push(doc);
          return acc;
        }, {});
        processedCitations = Object.values(groupedCitations);
        setCitations(processedCitations);
      } else {
        setCitations([]);
      }
      
      // Create bot message with citations (but not in focus mode) and focus mode info attached
      // CRITICAL FIX: Deduplicate citations based on file_name
      let uniqueCitations = [];
      if (!isFocusMode && data.results) {
        const citationMap = new Map();
        data.results.forEach(doc => {
          const fileName = doc.metadata.file_name;
          // Only add if we haven't seen this file yet, or if this has a better score
          if (!citationMap.has(fileName)) {
            citationMap.set(fileName, {
              file_name: doc.metadata.file_name,
              source_url: doc.metadata.source,
              chunk_content: doc.page_content,
              score: doc.score || doc.metadata.score,
              file_id: doc.metadata.file_id
            });
          }
        });
        uniqueCitations = Array.from(citationMap.values());
      }
      
      const botMessage = { 
        text: data.answer, 
        sender: 'bot',
        // Use deduplicated citations
        citations: uniqueCitations,
        focus_mode: isFocusMode,
        focus_files: isFocusMode ? activeFiles.map(f => ({
          id: f.google_file_id || f.fileName,
          name: f.fileName || f.google_file_id
        })) : []
      };
      setMessages(prev => [...prev, botMessage]);
      
      // Save the assistant response with proper message ID and focus mode metadata
      if (sessionId && currentUser && typeof sessionId === 'number') {
        const messageResponse = await saveMessage(sessionId, data.answer, 'assistant', {
          focus_mode: isFocusMode,
          focus_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : []
        });
        
        // Save citations if they exist and we got a message ID
        if (messageResponse && messageResponse.id && botMessage.citations.length > 0) {
          try {
            await apiCall(`http://localhost:8000/chats/${sessionId}/messages/${messageResponse.id}/citations`, {
              method: 'POST',
              body: JSON.stringify({ citations: botMessage.citations })
            });
          } catch (error) {
            console.error('Failed to save citations:', error);
          }
        }
      }
    } catch (error) {
      console.error('Error fetching data:', error);
      setLoadingChatId(null); // Stop loading on error
      const errorMessage = { text: "Sorry, I encountered an error.", sender: 'bot' };
      setMessages(prev => [...prev, errorMessage]);
      
      // Save the error message  
      if (sessionId && currentUser && typeof sessionId === 'number') {
        await saveMessage(sessionId, "Sorry, I encountered an error.", 'assistant');
      }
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
    setMessages([{ text: "Chat history cleared. Ask me a new question!", sender: 'bot', citations: [] }]);
    setCitations([]);
  };
  
  const handleClearCitations = () => { setCitations([]); };

  // --- Navigation Handlers ---
  const handleToggleNavMenu = () => {
    setIsNavMenuOpen(prev => !prev);
  };
  
  const handleViewChange = (view) => {
    if (view === 'drive_management') {
      setInitialDriveTab('selection');
    }
    setActiveView(view);
  };

  const handleNewChat = async () => {
    // Save current chat if it has content
    if (messages.length > 1 && currentChatId) {
      try {
        await saveCurrentChat();
      } catch (error) {
        console.error('Failed to save current chat:', error);
      }
    }
    
    try {
      // Create chat in backend FIRST to get a real ID
      const response = await apiCall('http://localhost:8000/chats', {
        method: 'POST',
        body: JSON.stringify({ 
          title: 'New Chat',
          is_focus_mode: false,
          focus_files: []
        })
      });
      
      if (response && response.id) {
        const newChat = {
          id: response.id,  // Use backend ID immediately
          title: response.title || 'New Chat',
          messages: [{ text: "Hello! Ask me a question about your data.", sender: 'bot' }],
          created_at: response.created_at,
          updated_at: response.updated_at,
          is_focus_mode: response.is_focus_mode || false,
          focus_files: response.focus_files || []
        };
        
        // Add to chat sessions
        setChatSessions(prev => [newChat, ...prev]);
        
        // Set as current chat
        setCurrentChatId(response.id);
        setActiveChatId(response.id);
        setMessages([{ text: "Hello! Ask me a question about your data.", sender: 'bot' }]);
        setCitations([]);
        setMessageCitations({});
        
        // Clear focus mode for new chat
        setIsFocusMode(false);
        setActiveFiles([]);
        
        // Clear any errors
        setChatError(null);
        
        // Clear input
        setInput('');
      }
    } catch (error) {
      console.error('Failed to create new chat:', error);
      showErrorNotification('Failed to create new chat. Please try again.');
      
      // Fallback to temporary ID if backend fails
      const tempChatId = generateChatId();
      const newChat = {
        id: tempChatId,
        title: 'New Chat',
        messages: [{ text: "Hello! Ask me a question about your data.", sender: 'bot' }],
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        is_focus_mode: false,
        focus_files: []
      };
      
      setChatSessions(prev => [newChat, ...prev]);
      setCurrentChatId(tempChatId);
      setActiveChatId(tempChatId);
      setMessages([{ text: "Hello! Ask me a question about your data.", sender: 'bot' }]);
      setCitations([]);
      setMessageCitations({});
      setIsFocusMode(false);
      setActiveFiles([]);
      setChatError(null);
      setInput('');
    }
  };

  const handleChatSelect = async (chatId) => {
    try {
      // Clear any existing errors first
      setChatError(null);
      
      // Check if it's a temporary ID
      const isTempId = typeof chatId === 'string' && chatId.startsWith('chat_');
      if (isTempId) {
        console.log('Cannot select temporary chat, needs to be saved first');
        showErrorNotification('Please send a message to save this chat first');
        return;
      }
      
      // First check if the chat exists locally
      const chatExists = chatSessions.some(chat => chat.id === chatId);
      if (!chatExists) {
        console.log(`Chat ${chatId} not found locally, fetching from backend`);
      }
      
      // Save current chat before switching (only if it still exists and has content)
      if (messages.length > 1 && currentChatId !== chatId && currentChatId) {
        const currentExists = chatSessions.some(chat => chat.id === currentChatId);
        if (currentExists) {
          await saveCurrentChat();
        }
      }
      
      // Load selected chat
      setIsLoadingChats(true);
      const selectedChat = await loadChatSession(chatId);
      
      if (selectedChat) {
        setCurrentChatId(chatId);
        setActiveChatId(chatId);
        
        // Transform messages from backend format to frontend format and extract citations
        const transformedMessages = selectedChat.messages && selectedChat.messages.length > 0
          ? selectedChat.messages.map(msg => ({
              text: msg.content || msg.text || '',
              sender: msg.sender === 'assistant' ? 'bot' : msg.sender,
              citations: msg.citations || [],
              message_id: msg.id,
              // Preserve focus mode metadata
              focus_mode: msg.focus_mode,
              focus_files: msg.focus_files,
              focusModeEnded: msg.focusModeEnded,
              focusFiles: msg.focusFiles,
              isStatusMessage: msg.isStatusMessage
            }))
          : [{ text: "Hello! Ask me a question about your data.", sender: 'bot' }];
        
        setMessages(transformedMessages);
        
        // Extract and set citations from the last assistant message if available
        const lastAssistantMsg = selectedChat.messages?.filter(m => m.sender === 'assistant').pop();
        if (lastAssistantMsg && lastAssistantMsg.citations) {
          setCitations(lastAssistantMsg.citations);
        } else {
          setCitations([]);
        }
        
        // Restore focus mode if it was enabled - check both session level and message level
        const focusModeRestored = handleRestoreFocusModeFromChat(selectedChat);
        
        // Also check for focus mode from individual messages
        if (!focusModeRestored) {
          // Check if any message has focus mode data
          const focusMessage = transformedMessages.find(msg => msg.focus_mode && msg.focus_files);
          if (focusMessage && focusMessage.focus_files.length > 0) {
            setIsFocusMode(true);
            const restoredFiles = focusMessage.focus_files.map(file => ({
              google_file_id: file.id || file.google_file_id,
              fileName: file.name || file.fileName || file.id,
              type: 'document'
            }));
            setActiveFiles(restoredFiles);
          }
        }
        if (!focusModeRestored) {
          setIsFocusMode(false);
          setActiveFiles([]);
        }
        
        // Clear input field
        setInput('');
      } else {
        showErrorNotification('Failed to load chat');
      }
    } catch (error) {
      console.error('Failed to load chat:', error);
      showErrorNotification('Failed to load chat. Please try again.');
    } finally {
      setIsLoadingChats(false);
    }
  };

  const handleDeleteChat = async (chatId) => {
    // Immediately prevent any further operations on this chat
    if (chatId === currentChatId) {
      setCurrentChatId(null);
    }
    if (chatId === activeChatId) {
      setActiveChatId(null);
    }
    
    const success = await deleteChatSession(chatId);
    
    if (success) {
      // Create a new chat if needed
      if (!currentChatId || chatId === currentChatId) {
        await handleNewChat();
      }
    }
  };

  const handleRenameChat = async (chatId, newTitle) => {
    try {
      // Call backend API to update the chat title
      await apiCall(`http://localhost:8000/chats/${chatId}`, {
        method: 'PUT',
        body: JSON.stringify({ title: newTitle })
      });
      
      // Update local state after successful backend update
      setChatSessions(prev => prev.map(chat => 
        chat.id === chatId 
          ? { ...chat, title: newTitle, updated_at: new Date().toISOString() }
          : chat
      ));
    } catch (error) {
      console.error('Failed to rename chat:', error);
      showErrorNotification('Failed to rename chat');
    }
  };

  const handleSignOut = async () => {
    try {
      await fetch('http://localhost:8000/logout', { method: 'POST', credentials: 'include' });
      setCurrentUser(null);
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

  // Auto-cleanup function
  const performAutoCleanup = useCallback(async () => {
    if (!currentUser) return;
    
    try {
      // Pass days_old as query parameter correctly
      await apiCall('http://localhost:8000/chats/cleanup?days_old=15', { method: 'DELETE' });
      console.log('Performed automatic chat cleanup');
      // Refresh chat sessions after cleanup
      await fetchChatSessions();
    } catch (error) {
      // Silently fail for auto-cleanup to avoid disrupting user experience
      console.log('Auto cleanup skipped:', error.message);
    }
  }, [currentUser, fetchChatSessions]);
  
  // --- Global Effects ---
  useEffect(scrollToBottom, [messages]);
  
  useEffect(() => {
    checkCurrentUser();
  }, [checkCurrentUser]);

  // Fetch chat sessions when user loads
  useEffect(() => {
    if (currentUser) {
      fetchChatSessions();
    }
  }, [currentUser, fetchChatSessions]);

  // Migrate localStorage chats after fetching sessions
  useEffect(() => {
    if (currentUser && chatSessions.length >= 0 && !migrationComplete) {
      migrateLocalStorageChats();
    }
  }, [currentUser, chatSessions.length, migrationComplete, migrateLocalStorageChats]);

  // Initialize current chat if none is selected
  useEffect(() => {
    if (currentUser && !currentChatId) {
      const newChatId = generateChatId();
      setCurrentChatId(newChatId);
      setActiveChatId(newChatId);
    }
  }, [currentUser, currentChatId]);

  // Periodic cleanup (every hour)
  useEffect(() => {
    if (!currentUser) return;
    
    // Initial cleanup after 5 minutes
    const initialCleanup = setTimeout(performAutoCleanup, 5 * 60 * 1000);
    
    // Periodic cleanup every hour
    const cleanupInterval = setInterval(performAutoCleanup, 60 * 60 * 1000);
    
    return () => {
      clearTimeout(initialCleanup);
      clearInterval(cleanupInterval);
    };
  }, [currentUser, performAutoCleanup]);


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
        // First get the count
        const countResponse = await fetch('http://localhost:8000/drive/pending-updates-count', { credentials: 'include' });
        if (countResponse.ok) {
          const countData = await countResponse.json();
          setPendingUpdateCount(countData.count || 0);
          
          // If there are updates, fetch the details
          if (countData.count > 0) {
            const updatesResponse = await fetch('http://localhost:8000/drive/pending-updates', { credentials: 'include' });
            if (updatesResponse.ok) {
              const updatesData = await updatesResponse.json();
              setPendingUpdates(updatesData.updates || []);
              // Show notification popup for new updates
              if (!notificationDismissed && updatesData.updates?.length > 0) {
                setShowUpdateNotification(true);
              }
            }
          } else {
            setPendingUpdates([]);
          }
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
      let mounted = true; // Track if component is mounted
      
      fetchEventSource('http://localhost:8000/progress/stream', {
        credentials: 'include',
        signal: abortController.signal,
        onopen(response) {
          if (!mounted) return;
          if (response.ok) { return; } 
          else if (response.status >= 400 && response.status < 500 && response.status !== 429) {
            throw new Error("Client-side error connecting to progress stream.");
          }
        },
        onmessage(event) {
          if (!mounted) return;
          const data = JSON.parse(event.data);
          if (data.event === "refresh_ui") {
            setRefreshTrigger(prev => !prev); // This triggers the UI refresh
          }

          if (data.event === "updates_pending") {
            setRefreshTrigger(prev => !prev);
            // Fetch the update details for the notification
            fetch('http://localhost:8000/drive/pending-updates', { credentials: 'include' })
              .then(response => {
                if (!mounted) return;
                return response.json();
              })
              .then(updatesData => {
                if (!mounted || !updatesData) return;
                setPendingUpdates(updatesData.updates || []);
                setPendingUpdateCount(updatesData.updates?.length || 0);
                // Show notification popup for new updates
                if (!notificationDismissed && updatesData.updates?.length > 0) {
                  setShowUpdateNotification(true);
                }
              })
              .catch(error => console.error("Failed to fetch pending updates:", error));
          }
          if (data.message && data.message.toLowerCase().startsWith("error:")) {
            alert(data.message);
          }
          // Show progress bar if we have any progress event that's not done
          if (!data.is_done) {
            if (!isSyncing) setIsSyncing(true);
            setProgress(data.progress || 0);
            setProgressMessage(data.message || 'Processing...');
          } else {
            // Update progress for done state too
            setProgress(data.progress || 100);
            setProgressMessage(data.message || 'Complete');
          }
          
          if (data.is_done) {
            // Always hide the progress bar when a task is done
            const timeoutId = setTimeout(() => {
              if (!mounted) return;
              setRefreshTrigger(prev => !prev);
              setIsSyncing(false);
              setActiveTaskId(null);
              setActiveTaskCount(0);
              setCompletedTaskCount(0);
            }, 1000); // Keep bar visible for 1s for the final message
            
            return () => clearTimeout(timeoutId);
          }
        },
        onerror(err) {
          if (!mounted) return;
          setIsSyncing(false);
          abortController.abort();
          throw err;
        }
      });
      
      return () => {
        mounted = false;
        abortController.abort();
      };
    }
  }, [currentUser, notificationDismissed]); // Removed unnecessary dependencies

  useEffect(() => { const savedTheme = localStorage.getItem('theme') || 'dark'; document.body.className = savedTheme; }, []);

  // Auto-save current chat when messages change
  useEffect(() => {
    // Only save if we have actual content and a valid chat ID
    if (messages.length > 1 && currentChatId && currentUser) {
      const timeoutId = setTimeout(() => {
        // Check if component is still mounted before saving
        saveCurrentChat();
      }, 2000); // Debounce saves by 2 seconds

      return () => clearTimeout(timeoutId);
    }
  }, [messages.length, currentChatId, currentUser]); // Added currentUser dependency

  // Check if we're on a shared route (AFTER all hooks are declared)
  if (location.pathname.startsWith('/shared/')) {
    return (
      <Routes>
        <Route path="/shared/:shareToken" element={<ShareViewer />} />
      </Routes>
    );
  }

  return (
    <div className="App">
      {/* Navigation Menu (Hamburger) - Only show when user is logged in */}
      {currentUser && (
        <NavigationMenu
          isOpen={isNavMenuOpen}
          onToggle={handleToggleNavMenu}
          currentUser={currentUser}
          activeView={activeView}
          onViewChange={handleViewChange}
          onSignOut={handleSignOut}
          pendingUpdateCount={pendingUpdateCount}
        />
      )}
      
      {/* Error Notification */}
      {chatError && (
        <div className="error-notification">
          <div className="error-notification-content">
            <span className="error-icon">⚠️</span>
            <span className="error-message">{chatError}</span>
            <button 
              className="error-close" 
              onClick={() => setChatError(null)}
              aria-label="Close error notification"
            >
              ×
            </button>
          </div>
        </div>
      )}
      
      {/* Main Content Container */}
      <div className={`main-app-container ${activeView === 'chat' ? 'chat-view' : ''} ${!currentUser ? 'no-user' : ''}`}>
        {/* Chat History Panel (only visible in chat view) */}
        {activeView === 'chat' && currentUser && (
          <ChatHistoryPanel
            currentUser={currentUser}
            activeChatId={activeChatId}
            onChatSelect={handleChatSelect}
            onNewChat={handleNewChat}
            chatSessions={chatSessions}
            onDeleteChat={handleDeleteChat}
            onRenameChat={handleRenameChat}
            onPinChat={handlePinChat}
            onUnpinChat={handleUnpinChat}
            onAddTag={handleAddTag}
            onRemoveTag={handleRemoveTag}
            onShareChat={handleShareChat}
            onExportChat={handleExportChat}
            isLoading={isLoadingChats}
          />
        )}
        
        {/* Content Area */}
        <div className="content-area">
          {/* Progress Bar */}
          {isSyncing && (
            <div className="progress-container-top">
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
          
          <div className="main-content-area">
        {/* Show sign in button when not logged in */}
        {!currentUser && (
          <div className="login-prompt">
            <div className="login-card">
              <h1>Welcome to Data Hub</h1>
              <p>Sign in to access your knowledge management system</p>
              <a href="http://localhost:8000/login/google" className="sign-in-button">
                <img src="https://developers.google.com/identity/images/g-logo.png" alt="Google" />
                Sign in with Google
              </a>
            </div>
          </div>
        )}
        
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
                  {messages.map((msg, index) => {
                    const showFocusReuseCard = msg.focusModeEnded && msg.focusFiles?.length > 0;
                    
                    return (
                      <div key={index} className="message-wrapper">
                        <div className={`message ${msg.sender} ${msg.isStatusMessage ? 'status-message' : ''}`}>
                          <p>{msg.text}</p>
                        </div>
                        {showFocusReuseCard && (
                          <div className="focus-reuse-inline-card">
                            <div className="focus-reuse-header">
                              <span className="focus-reuse-title">🎯 Focus Mode Session Ended</span>
                              <span className="focus-file-count">{msg.focusFiles.length} files</span>
                            </div>
                            <div className="focus-reuse-files">
                              {msg.focusFiles.slice(0, 3).map((file, idx) => (
                                <span key={idx} className="focus-file-badge">
                                  📄 {file.fileName || file.google_file_id}
                                </span>
                              ))}
                              {msg.focusFiles.length > 3 && (
                                <span className="focus-file-more">+{msg.focusFiles.length - 3} more</span>
                              )}
                            </div>
                            <div className="focus-reuse-actions">
                              <button 
                                onClick={async () => {
                                  try {
                                    // Don't duplicate - set the files directly
                                    const normalizedFiles = msg.focusFiles.map(file => ({
                                      google_file_id: file.google_file_id || file.id,
                                      fileName: file.fileName || file.name || 'Unknown File',
                                      type: file.type || 'document'
                                    }));
                                    
                                    // Directly set files instead of clearing and adding (prevents duplication)
                                    setActiveFiles(normalizedFiles);
                                    setIsFocusMode(true);
                                    // Clear citations when reusing focus mode
                                    setCitations([]);
                                    showErrorNotification('Focus mode restored with previous files', 3000, true);
                                  } catch (error) {
                                    console.error('Failed to restore focus mode:', error);
                                    showErrorNotification('Failed to restore focus mode', 3000);
                                  }
                                }}
                                className="reuse-focus-btn"
                                title="Re-use this focus mode configuration"
                              >
                                🔄 Re-use This Focus Mode
                              </button>
                              <button
                                onClick={() => {
                                  try {
                                    // Get current files to avoid duplicates
                                    const currentFileIds = new Set(activeFiles.map(f => f.google_file_id || f.fileName));
                                    
                                    // Add only new files that aren't already in activeFiles
                                    const newFiles = [];
                                    msg.focusFiles.forEach(file => {
                                      const fileId = file.google_file_id || file.id || file.fileName;
                                      if (!currentFileIds.has(fileId)) {
                                        const normalizedFile = {
                                          google_file_id: file.google_file_id || file.id,
                                          fileName: file.fileName || file.name || 'Unknown File',
                                          type: file.type || 'document'
                                        };
                                        newFiles.push(normalizedFile);
                                      }
                                    });
                                    
                                    if (newFiles.length > 0) {
                                      setActiveFiles(prev => [...prev, ...newFiles]);
                                      showErrorNotification(`Added ${newFiles.length} file(s) to selection`, 3000, true);
                                    } else {
                                      showErrorNotification('All files already in selection', 2000);
                                    }
                                  } catch (error) {
                                    console.error('Failed to add files:', error);
                                    showErrorNotification('Failed to add files to selection', 3000);
                                  }
                                }}
                                className="add-files-btn"
                                title="Add these files to current selection"
                              >
                                ➕ Add Files to Selection
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                  {loadingChatId === currentChatId && (
                    <div className="typing-indicator">
                      <div className="typing-dot"></div>
                      <div className="typing-dot"></div>
                      <div className="typing-dot"></div>
                    </div>
                  )}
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
                <CitationPanel
                  messages={messages}
                  citations={citations}
                  onAddFileToFocus={addFileToFocus}
                  onDeleteFile={handleDeleteFromCitation}
                  onClearCitations={handleClearCitations}
                  isFocusMode={isFocusMode}
                  onReuseCurrentFocusMode={handleReuseCurrentFocusMode}
                  activeFiles={activeFiles}
                  onOpenFocusManager={handleOpenFocusManager}
                  onShareChat={() => handleShareChat()}
                  onExportChat={() => handleExportChat()}
                />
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
            {/* Hidden Settings View - Commented out but preserved for future use
            {activeView === 'settings' && currentUser && (
              <Settings currentUser={currentUser} />
            )}
            */}
          </div>
        </div>
      </div>
      
      {/* Share Modal */}
      {showShareModal && (
        <ChatShare
          isOpen={showShareModal}
          onClose={() => {
            setShowShareModal(false);
            setShareChat(null);
          }}
          chatData={shareChat}
          onShareSuccess={(data) => {
            console.log('Share created:', data);
          }}
        />
      )}
      
      {/* Export Modal */}
      {showExportModal && (
        <ChatExport
          isOpen={showExportModal}
          onClose={() => {
            setShowExportModal(false);
            setExportChat(null);
          }}
          chatData={exportChat}
          chatSessions={chatSessions}
        />
      )}
      
      {/* Focus Mode Manager */}
      {showFocusManager && (
        <FocusModeManager
          isOpen={showFocusManager}
          onClose={() => setShowFocusManager(false)}
          currentUser={currentUser}
          activeFiles={activeFiles}
          onAddFiles={(files) => setActiveFiles(prev => [...prev, ...files])}
          onRemoveFiles={(files) => {
            const fileIds = files.map(f => f.google_file_id || f.fileName);
            setActiveFiles(prev => prev.filter(f => !fileIds.includes(f.google_file_id || f.fileName)));
          }}
          onLoadTemplate={handleLoadFocusTemplate}
          chatSessions={chatSessions}
        />
      )}
      
      {/* Update Notification Popup */}
      <UpdateNotification
        pendingUpdates={pendingUpdates}
        isVisible={showUpdateNotification}
        onClose={handleDismissNotification}
        onViewDetails={handleRedirectToUpdates}
        autoHideDelay={10000}
      />
    </div>
  );
}

export default App;

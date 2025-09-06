import React, { useState, useEffect, useRef, useCallback  } from 'react';
import { Routes, Route, useLocation, useNavigate, Navigate } from 'react-router-dom';
import './App.css';
import './UpdateNotification.css';
import UpdateNotification from './UpdateNotification';
// import FocusTray from './FocusTray'; // Not currently used
import ExplorerView from './ExplorerView';
import EmailExplorer from './EmailExplorer';
import ConnectionsDashboard from './ConnectionsDashboard';
import NavigationMenu from './NavigationMenu';
import NavigationControls from './NavigationControls';
import Dashboard from './Dashboard';
import ChatApp from './chat/ChatApp';
import ChatShare from './ChatShare';
import ChatExport from './ChatExport';
import FocusModeManager from './FocusModeManager';
import ShareViewer from './ShareViewer';
import { fetchEventSource } from '@microsoft/fetch-event-source';
import DriveManagement from './DriveManagement';
import Login from './Login';
import UserProfile from './UserProfile';
import OneDriveManagement from './OneDriveManagement';
import PermissionGate from './PermissionGate';
import ForgotPassword from './ForgotPassword';
import ResetPassword from './ResetPassword';
function App() {
  const location = useLocation();
  const navigate = useNavigate();
  
  // --- Global State (MUST be declared before any returns) ---
  const [messages, setMessages] = useState(() => {
    // Don't load from localStorage anymore to prevent stale data
    return [{ text: "Hello! Please sign in to begin.", sender: 'bot', citations: [] }];
  });
  const [citations, setCitations] = useState([]); // eslint-disable-line no-unused-vars
  const [messageCitations, setMessageCitations] = useState({}); // eslint-disable-line no-unused-vars
  const [input, setInput] = useState('');
  const [currentUser, setCurrentUser] = useState(null);
  const [isAuthLoading, setIsAuthLoading] = useState(true); // Add loading state for auth
  const [isSyncing, setIsSyncingState] = useState(false);
  
  const setIsSyncing = setIsSyncingState;
  const [loadingChatId, setLoadingChatId] = useState(null); // eslint-disable-line no-unused-vars
  const [progress, setProgress] = useState(0);
  const [progressMessage, setProgressMessage] = useState('');
  const [lastProgressUpdate, setLastProgressUpdate] = useState(null);
  const [progressStalled, setProgressStalled] = useState(false);
  const [hasReceivedProgressEvent, setHasReceivedProgressEvent] = useState(false);
  const [forceShowProgress, setForceShowProgress] = useState(false); // eslint-disable-line no-unused-vars
  // Remove activeView state - we'll use routing instead
  // const [activeView, setActiveView] = useState('chat');
  
  // Add keyboard shortcut to force-hide progress bar (Ctrl+Shift+H)
  useEffect(() => {
    const handleKeyPress = (e) => {
      if (e.ctrlKey && e.shiftKey && e.key === 'H') {
        console.log('Force hiding progress bar via keyboard shortcut');
        setIsSyncing(false);
        setProgress(0);
        setProgressMessage('');
        setProgressStalled(false);
        setLastProgressUpdate(null);
        setForceShowProgress(false);
      }
    };
    
    window.addEventListener('keydown', handleKeyPress);
    return () => window.removeEventListener('keydown', handleKeyPress);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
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
  const [isLoadingChats, setIsLoadingChats] = useState(false); // eslint-disable-line no-unused-vars
  const [chatError, setChatError] = useState(null);
  const [migrationComplete, setMigrationComplete] = useState(false);
  // eslint-disable-next-line no-unused-vars
  const [focusModeHistory, setFocusModeHistory] = useState([]);  // Store focus mode sessions
  
  // New modal states
  const [showShareModal, setShowShareModal] = useState(false);
  const [showExportModal, setShowExportModal] = useState(false);
  const [showFocusManager, setShowFocusManager] = useState(false);
  const [shareChat, setShareChat] = useState(null);
  const [exportChat, setExportChat] = useState(null);
  const [showUserProfile, setShowUserProfile] = useState(false);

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
    // eslint-disable-next-line react-hooks/exhaustive-deps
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

  // eslint-disable-next-line no-unused-vars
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

  // eslint-disable-next-line no-unused-vars
  const removeFileFromFocus = (file) => {
    setActiveFiles(prev => prev.filter(f => (f.google_file_id || f.fileName) !== (file.google_file_id || file.fileName)));
  };

  // eslint-disable-next-line no-unused-vars
  const toggleFocusMode = () => {
    const newFocusMode = !isFocusMode;
    setIsFocusMode(newFocusMode);
    
    // When deactivating focus mode, mark the last message and save focus session info
    if (!newFocusMode && messages.length > 0 && activeFiles.length > 0) {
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
      
      // Store focus mode session in history
      const focusSession = {
        id: `focus_${Date.now()}`,
        chatId: currentChatId,
        timestamp: new Date().toISOString(),
        files: [...activeFiles],
        messageCount: messages.filter(m => m.sender === 'user').length
      };
      setFocusModeHistory(prev => [focusSession, ...prev].slice(0, 10)); // Keep last 10 sessions
      
      // Store in localStorage for persistence
      const storedHistory = JSON.parse(localStorage.getItem('focusModeHistory') || '[]');
      localStorage.setItem('focusModeHistory', JSON.stringify([focusSession, ...storedHistory].slice(0, 10)));
      
      // Save focus mode session to current chat
      if (currentChatId && currentUser) {
        const chatData = {
          id: currentChatId,
          title: generateChatTitle(messages),
          is_focus_mode: false, // Ending focus mode
          focus_files: activeFiles.map(f => f.google_file_id || f.fileName),
          messages: updatedMessages,
          focus_history: focusSession  // Include focus session in chat data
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
  
  // eslint-disable-next-line no-unused-vars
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
      // Restore file objects from focus_files array
      const restoredFiles = chatData.focus_files.map(fileId => {
        // Create a proper file object from the stored ID
        // The fileId might be a google_file_id or a fileName
        return { 
          google_file_id: fileId, 
          fileName: fileId.includes('/') ? fileId.split('/').pop() : fileId,
          type: 'document'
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
  // eslint-disable-next-line no-unused-vars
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

  // eslint-disable-next-line no-unused-vars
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

  // eslint-disable-next-line no-unused-vars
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

  // eslint-disable-next-line no-unused-vars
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
  // eslint-disable-next-line no-unused-vars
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

  // eslint-disable-next-line no-unused-vars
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

  // eslint-disable-next-line no-unused-vars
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

    // Auto-create chat if no active chat exists
    let activeSessionId = currentChatId;
    if (!currentChatId && currentUser) {
      // Create a new chat automatically
      const newChatId = generateChatId();
      const newChat = {
        id: newChatId,
        title: 'New Chat',  // Will be updated with first message
        messages: [],
        is_focus_mode: isFocusMode,
        focus_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : [],
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString()
      };
      setCurrentChatId(newChatId);
      setActiveChatId(newChatId);
      setChatSessions(prev => [newChat, ...prev]);
      activeSessionId = newChatId;
      setMessages([]);
    }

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
    setLoadingChatId(activeSessionId); // Start loading animation for current chat
    
    // Create/update the session first, then save the user message
    let sessionId = activeSessionId;
    if (currentUser && activeSessionId) {  // Use activeSessionId instead of currentChatId since we just created it
      // Check if this is a temporary chat ID (string starting with 'chat_') or a backend ID (number)
      const isTemporaryId = typeof activeSessionId === 'string' && activeSessionId.startsWith('chat_');
      
      if (isTemporaryId) {
        // This is a new session that hasn't been saved yet
        const tempSession = {
          id: activeSessionId,  // Use activeSessionId
          title: generateChatTitle([...messages, userMessage]),
          is_focus_mode: isFocusMode,
          focus_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : []
        };
        sessionId = await saveChatSession(tempSession);
        if (sessionId && sessionId !== activeSessionId) {
          // Update the local chat session with the new ID
          const oldId = activeSessionId;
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
          await apiCall(`http://localhost:8000/chats/${activeSessionId}`, {
            method: 'PUT',
            body: JSON.stringify({ title: newTitle })
          });
          
          // Update local chat session title
          setChatSessions(prev => prev.map(chat => 
            chat.id === activeSessionId ? { ...chat, title: newTitle } : chat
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
    navigate('/chat');
    // Immediately trigger a search for the tag that was clicked
    handleSend(tagName);
  };


  const handleRedirectToUpdates = () => {
    // Check which service has updates
    const hasGoogleDrive = pendingUpdates.some(u => u.source_type === 'google_drive');
    const hasOneDrive = pendingUpdates.some(u => u.source_type === 'onedrive');
    
    setInitialDriveTab('updates'); // Tell the component to open the 'updates' tab
    
    // Navigate to the appropriate service (prefer Google Drive if both have updates)
    if (hasGoogleDrive) {
      navigate('/drive/google');
    } else if (hasOneDrive) {
      navigate('/drive/onedrive');
    }
    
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

  // eslint-disable-next-line no-unused-vars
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
  
  // eslint-disable-next-line no-unused-vars
  const handleClearChat = () => {
    setMessages([{ text: "Chat history cleared. Ask me a new question!", sender: 'bot', citations: [] }]);
    setCitations([]);
  };
  
  // eslint-disable-next-line no-unused-vars
  const handleClearCitations = () => { setCitations([]); };

  // --- Navigation Handlers ---
  const handleToggleNavMenu = () => {
    setIsNavMenuOpen(prev => !prev);
  };
  
  // Update handleViewChange to use navigation
  const handleViewChange = (view) => {
    // Map old view names to new routes
    const viewToRoute = {
      'dashboard': '/',
      'chat': '/chat',
      'connections': '/connections',
      'email': '/email',
      'drive_management': '/drive/google',
      'onedrive_management': '/drive/onedrive',
      'explorer': '/explorer',
      'settings': '/settings'
    };
    
    if (view === 'drive_management') {
      setInitialDriveTab('selection');
    }
    
    const route = viewToRoute[view] || '/';
    navigate(route);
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

  // eslint-disable-next-line no-unused-vars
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

  // eslint-disable-next-line no-unused-vars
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

  // eslint-disable-next-line no-unused-vars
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
      const response = await fetch('http://localhost:8000/logout', { 
        method: 'POST', 
        credentials: 'include' 
      });
      
      if (response.ok) {
        // Clear all state
        setCurrentUser(null);
        setChatSessions([]);
        setMessages([{ text: "You have been signed out.", sender: 'bot' }]);
        navigate('/chat');
        setCurrentChatId(null);
        setActiveChatId(null);
        
        // Clear localStorage
        localStorage.removeItem('chatSessions');
        localStorage.removeItem('activeSessionId');
        
        // Don't reload - let the app handle the state change naturally
      }
    } catch (error) { 
      console.error("Error signing out:", error);
      // Even if backend fails, clear frontend state
      setCurrentUser(null);
      setChatSessions([]);
      setMessages([{ text: "You have been signed out.", sender: 'bot' }]);
      navigate('/chat');
    }
  };

  const checkCurrentUser = useCallback(async () => {
    setIsAuthLoading(true); // Start loading
    try {
      const response = await fetch('http://localhost:8000/auth/me', { credentials: 'include' });
      if (response.ok) {
        const userData = await response.json();
        if (!userData.error) {
          setCurrentUser(userData);
          
          // Add a small delay to ensure backend is ready after login
          setTimeout(() => {
            // Trigger delta sync check for Google Drive
            fetch('http://localhost:8000/drive/check-updates', { 
              method: 'POST',
              credentials: 'include' 
            }).then(res => {
              if (!res.ok) {
                console.warn('Google Drive check-updates returned status:', res.status);
              }
              return res.json();
            })
              .then(data => {
                console.log('Google Drive sync check response:', data);
                if (data.status === 'checking') {
                  console.log('✅ Google Drive delta sync triggered successfully');
                }
                // Check for pending updates immediately after sync check
                return fetch('http://localhost:8000/drive/pending-updates', { credentials: 'include' });
              })
              .then(res => res ? res.json() : null)
              .then(updatesData => {
                if (updatesData && updatesData.updates && updatesData.updates.length > 0) {
                  setPendingUpdates(updatesData.updates);
                  setPendingUpdateCount(updatesData.updates.length);
                  // Show notification popup for new updates
                  setShowUpdateNotification(true);
                  setNotificationDismissed(false); // Reset dismissal state
                }
              })
              .catch(err => console.error('Failed to check Google Drive updates:', err));
            
            // Trigger delta sync check for OneDrive
            fetch('http://localhost:8000/onedrive/check-updates', { 
              method: 'POST',
              credentials: 'include' 
            }).then(res => {
              if (!res.ok) {
                console.warn('OneDrive check-updates returned status:', res.status);
              }
              return res.json();
            })
              .then(data => {
                console.log('OneDrive sync check response:', data);
                if (data.status === 'checking') {
                  console.log('✅ OneDrive delta sync triggered successfully');
                }
                // Check for pending updates immediately after sync check
                return fetch('http://localhost:8000/onedrive/pending-updates', { credentials: 'include' });
              })
              .then(res => res ? res.json() : null)
              .then(updatesData => {
                if (updatesData && updatesData.updates && updatesData.updates.length > 0) {
                  setPendingUpdates(prev => [...prev, ...updatesData.updates]); // Append OneDrive updates
                  setPendingUpdateCount(prev => prev + updatesData.updates.length);
                  // Show notification popup for new updates
                  setShowUpdateNotification(true);
                  setNotificationDismissed(false); // Reset dismissal state
                }
              })
              .catch(err => console.error('Failed to check OneDrive updates:', err));
          }, 1000); // 1 second delay
          
          // Check if user needs to connect services
          const connectorsResponse = await fetch('http://localhost:8000/auth/connectors/status', { 
            credentials: 'include' 
          });
          if (connectorsResponse.ok) {
            const connectorData = await connectorsResponse.json();
            // If no services connected, optionally redirect to profile
            if (connectorData.connected_services.length === 0) {
              // You can choose to show a notification or redirect
              console.log('No services connected yet');
            }
          }
        }
      } else if (response.status === 401) {
        // User not authenticated
        setCurrentUser(null);
        const publicPaths = ['/login', '/forgot-password', '/reset-password'];
        const isPublicPath = publicPaths.includes(location.pathname) || 
                           location.pathname.startsWith('/share/');
        if (!isPublicPath) {
          navigate('/login');
        }
      }
    } catch (error) {
      console.error("Error checking user status:", error);
    } finally {
      setIsAuthLoading(false); // Stop loading regardless of outcome
    }
  }, [navigate, location.pathname]);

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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checkCurrentUser]);

  // Monitor for stalled progress
  useEffect(() => {
    if (!isSyncing || !lastProgressUpdate) return;

    const checkInterval = setInterval(() => {
      const timeSinceUpdate = Date.now() - lastProgressUpdate;
      
      // If no update for 10 seconds, mark as stalled
      if (timeSinceUpdate > 10000) {
        setProgressStalled(true);
        
        // If stalled for more than 30 seconds, try to recover
        if (timeSinceUpdate > 30000) {
          console.warn('Progress appears to be stuck, attempting recovery...');
          setIsSyncing(false);
          setProgress(0);
          setProgressMessage('');
          setProgressStalled(false);
          setLastProgressUpdate(null);
        }
      } else {
        setProgressStalled(false);
      }
    }, 1000);

    return () => clearInterval(checkInterval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isSyncing, lastProgressUpdate]);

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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentUser, performAutoCleanup]);


  useEffect(() => {
    // Handle post-login navigation
    if (!isAuthLoading && currentUser) {
      // If user just logged in and is on login page, redirect to dashboard
      if (location.pathname === '/login') {
        navigate('/');
      }
      // Commented out: Auto-redirect to drive management for initial sync
      // Users should manually navigate there if needed
      // else if (!currentUser.is_initial_sync_complete && location.pathname === '/') {
      //   navigate('/drive/google');
      // }
    }
  }, [isAuthLoading, currentUser, location.pathname, navigate]);
  
  useEffect(() => {
    if (!currentUser) return;

    const checkForUpdates = async () => {
      try {
        // Check both Google Drive and OneDrive updates
        const [driveCountRes, onedriveCountRes] = await Promise.all([
          fetch('http://localhost:8000/drive/pending-updates-count', { credentials: 'include' }),
          fetch('http://localhost:8000/onedrive/pending-updates-count', { credentials: 'include' })
        ]);
        
        let totalCount = 0;
        let allUpdates = [];
        
        // Get Google Drive updates
        if (driveCountRes.ok) {
          const driveCount = await driveCountRes.json();
          if (driveCount.count > 0) {
            const driveUpdatesRes = await fetch('http://localhost:8000/drive/pending-updates', { credentials: 'include' });
            if (driveUpdatesRes.ok) {
              const driveData = await driveUpdatesRes.json();
              allUpdates = [...allUpdates, ...driveData.updates];
              totalCount += driveCount.count;
            }
          }
        }
        
        // Get OneDrive updates
        if (onedriveCountRes.ok) {
          const onedriveCount = await onedriveCountRes.json();
          if (onedriveCount.count > 0) {
            const onedriveUpdatesRes = await fetch('http://localhost:8000/onedrive/pending-updates', { credentials: 'include' });
            if (onedriveUpdatesRes.ok) {
              const onedriveData = await onedriveUpdatesRes.json();
              allUpdates = [...allUpdates, ...onedriveData.updates];
              totalCount += onedriveCount.count;
            }
          }
        }
        
        setPendingUpdateCount(totalCount);
        setPendingUpdates(allUpdates);
        
        // Show notification if there are updates
        if (!notificationDismissed && allUpdates.length > 0) {
          setShowUpdateNotification(true);
        }
      } catch (error) {
        console.error("Failed to check for pending updates:", error);
      }
    };

    checkForUpdates(); // Check immediately on load/login
    const interval = setInterval(checkForUpdates, 120000); // And check every 2 minutes

    return () => clearInterval(interval); // Cleanup on unmount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentUser, refreshTrigger]);



  useEffect(() => {
    if (currentUser) {  // Remove isSyncing check to always listen for progress
      const abortController = new AbortController();
      let mounted = true; // Track if component is mounted
      let retryCount = 0;
      const maxRetries = 5;
      
      const connectSSE = () => {
        fetchEventSource('http://localhost:8000/progress/stream', {
          credentials: 'include',
          signal: abortController.signal,
          onopen(response) {
            if (!mounted) return;
            if (response.ok) { 
              retryCount = 0; // Reset retry count on successful connection
              return; 
            } 
            else if (response.status >= 400 && response.status < 500 && response.status !== 429) {
              throw new Error("Client-side error connecting to progress stream.");
            }
          },
        onmessage(event) {
          if (!mounted) return;
          
          try {
            // Handle empty or malformed data
            if (!event.data || event.data.trim() === '') {
              console.warn('SSE: Received empty event data, skipping');
              return;
            }
            
            const data = JSON.parse(event.data);
            
            // Validate that data is an object
            if (typeof data !== 'object' || data === null) {
              console.warn('SSE: Received non-object data:', data);
              return;
            }
            
            // Only log significant progress events to reduce console spam
            if (data.progress !== undefined && (data.progress === 0 || data.progress === 100 || data.is_done)) {
              console.log('Progress event:', data);
            }
            
            if (data.event === "refresh_ui") {
              setRefreshTrigger(prev => !prev); // This triggers the UI refresh
            }

            if (data.event === "updates_pending") {
              setRefreshTrigger(prev => !prev);
              // Fetch both Google Drive and OneDrive updates
              Promise.all([
                fetch('http://localhost:8000/drive/pending-updates', { credentials: 'include' }),
                fetch('http://localhost:8000/onedrive/pending-updates', { credentials: 'include' })
              ])
                .then(async ([driveRes, onedriveRes]) => {
                  if (!mounted) return;
                  
                  let allUpdates = [];
                  if (driveRes.ok) {
                    const driveData = await driveRes.json();
                    allUpdates = [...allUpdates, ...(driveData.updates || [])];
                  }
                  if (onedriveRes.ok) {
                    const onedriveData = await onedriveRes.json();
                    allUpdates = [...allUpdates, ...(onedriveData.updates || [])];
                  }
                  
                  setPendingUpdates(allUpdates);
                  setPendingUpdateCount(allUpdates.length);
                  // Show notification popup for new updates
                  if (!notificationDismissed && allUpdates.length > 0) {
                    setShowUpdateNotification(true);
                  }
                })
                .catch(error => console.error("Failed to fetch pending updates:", error));
            }
            
            // Handle clear_progress event to reset stale messages
            if (data.event === 'clear_progress') {
              setProgressMessage('');
              setProgress(0);
              setIsSyncing(false);
              setProgressStalled(false);
              setLastProgressUpdate(null);
              return;
            }
            
            if (data.message && data.message.toLowerCase().startsWith("error:")) {
              alert(data.message);
            }
            
            // Simple progress handling like the working version
            if (data.progress !== undefined || data.message) {
              // Only show progress bar if actually processing something
              if (!data.is_done && (data.progress > 0 || data.message)) {
                if (!isSyncing) setIsSyncing(true);
              }
              
              setProgress(data.progress || 0);
              setProgressMessage(data.message || '');
              setLastProgressUpdate(Date.now());
              setProgressStalled(false);
            }
            
            if (data.is_done) {
              // Hide progress bar after completion (like working version)
              setTimeout(() => {
                if (!mounted) return;
                setRefreshTrigger(prev => !prev);
                setIsSyncing(false);
                setActiveTaskId(null);
                setActiveTaskCount(0);
                setProgress(0);
                setProgressMessage('');
                setProgressStalled(false);
                setLastProgressUpdate(null);
                setHasReceivedProgressEvent(false);
                setForceShowProgress(false);
                setCompletedTaskCount(0);
              }, 1000); // 1 second delay like working version
            }
          } catch (error) {
            console.error('Error parsing SSE message:', error, 'Raw data:', event.data);
          }
        },
          onerror(err) {
            if (!mounted) return;
            console.error('SSE Error:', err);
            
            // Only clear progress state if we haven't received any progress events yet
            // This prevents clearing valid progress due to temporary connection issues
            if (!hasReceivedProgressEvent) {
              console.log('SSE: No progress events received yet, safe to handle connection errors');
              
              if (retryCount < maxRetries) {
                retryCount++;
                
                // Exponential backoff for retries
                const retryDelay = Math.min(1000 * Math.pow(2, retryCount), 10000);
                console.log(`SSE: Retrying connection in ${retryDelay}ms (attempt ${retryCount}/${maxRetries})`);
                
                setTimeout(() => {
                  if (mounted && currentUser) {
                    connectSSE(); // Retry the connection
                  }
                }, retryDelay);
              } else {
                // Max retries exceeded, clear everything
                console.log('SSE: Max retries exceeded, clearing progress state');
                setIsSyncing(false);
                setProgress(0);
                setProgressMessage('');
                setProgressStalled(false);
                setLastProgressUpdate(null);
                setHasReceivedProgressEvent(false);
                setForceShowProgress(false);
              }
            } else {
              // We've received progress events, so preserve the current state
              // and just retry the connection without clearing progress
              console.log('SSE: Progress events received, preserving state during reconnection');
              
              if (retryCount < maxRetries) {
                retryCount++;
                const retryDelay = Math.min(1000 * Math.pow(2, retryCount), 10000);
                
                setTimeout(() => {
                  if (mounted && currentUser) {
                    connectSSE(); // Retry the connection
                  }
                }, retryDelay);
              }
            }
            
            // Don't throw the error to allow for reconnection
            if (err && err.message !== 'User abort') {
              console.warn('SSE connection error (will retry):', err);
            }
          }
        });
      };
      
      // Start the initial connection
      connectSSE();
      
      return () => {
        mounted = false;
        abortController.abort();
      };
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentUser, notificationDismissed]); // Removed unnecessary dependencies

  useEffect(() => { 
    const savedTheme = localStorage.getItem('theme') || 'dark'; 
    document.body.className = savedTheme;
    
    // Load focus mode history from localStorage
    const storedFocusHistory = localStorage.getItem('focusModeHistory');
    if (storedFocusHistory) {
      try {
        const history = JSON.parse(storedFocusHistory);
        setFocusModeHistory(history);
      } catch (e) {
        console.error('Failed to parse focus mode history:', e);
      }
    }
  }, []);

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
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
          activeView={location.pathname}
          onViewChange={handleViewChange}
          onSignOut={handleSignOut}
          pendingUpdateCount={pendingUpdateCount}
          onShowProfile={() => setShowUserProfile(true)}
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
      
      {/* Navigation Controls - Arrow navigation bar */}
      {currentUser && !location.pathname.startsWith('/shared/') && (
        <NavigationControls currentUser={currentUser} />
      )}
      
      {/* Main Content Container */}
      <div className={`main-app-container ${location.pathname === '/chat' ? 'chat-view' : ''} ${!currentUser ? 'no-user' : ''}`}>
        {/* Sign In Button for non-authenticated users */}
        {!currentUser && !isAuthLoading && location.pathname !== '/login' && location.pathname !== '/forgot-password' && location.pathname !== '/reset-password' && !location.pathname.startsWith('/share/') && (
          <div className="login-prompt-container">
            <button 
              className="btn-signin-prompt"
              onClick={() => navigate('/login')}
            >
              Sign In to Continue
            </button>
          </div>
        )}
        
        {/* Content Area */}
        <div className="content-area">
          {/* Progress Bar */}
          {isSyncing && (
            <div className="progress-container-top">
              <div className="progress-header">
                <div className="progress-message">{progressMessage || 'Initializing...'}</div>
                <button onClick={handleStopSync} className="button-stop-sync">Stop</button>
              </div>
              <div className="progress-bar-outer">
                <div 
                  className={`progress-bar-inner ${progressStalled ? 'stalled' : ''} ${progress === 0 ? 'initializing' : ''}`} 
                  style={{ 
                    width: progress === 0 ? '100%' : `${progress}%`,
                    transition: progressStalled ? 'none' : 'width 0.5s cubic-bezier(0.4, 0, 0.2, 1)',
                    opacity: progress === 0 ? 0.3 : 1
                  }}
                >
                  {progress > 0 ? `${Math.round(progress)}%` : ''}
                </div>
              </div>
            </div>
          )}
          
          
          <div className="main-content-area">
        {/* Routes */}
        <Routes>
          {/* Auth Routes */}
          <Route path="/login" element={<Login />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/share/:shareId" element={<ShareViewer />} />
          
          {/* Protected Routes - Handle loading state and authentication */}
          {isAuthLoading ? (
            // Show loading spinner while checking authentication
            <Route path="*" element={
              <div style={{ 
                display: 'flex', 
                justifyContent: 'center', 
                alignItems: 'center', 
                height: '100vh',
                color: 'white',
                fontSize: '18px'
              }}>
                Loading...
              </div>
            } />
          ) : !currentUser ? (
            // Only redirect to login if not loading AND no user
            <Route path="*" element={<Navigate to="/login" replace />} />
          ) : (
            <>
              {/* Dashboard as the default route */}
              <Route path="/" element={<Dashboard currentUser={currentUser} />} />
              
              {/* Main Application Routes */}
              <Route path="/chat" element={<ChatApp />} />
              
              <Route path="/connections" element={
                <ConnectionsDashboard 
                  currentUser={currentUser} 
                  setIsSyncing={setIsSyncing} 
                  refreshTrigger={refreshTrigger}
                  setActiveTaskId={setActiveTaskId}
                  setActiveTaskCount={setActiveTaskCount}
                />
              } />
              
              <Route path="/email" element={
                <PermissionGate 
                  requiredService="gmail" 
                  serviceName="Gmail"
                  onConnect={() => setShowUserProfile(true)}
                >
                  <EmailExplorer 
                    currentUser={currentUser} 
                    setIsSyncing={setIsSyncing} 
                    refreshTrigger={refreshTrigger}
                  />
                </PermissionGate>
              } />
              
              <Route path="/drive/google" element={
                <PermissionGate 
                  requiredService="google_drive" 
                  serviceName="Drive Management"
                  onConnect={() => setShowUserProfile(true)}
                >
                  <DriveManagement 
                    currentUser={currentUser} 
                    setIsSyncing={setIsSyncing} 
                    setActiveTaskCount={setActiveTaskCount}
                    setCompletedTaskCount={setCompletedTaskCount}
                    refreshTrigger={refreshTrigger} 
                    setRefreshTrigger={setRefreshTrigger}
                    initialTab={initialDriveTab} 
                  />
                </PermissionGate>
              } />
              
              <Route path="/drive/onedrive" element={
                <PermissionGate 
                  requiredService="onedrive" 
                  serviceName="OneDrive Management"
                  onConnect={() => setShowUserProfile(true)}
                >
                  <OneDriveManagement 
                    currentUser={currentUser} 
                    setIsSyncing={setIsSyncing} 
                    setActiveTaskCount={setActiveTaskCount}
                    setCompletedTaskCount={setCompletedTaskCount}
                    refreshTrigger={refreshTrigger} 
                    setRefreshTrigger={setRefreshTrigger}
                    initialTab={initialDriveTab} 
                  />
                </PermissionGate>
              } />
              
              <Route path="/explorer" element={
                <ExplorerView onTagClick={handleTagSearch} />
              } />
              
              {/* Catch all - redirect to chat */}
              <Route path="*" element={<Navigate to="/chat" replace />} />
            </>
          )}
        </Routes>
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
      
      {/* User Profile Modal */}
      {showUserProfile && currentUser && (
        <UserProfile
          currentUser={currentUser}
          onClose={() => setShowUserProfile(false)}
        />
      )}
      
      {/* Focus Mode Manager */}
      {showFocusManager && (
        <FocusModeManager
          isOpen={showFocusManager}
          onClose={() => setShowFocusManager(false)}
          currentUser={currentUser}
          activeFiles={activeFiles}
          chatSessions={chatSessions}  // Pass chat sessions for focus history
          onAddFiles={(files) => setActiveFiles(prev => [...prev, ...files])}
          onRemoveFiles={(files) => {
            const fileIds = files.map(f => f.google_file_id || f.fileName);
            setActiveFiles(prev => prev.filter(f => !fileIds.includes(f.google_file_id || f.fileName)));
          }}
          onLoadTemplate={handleLoadFocusTemplate}
        />
      )}
      
      {/* Update Notification Popup */}
      <UpdateNotification
        pendingUpdates={pendingUpdates}
        isVisible={showUpdateNotification}
        onClose={handleDismissNotification}
        onViewDetails={handleRedirectToUpdates}
        autoHideDelay={15000}
      />
    </div>
  );
}

export default App;

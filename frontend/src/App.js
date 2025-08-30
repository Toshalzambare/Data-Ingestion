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
import { fetchEventSource } from '@microsoft/fetch-event-source';
import DriveManagement from './DriveManagement';
function App() {
  const location = useLocation();
  
  // --- Global State (MUST be declared before any returns) ---
  const [messages, setMessages] = useState(() => {
    const saved = localStorage.getItem('chatHistory');
    try {
      // Safely parse the saved chat history, falling back to default if it's invalid
      return saved ? JSON.parse(saved) : [{ text: "Hello! Please sign in to begin.", sender: 'bot' }];
    } catch (e) {
      console.error("Could not parse chat history from localStorage", e);
      return [{ text: "Hello! Please sign in to begin.", sender: 'bot' }];
    }
  });
  const [citations, setCitations] = useState([]);
  const [input, setInput] = useState('');
  const [currentUser, setCurrentUser] = useState(null);
  const [isSyncing, setIsSyncing] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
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
    for (let i = 0; i <= retries; i++) {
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
          throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        return await response.json();
      } catch (error) {
        if (i === retries) {
          console.error(`API call failed after ${retries + 1} attempts:`, error);
          throw error;
        }
        // Exponential backoff
        await new Promise(resolve => setTimeout(resolve, Math.pow(2, i) * 1000));
      }
    }
  };

  const showErrorNotification = (message, duration = 5000) => {
    setChatError(message);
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
    if (firstUserMessage) {
      // Truncate to reasonable length
      const title = firstUserMessage.text.trim();
      return title.length > 40 ? title.substring(0, 40) + '...' : title;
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

  const saveMessage = useCallback(async (sessionId, messageContent, sender = 'user') => {
    if (!currentUser || !sessionId) return;
    
    try {
      await apiCall(`http://localhost:8000/chats/${sessionId}/messages`, {
        method: 'POST',
        body: JSON.stringify({
          content: messageContent,
          sender: sender,
          message_type: 'text'
        })
      });
    } catch (error) {
      console.error('Failed to save message:', error);
      showErrorNotification('Failed to save message');
    }
  }, [currentUser]);

  const deleteChatSession = useCallback(async (chatId) => {
    if (!currentUser || !chatId) return false;
    
    try {
      await apiCall(`http://localhost:8000/chats/${chatId}`, { method: 'DELETE' });
      setChatSessions(prev => prev.filter(chat => chat.id !== chatId));
      return true;
    } catch (error) {
      console.error('Failed to delete chat session:', error);
      showErrorNotification('Failed to delete chat session');
      return false;
    }
  }, [currentUser]);

  const loadChatSession = useCallback(async (chatId) => {
    if (!currentUser || !chatId) return null;
    
    try {
      const data = await apiCall(`http://localhost:8000/chats/${chatId}`);
      return {
        ...data,
        messages: data.messages || []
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
    if (!currentChatId || messages.length <= 1) return; // Don't save empty chats
    
    const chatData = {
      id: currentChatId,
      title: generateChatTitle(messages),
      is_focus_mode: isFocusMode,
      focus_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : []
    };

    const savedSessionId = await saveChatSession(chatData);
    
    // If we got a new ID from the backend, update our current chat ID
    if (savedSessionId && savedSessionId !== currentChatId) {
      setCurrentChatId(savedSessionId);
      setActiveChatId(savedSessionId);
    }
    
    // Don't save individual messages here - they're saved in handleSend
    // This function is primarily for saving session metadata
    
    // Update local state
    setChatSessions(prev => {
      const finalId = savedSessionId || currentChatId;
      const existing = prev.find(chat => chat.id === currentChatId || chat.id === finalId);
      const updatedChat = {
        ...chatData,
        id: finalId,
        messages: messages,
        created_at: existing?.created_at || new Date().toISOString(),
        updated_at: new Date().toISOString()
      };
      
      if (existing) {
        return prev.map(chat => (chat.id === currentChatId || chat.id === finalId) ? updatedChat : chat);
      } else {
        return [updatedChat, ...prev];
      }
    });
    
    return savedSessionId || currentChatId;
  }, [currentChatId, messages, isFocusMode, activeFiles, saveChatSession]);

  // --- Global Handlers & Functions ---
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  const addFileToFocus = (file) => {
    // Avoid adding duplicate files
    if (!activeFiles.some(f => (f.google_file_id || f.fileName) === (file.google_file_id || file.fileName))) {
      setActiveFiles(prev => [...prev, file]);
    }
  };

  const removeFileFromFocus = (file) => {
    setActiveFiles(prev => prev.filter(f => (f.google_file_id || f.fileName) !== (file.google_file_id || file.fileName)));
  };

  const toggleFocusMode = () => {
    setIsFocusMode(prev => !prev);
    // Clear the chat for a clean slate when entering or exiting focus mode
    setMessages([{ text: `Focus mode ${!isFocusMode ? 'activated' : 'deactivated'}.`, sender: 'bot' }]);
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
    
    // Create new chat with current focus mode settings
    const newChatId = generateChatId();
    setCurrentChatId(newChatId);
    setActiveChatId(newChatId);
    setIsFocusMode(true);
    // Keep the same activeFiles
    setMessages([{ 
      text: `New chat started with focus mode using ${activeFiles.length} file${activeFiles.length > 1 ? 's' : ''}. Ask me anything about these files.`, 
      sender: 'bot' 
    }]);
    setCitations([]);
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
    setShareChat(chatToShare);
    setShowShareModal(true);
  };

  const handleExportChat = (chat = null) => {
    const chatToExport = chat || chatSessions.find(c => c.id === activeChatId);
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

    const userMessage = { text: searchQuery, sender: 'user' };
    const history = messages.slice(-4);
    
    setMessages(prev => [...prev, userMessage]);
    setInput(''); // Always clear the input box
    setIsLoading(true); // Start loading animation
    
    // Create/update the session first, then save the user message
    let sessionId = currentChatId;
    if (currentUser && currentChatId && currentChatId.startsWith('chat_')) {
      // This is a new session that hasn't been saved yet
      const tempSession = {
        id: currentChatId,
        title: generateChatTitle([...messages, userMessage]),
        is_focus_mode: isFocusMode,
        focus_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : []
      };
      sessionId = await saveChatSession(tempSession);
      if (sessionId && sessionId !== currentChatId) {
        setCurrentChatId(sessionId);
        setActiveChatId(sessionId);
      }
    }
    
    // Save the user message
    if (sessionId && currentUser && typeof sessionId === 'number') {
      await saveMessage(sessionId, searchQuery, 'user');
    }

    try {
      const response = await fetch('http://localhost:8000/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          question: searchQuery, // Use the versatile searchQuery variable
          chat_history: history,
          active_files: isFocusMode ? activeFiles.map(f => f.google_file_id || f.fileName) : [] 
        }),
        credentials: 'include'
      });

      if (!response.ok) throw new Error('Network response was not ok');
      const data = await response.json();
      
      setIsLoading(false); // Stop loading animation
      const botMessage = { text: data.answer, sender: 'bot' };
      setMessages(prev => [...prev, botMessage]);
      
      // Save the bot response
      if (sessionId && currentUser && typeof sessionId === 'number') {
        await saveMessage(sessionId, data.answer, 'bot');
      }

      if (data.results && data.results.length > 0) {
        // ... (This citation processing logic is the same as in your file)
        const groupedCitations = data.results.reduce((acc, doc) => {
          const fileName = doc.metadata.file_name;
          if (!acc[fileName]) {
            acc[fileName] = { fileName: doc.metadata.file_name, sourceUrl: doc.metadata.source, chunks: [] };
          }
          acc[fileName].chunks.push(doc);
          return acc;
        }, {});
        setCitations(Object.values(groupedCitations));
      } else {
        setCitations([]);
      }
    } catch (error) {
      console.error('Error fetching data:', error);
      setIsLoading(false); // Stop loading on error
      const errorMessage = { text: "Sorry, I encountered an error.", sender: 'bot' };
      setMessages(prev => [...prev, errorMessage]);
      
      // Save the error message  
      if (sessionId && currentUser && typeof sessionId === 'number') {
        await saveMessage(sessionId, "Sorry, I encountered an error.", 'bot');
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
    setMessages([{ text: "Chat history cleared. Ask me a new question!", sender: 'bot' }]);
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
    if (messages.length > 1) {
      await saveCurrentChat();
    }
    
    // Create new chat
    const newChatId = generateChatId();
    setCurrentChatId(newChatId);
    setActiveChatId(newChatId);
    setMessages([{ text: "Hello! Ask me a question about your data.", sender: 'bot' }]);
    setCitations([]);
    
    // Clear focus mode for new chat
    setIsFocusMode(false);
    setActiveFiles([]);
  };

  const handleChatSelect = async (chatId) => {
    // Save current chat before switching
    if (messages.length > 1 && currentChatId !== chatId) {
      await saveCurrentChat();
    }
    
    // Load selected chat
    setIsLoadingChats(true);
    const selectedChat = await loadChatSession(chatId);
    
    if (selectedChat) {
      setCurrentChatId(chatId);
      setActiveChatId(chatId);
      setMessages(selectedChat.messages || [{ text: "Hello! Ask me a question about your data.", sender: 'bot' }]);
      setCitations([]);
      
      // Restore focus mode if it was enabled
      const focusModeRestored = handleRestoreFocusModeFromChat(selectedChat);
      if (!focusModeRestored) {
        setIsFocusMode(false);
        setActiveFiles([]);
      }
    }
    setIsLoadingChats(false);
  };

  const handleDeleteChat = async (chatId) => {
    const success = await deleteChatSession(chatId);
    
    if (success) {
      // If we're deleting the active chat, create a new one
      if (chatId === activeChatId) {
        await handleNewChat();
      }
    }
  };

  const handleRenameChat = async (chatId, newTitle) => {
    const chatToUpdate = chatSessions.find(chat => chat.id === chatId);
    if (chatToUpdate) {
      const updatedChat = {
        ...chatToUpdate,
        title: newTitle
      };
      
      await saveChatSession(updatedChat);
      
      // Update local state
      setChatSessions(prev => prev.map(chat => 
        chat.id === chatId 
          ? { ...chat, title: newTitle, updated_at: new Date().toISOString() }
          : chat
      ));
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
      await apiCall('http://localhost:8000/chats/cleanup', { method: 'DELETE' });
      console.log('Performed automatic chat cleanup');
    } catch (error) {
      console.error('Failed to perform auto cleanup:', error);
    }
  }, [currentUser]);
  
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
          if (data.event === "refresh_ui") {
            setRefreshTrigger(prev => !prev); // This triggers the UI refresh
          }

          if (data.event === "updates_pending") {
            setRefreshTrigger(prev => !prev);
            // Fetch the update details for the notification
            fetch('http://localhost:8000/drive/pending-updates', { credentials: 'include' })
              .then(response => response.json())
              .then(updatesData => {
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
          // Only show progress bar if we're actually processing something
          if (!data.is_done && (data.progress > 0 || data.message)) {
            if (!isSyncing) setIsSyncing(true);
          }
          
          setProgress(data.progress);
          setProgressMessage(data.message);
          
          if (data.is_done) {
            // Always hide the progress bar when a task is done
            setTimeout(() => {
              setRefreshTrigger(prev => !prev);
              setIsSyncing(false);
              setActiveTaskId(null);
              setActiveTaskCount(0);
              setCompletedTaskCount(0);
            }, 1000); // Keep bar visible for 1s for the final message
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
  }, [currentUser, checkCurrentUser, isSyncing, notificationDismissed]);

  useEffect(() => { const savedTheme = localStorage.getItem('theme') || 'dark'; document.body.className = savedTheme; }, []);

  // Auto-save current chat when messages change
  useEffect(() => {
    const timeoutId = setTimeout(() => {
      saveCurrentChat();
    }, 1000); // Debounce saves by 1 second

    return () => clearTimeout(timeoutId);
  }, [saveCurrentChat]);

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
                    const isLastUserMessage = msg.sender === 'user' && 
                      index === messages.findLastIndex(m => m.sender === 'user');
                    const showReuseButton = isLastUserMessage && !isFocusMode && activeFiles.length > 0;
                    
                    return (
                      <div key={index} className={`message ${msg.sender}`}>
                        <p>{msg.text}</p>
                        {showReuseButton && (
                          <div className="message-actions">
                            <button 
                              onClick={handleReuseCurrentFocusMode}
                              className="message-action-button"
                              title="Start new chat with current focus files"
                            >
                              🔄 Re-use Focus Mode
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                  {isLoading && (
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
                <div className="panel-header">
                  <h2>Citations</h2>
                  <div className="citation-header-buttons">
                    <div className="citation-actions-group">
                      {citations.length > 0 && activeFiles.length > 0 && (
                        <button 
                          onClick={handleReuseCurrentFocusMode} 
                          className="button-focus-reuse" 
                          title="Re-use current focus mode in new chat"
                        >
                          🔄 Re-use Focus
                        </button>
                      )}
                      <button 
                        onClick={handleOpenFocusManager}
                        className="button-focus-manager"
                        title="Open Focus Mode Manager"
                      >
                        🎯 Manager
                      </button>
                      <button 
                        onClick={() => handleShareChat()}
                        className="button-share"
                        title="Share current chat"
                      >
                        🔗 Share
                      </button>
                      <button 
                        onClick={() => handleExportChat()}
                        className="button-export"
                        title="Export current chat"
                      >
                        📥 Export
                      </button>
                    </div>
                    {citations.length > 0 && (
                      <button onClick={handleClearCitations} className="button-clear" title="Clear Citations">✖</button>
                    )}
                  </div>
                </div>
                <div className="citations-area">
                  {citations.map((sourceGroup, index) => (
                    <div key={index} className="source-card">
                      <div className="source-card-header"> 
                        <h4>{sourceGroup.fileName}</h4>
                        <button onClick={() => addFileToFocus(sourceGroup)} className="button-pin" title="Add to Focus Context">📌</button>
                      </div>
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
                        {sourceGroup.sourceUrl && sourceGroup.sourceUrl.startsWith('https://mail.google.com') ? (
                        <a href={sourceGroup.sourceUrl} target="_blank" rel="noopener noreferrer" className="button-secondary">Open in Gmail</a>
                        ) : (
                          <a href={sourceGroup.sourceUrl} target="_blank" rel="noopener noreferrer" className="button-secondary">Download</a>
                        )}
                        <button onClick={() => handleDeleteFromCitation(sourceGroup)} className="button-delete">Delete</button>
                      </div>
                    </div>
                  ))}
                </div>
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
      
      {/* Update Notification Popup - Fixed to show at bottom left */}
      {showUpdateNotification && pendingUpdateCount > 0 && !notificationDismissed && (
        <div className="update-notification-popup">
          <div className="notification-content">
            <button onClick={handleDismissNotification} className="notification-close">×</button>
            <div className="notification-text">
              <strong>Drive Updates</strong>
              <p>{pendingUpdateCount} pending file update{pendingUpdateCount > 1 ? 's' : ''} from Google Drive</p>
            </div>
            <div className="notification-actions">
              <button onClick={handleRedirectToUpdates} className="notification-btn-primary">
                Review
              </button>
              <button onClick={handleDismissNotification} className="notification-btn-secondary">
                Dismiss
              </button>
            </div>
          </div>
        </div>
      )}
      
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

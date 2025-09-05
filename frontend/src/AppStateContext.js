import React, { createContext, useContext, useState, useEffect } from 'react';

// Create the context
const AppStateContext = createContext();

// Custom hook to use the app state
export const useAppState = () => {
  const context = useContext(AppStateContext);
  if (!context) {
    throw new Error('useAppState must be used within AppStateProvider');
  }
  return context;
};

// Provider component
export const AppStateProvider = ({ children }) => {
  // Preserve state between route changes
  const [appState, setAppState] = useState(() => {
    // Load from sessionStorage if available
    const saved = sessionStorage.getItem('appState');
    if (saved) {
      try {
        return JSON.parse(saved);
      } catch (e) {
        console.error('Failed to parse saved state:', e);
      }
    }
    return {
      syncProgress: 0,
      syncMessage: '',
      isSyncing: false,
      pendingUpdateCount: 0,
      activeFiles: [],
      isFocusMode: false,
      focusModeHistory: [],
      driveTab: 'selection',
      chatSessions: [],
      currentChatId: null,
      messages: []
    };
  });

  // Save state to sessionStorage whenever it changes
  useEffect(() => {
    sessionStorage.setItem('appState', JSON.stringify(appState));
  }, [appState]);

  // Update specific state values
  const updateState = (key, value) => {
    setAppState(prev => ({
      ...prev,
      [key]: value
    }));
  };

  // Batch update multiple state values
  const batchUpdateState = (updates) => {
    setAppState(prev => ({
      ...prev,
      ...updates
    }));
  };

  // Clear all state
  const clearState = () => {
    sessionStorage.removeItem('appState');
    setAppState({
      syncProgress: 0,
      syncMessage: '',
      isSyncing: false,
      pendingUpdateCount: 0,
      activeFiles: [],
      isFocusMode: false,
      focusModeHistory: [],
      driveTab: 'selection',
      chatSessions: [],
      currentChatId: null,
      messages: []
    });
  };

  const value = {
    appState,
    updateState,
    batchUpdateState,
    clearState
  };

  return (
    <AppStateContext.Provider value={value}>
      {children}
    </AppStateContext.Provider>
  );
};
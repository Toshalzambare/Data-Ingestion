import React, { useEffect, useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import './NavigationControls.css';

const NavigationControls = ({ currentUser }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const [canGoBack, setCanGoBack] = useState(false);
  // eslint-disable-next-line no-unused-vars
  const [canGoForward, setCanGoForward] = useState(false);
  const [currentPath, setCurrentPath] = useState('');

  // Map paths to readable names
  const pathNames = {
    '/': 'Dashboard',
    '/chat': 'Chat',
    '/connections': 'Data Source',
    '/email': 'Email',
    '/drive/google': 'Google Drive',
    '/drive/onedrive': 'OneDrive',
    '/explorer': 'Explorer',
    '/settings': 'Settings',
    '/profile': 'Profile'
  };

  useEffect(() => {
    // Update current path display
    const path = location.pathname;
    setCurrentPath(pathNames[path] || 'Dashboard');

    // Check if browser can navigate back/forward
    setCanGoBack(window.history.length > 1);
    // Note: There's no reliable way to check if we can go forward in browser history
    // This is a limitation of the browser API for security reasons
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location]);

  // Keyboard shortcuts for navigation
  useEffect(() => {
    const handleKeyPress = (e) => {
      // Alt + Left Arrow for back
      if (e.altKey && e.key === 'ArrowLeft' && canGoBack) {
        handleGoBack();
      }
      // Alt + Right Arrow for forward
      if (e.altKey && e.key === 'ArrowRight') {
        handleGoForward();
      }
      // Alt + H for home
      if (e.altKey && e.key.toLowerCase() === 'h') {
        navigate('/');
      }
    };

    window.addEventListener('keydown', handleKeyPress);
    return () => window.removeEventListener('keydown', handleKeyPress);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canGoBack, navigate]);

  const handleGoBack = () => {
    navigate(-1);
  };

  const handleGoForward = () => {
    navigate(1);
  };

  const handleGoHome = () => {
    navigate('/');
  };

  // Don't show navigation controls if user is not logged in
  if (!currentUser) {
    return null;
  }

  // Don't show on login/auth pages
  if (location.pathname.includes('/login') || 
      location.pathname.includes('/forgot-password') || 
      location.pathname.includes('/reset-password')) {
    return null;
  }

  return (
    <div className="navigation-controls">
      <div className="nav-controls-left">
        <button 
          className="nav-control-btn"
          onClick={handleGoBack}
          disabled={!canGoBack}
          title="Go Back (Alt + ←)"
          aria-label="Go back"
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 19l-7-7 7-7" />
          </svg>
        </button>
        
        <button 
          className="nav-control-btn"
          onClick={handleGoForward}
          title="Go Forward (Alt + →)"
          aria-label="Go forward"
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 5l7 7-7 7" />
          </svg>
        </button>

        <button 
          className="nav-control-btn nav-home-btn"
          onClick={handleGoHome}
          title="Go to Dashboard (Alt + H)"
          aria-label="Go to dashboard"
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" 
              d="M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2z" />
            <polyline points="9 22 9 12 15 12 15 22" />
          </svg>
        </button>
      </div>

      <div className="nav-breadcrumb">
        <span className="breadcrumb-item">{currentPath}</span>
      </div>

      <div className="nav-controls-right">
        {/* Quick navigation buttons */}
        <button 
          className="nav-quick-btn"
          onClick={() => navigate('/chat')}
          title="Chat"
          aria-label="Go to chat"
        >
          💬
        </button>
        <button 
          className="nav-quick-btn"
          onClick={() => navigate('/connections')}
          title="Connections"
          aria-label="Go to connections"
        >
          🔗
        </button>
        <button 
          className="nav-quick-btn"
          onClick={() => navigate('/explorer')}
          title="Explorer"
          aria-label="Go to explorer"
        >
          🔍
        </button>
      </div>
    </div>
  );
};

export default NavigationControls;
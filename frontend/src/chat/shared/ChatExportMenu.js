import React, { useState } from 'react';
import { API_BASE_URL } from '../../config/api';
import './ChatExportMenu.css';

const ChatExportMenu = ({ sessionId, sessionTitle, messages, citations, onShare }) => {
  const [showMenu, setShowMenu] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [shareLink, setShareLink] = useState(null);

  const handleExportMarkdown = async () => {
    try {
      setExporting(true);
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/sessions/${sessionId}/export`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ format: 'markdown' })
      });

      if (!response.ok) throw new Error('Export failed');
      
      // Get text content and create blob from it
      const text = await response.text();
      const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${sessionTitle.replace(/[^a-z0-9]/gi, '_')}.md`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Export failed:', error);
      alert('Failed to export chat');
    } finally {
      setExporting(false);
      setShowMenu(false);
    }
  };

  const handleExportPDF = async () => {
    try {
      setExporting(true);
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/sessions/${sessionId}/export`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ format: 'pdf' })
      });

      if (!response.ok) throw new Error('Export failed');
      
      // PDF export returns HTML, so handle as text
      const text = await response.text();
      const blob = new Blob([text], { type: 'text/html;charset=utf-8' });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${sessionTitle.replace(/[^a-z0-9]/gi, '_')}.html`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Export failed:', error);
      alert('Failed to export chat as PDF. Please save the HTML and print to PDF.');
    } finally {
      setExporting(false);
      setShowMenu(false);
    }
  };

  const handleExportJSON = async () => {
    try {
      setExporting(true);
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/sessions/${sessionId}/export`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          format: 'json',
          include_metadata: true,
          include_citations: true
        })
      });

      if (!response.ok) throw new Error('Export failed');
      
      // Get text content and create blob from it
      const text = await response.text();
      const blob = new Blob([text], { type: 'application/json;charset=utf-8' });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${sessionTitle.replace(/[^a-z0-9]/gi, '_')}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Export failed:', error);
      alert('Failed to export chat as JSON');
    } finally {
      setExporting(false);
      setShowMenu(false);
    }
  };

  const handleShare = async () => {
    try {
      setExporting(true);
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/sessions/${sessionId}/share`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          title: sessionTitle,
          description: `Shared chat session: ${sessionTitle}`,
          expires_in_hours: 168 // 7 days
        })
      });

      if (!response.ok) throw new Error('Share failed');
      
      const data = await response.json();
      const fullLink = `${window.location.origin}/shared/${data.share_token}`;
      
      // Copy to clipboard
      await navigator.clipboard.writeText(fullLink);
      setShareLink(fullLink);
      
      if (onShare) {
        onShare(fullLink);
      }
      
      // Show success message
      setTimeout(() => {
        setShareLink(null);
      }, 5000);
    } catch (error) {
      console.error('Share failed:', error);
      alert('Failed to share chat');
    } finally {
      setExporting(false);
    }
  };

  const handleCopyMessages = () => {
    const text = messages.map(m => 
      `${m.sender === 'user' ? 'You' : 'Assistant'}: ${m.content}`
    ).join('\n\n');
    
    navigator.clipboard.writeText(text);
    setShowMenu(false);
  };

  return (
    <div className="chat-export-menu">
      <button 
        className="export-menu-trigger"
        onClick={() => setShowMenu(!showMenu)}
        disabled={exporting}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
            d="M12 5v.01M12 12v.01M12 19v.01M12 6a1 1 0 110-2 1 1 0 010 2zm0 7a1 1 0 110-2 1 1 0 010 2zm0 7a1 1 0 110-2 1 1 0 010 2z" />
        </svg>
      </button>

      {showMenu && (
        <div className="export-menu-dropdown">
          <div className="export-menu-header">Export & Share</div>
          
          <button 
            className="export-menu-item"
            onClick={handleExportMarkdown}
            disabled={exporting}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
            </svg>
            Export as Markdown
          </button>
          
          <button 
            className="export-menu-item"
            onClick={handleExportPDF}
            disabled={exporting}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
            </svg>
            Export as HTML
          </button>
          
          <button 
            className="export-menu-item"
            onClick={handleExportJSON}
            disabled={exporting}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M8 7H5a2 2 0 00-2 2v9a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-3m-1 4l-3 3m0 0l-3-3m3 3V2" />
            </svg>
            Export as JSON
          </button>
          
          <button 
            className="export-menu-item"
            onClick={handleCopyMessages}
            disabled={exporting}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
            </svg>
            Copy Messages
          </button>
          
          <div className="export-menu-divider"></div>
          
          <button 
            className="export-menu-item share"
            onClick={handleShare}
            disabled={exporting}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M8.684 13.342C8.886 12.938 9 12.482 9 12c0-.482-.114-.938-.316-1.342m0 2.684a3 3 0 110-2.684m9 9.032a3 3 0 11-5.367 2.36L8.684 13.342m0 0L5.367 6.64A3 3 0 1110.683 4.64l2.633 6.7m0 0l2.633 6.7M16 12a3 3 0 11-6 0 3 3 0 016 0z" />
            </svg>
            Share Chat
          </button>
        </div>
      )}

      {shareLink && (
        <div className="share-success">
          <span>Link copied to clipboard!</span>
          <button onClick={() => setShareLink(null)}>×</button>
        </div>
      )}

      {exporting && (
        <div className="export-loading">
          <div className="export-spinner"></div>
        </div>
      )}
    </div>
  );
};

export default ChatExportMenu;
import React, { useState, useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { API_BASE_URL } from './config/api';
import './ShareViewer.css';

const ShareViewer = () => {
  const { shareToken } = useParams();
  const [shareData, setShareData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [password, setPassword] = useState('');
  const [requiresPassword, setRequiresPassword] = useState(false);
  const [comments, setComments] = useState([]);
  const [newComment, setNewComment] = useState({
    author_name: '',
    content: '',
    author_email: ''
  });
  const [submittingComment, setSubmittingComment] = useState(false);

  useEffect(() => {
    if (shareToken) {
      fetchSharedChat();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shareToken]);

  const fetchSharedChat = async (passwordAttempt = null) => {
    setLoading(true);
    setError(null);
    
    try {
      const url = new URL(`${API_BASE_URL}/shared/${shareToken}`);
      if (passwordAttempt) {
        url.searchParams.append('password', passwordAttempt);
      }
      
      const response = await fetch(url, {
        headers: {
          'Accept': 'application/json'
        }
      });
      
      if (response.status === 401) {
        setRequiresPassword(true);
        setLoading(false);
        return;
      }
      
      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Failed to load shared chat');
      }
      
      const data = await response.json();
      setShareData(data);
      setRequiresPassword(false);
      
      // Load comments if allowed
      if (data.allow_comments) {
        // Comments are included in the share data
        setComments(data.comments || []);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handlePasswordSubmit = (e) => {
    e.preventDefault();
    if (password) {
      fetchSharedChat(password);
    }
  };

  const handleCommentSubmit = async (e) => {
    e.preventDefault();
    
    if (!newComment.author_name || !newComment.content) {
      alert('Please provide your name and comment');
      return;
    }
    
    setSubmittingComment(true);
    
    try {
      const response = await fetch(`${API_BASE_URL}/shared/${shareToken}/comments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newComment)
      });
      
      if (!response.ok) {
        throw new Error('Failed to post comment');
      }
      
      const comment = await response.json();
      setComments([...comments, comment]);
      setNewComment({ author_name: '', content: '', author_email: '' });
      alert('Comment posted successfully!');
    } catch (err) {
      alert('Failed to post comment. Please try again.');
    } finally {
      setSubmittingComment(false);
    }
  };

  const formatTimestamp = (timestamp) => {
    return new Date(timestamp).toLocaleString();
  };

  const renderMessage = (message) => {
    return (
      <div key={message.id} className={`message ${message.sender}`}>
        <div className="message-header">
          <span className="message-sender">
            {message.sender === 'user' ? 'User' : 'Assistant'}
          </span>
          <span className="message-timestamp">
            {formatTimestamp(message.timestamp)}
          </span>
        </div>
        <div className="message-content">
          {message.content.split('\n').map((line, i) => (
            <React.Fragment key={i}>
              {line}
              {i < message.content.split('\n').length - 1 && <br />}
            </React.Fragment>
          ))}
        </div>
        {message.citations && message.citations.length > 0 && (
          <div className="message-citations">
            <div className="citations-header">Sources:</div>
            {message.citations.map((citation, idx) => (
              <div key={citation.id || idx} className="citation-item">
                <span className="citation-name">{citation.file_name}</span>
                {citation.chunk_content && (
                  <div className="citation-preview">{citation.chunk_content}</div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    );
  };

  if (loading) {
    return (
      <div className="share-viewer-container">
        <div className="loading-state">
          <div className="spinner"></div>
          <p>Loading shared chat...</p>
        </div>
      </div>
    );
  }

  if (requiresPassword) {
    return (
      <div className="share-viewer-container">
        <div className="password-prompt">
          <h2>Password Required</h2>
          <p>This shared chat is password protected.</p>
          <form onSubmit={handlePasswordSubmit}>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="password-input"
              autoFocus
            />
            <button type="submit" className="password-submit">
              Access Chat
            </button>
          </form>
          {error && <div className="error-message">{error}</div>}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="share-viewer-container">
        <div className="error-state">
          <h2>Error</h2>
          <p>{error}</p>
          <button onClick={() => window.location.reload()} className="retry-button">
            Try Again
          </button>
        </div>
      </div>
    );
  }

  if (!shareData) {
    return (
      <div className="share-viewer-container">
        <div className="error-state">
          <h2>Chat Not Found</h2>
          <p>The shared chat could not be found or may have expired.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="share-viewer-container">
      <div className="share-viewer-header">
        <div className="share-info">
          <h1>{shareData.title}</h1>
          {shareData.description && (
            <p className="share-description">{shareData.description}</p>
          )}
          <div className="share-metadata">
            <span>Shared on {formatTimestamp(shareData.chat_session.created_at)}</span>
            {shareData.views_remaining && (
              <span className="views-remaining">
                {shareData.views_remaining} views remaining
              </span>
            )}
          </div>
        </div>
        <div className="share-actions">
          <button 
            onClick={() => window.print()} 
            className="action-button print"
          >
            Print
          </button>
        </div>
      </div>

      <div className="share-viewer-content">
        <div className="chat-messages">
          <h2>{shareData.chat_session.title}</h2>
          <div className="messages-list">
            {shareData.chat_session.messages.map(renderMessage)}
          </div>
        </div>

        {shareData.allow_comments && (
          <div className="comments-section">
            <h3>Comments</h3>
            
            <div className="comments-list">
              {comments.length === 0 ? (
                <p className="no-comments">No comments yet. Be the first to comment!</p>
              ) : (
                comments.map(comment => (
                  <div key={comment.id} className="comment">
                    <div className="comment-header">
                      <strong>{comment.author_name}</strong>
                      <span className="comment-date">
                        {formatTimestamp(comment.created_at)}
                      </span>
                    </div>
                    <div className="comment-content">{comment.content}</div>
                  </div>
                ))
              )}
            </div>

            <form onSubmit={handleCommentSubmit} className="comment-form">
              <h4>Add a Comment</h4>
              <input
                type="text"
                value={newComment.author_name}
                onChange={(e) => setNewComment({...newComment, author_name: e.target.value})}
                placeholder="Your name (required)"
                className="comment-input"
                required
              />
              <input
                type="email"
                value={newComment.author_email}
                onChange={(e) => setNewComment({...newComment, author_email: e.target.value})}
                placeholder="Your email (optional)"
                className="comment-input"
              />
              <textarea
                value={newComment.content}
                onChange={(e) => setNewComment({...newComment, content: e.target.value})}
                placeholder="Your comment (required)"
                className="comment-textarea"
                rows="4"
                required
              />
              <button 
                type="submit" 
                className="comment-submit"
                disabled={submittingComment}
              >
                {submittingComment ? 'Posting...' : 'Post Comment'}
              </button>
            </form>
          </div>
        )}
      </div>

      <div className="share-viewer-footer">
        <p>Powered by Claude Code Knowledge Hub</p>
      </div>
    </div>
  );
};

export default ShareViewer;
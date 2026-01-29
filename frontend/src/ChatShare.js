import React, { useState, useEffect, useCallback } from 'react';
import { API_BASE_URL } from './config/api';
import './ChatShare.css';

const ChatShare = ({ isOpen, onClose, chatData, onShareSuccess }) => {
  const [shareOptions, setShareOptions] = useState({
    title: '',
    description: '',
    expiresInHours: 168, // 7 days default
    maxViews: null,
    allowComments: false,
    requirePassword: false,
    password: '',
    allowedEmails: []
  });
  const [shareLink, setShareLink] = useState('');
  const [existingShares, setExistingShares] = useState([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [showQR, setShowQR] = useState(false);
  const [qrCodeData, setQrCodeData] = useState('');
  const [copyStatus, setCopyStatus] = useState('');
  const [activeTab, setActiveTab] = useState('new'); // 'new' or 'existing'

  const fetchExistingShares = useCallback(async () => {
    if (!chatData?.id) return;
    
    try {
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/sessions/${chatData.id}/shares`, {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setExistingShares(data.share_links || []);
      }
    } catch (error) {
      console.error('Error fetching existing shares:', error);
    }
  }, [chatData?.id]);

  useEffect(() => {
    if (isOpen && chatData?.id) {
      setShareOptions(prev => ({
        ...prev,
        title: chatData.title || 'Shared Chat'
      }));
      fetchExistingShares();
    }
  }, [isOpen, chatData, fetchExistingShares]);

  const generateShareLink = async () => {
    if (!chatData?.id) {
      alert('Chat data not available');
      return;
    }

    console.log('Starting share link generation for chat:', chatData.id);
    setIsGenerating(true);
    
    try {
      const requestBody = {
        title: shareOptions.title || chatData.title || 'Shared Chat',
        description: shareOptions.description,
        expires_in_hours: shareOptions.expiresInHours,
        max_views: shareOptions.maxViews,
        allow_comments: shareOptions.allowComments,
        require_password: shareOptions.requirePassword,
        password: shareOptions.requirePassword ? shareOptions.password : null,
        allowed_emails: shareOptions.allowedEmails.length > 0 ? shareOptions.allowedEmails : null
      };
      
      console.log('Share request body:', requestBody);
      
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/sessions/${chatData.id}/share`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(requestBody)
      });

      console.log('Share response status:', response.status);
      
      if (!response.ok) {
        const errorText = await response.text();
        console.error('Share error response:', errorText);
        throw new Error(`Failed to generate share link: ${errorText}`);
      }

      const data = await response.json();
      console.log('Share response data:', data);
      
      if (data.share_url) {
        setShareLink(data.share_url);
        console.log('Share link set:', data.share_url);
        
        // Generate QR Code data URL for easy mobile sharing
        if (data.share_url.startsWith('http')) {
          generateQRCode(data.share_url);
        }
        
        // Refresh existing shares list
        fetchExistingShares();
        
        if (onShareSuccess) {
          onShareSuccess(data);
        }
      } else {
        console.error('No share URL in response:', data);
        throw new Error('No share URL in response');
      }
    } catch (error) {
      console.error('Error generating share link:', error);
      alert(`Failed to generate share link: ${error.message}`);
      setShareLink(''); // Reset share link on error
    } finally {
      setIsGenerating(false);
    }
  };

  const generateQRCode = async (url) => {
    try {
      // Using a free QR code API
      const qrUrl = `https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=${encodeURIComponent(url)}`;
      setQrCodeData(qrUrl);
    } catch (error) {
      console.error('Error generating QR code:', error);
    }
  };

  const revokeShareLink = async (shareId) => {
    try {
      const response = await fetch(`${API_BASE_URL}/shares/${shareId}`, {
        method: 'DELETE',
        credentials: 'include'
      });
      
      if (response.ok) {
        fetchExistingShares();
        alert('Share link revoked successfully');
      }
    } catch (error) {
      console.error('Error revoking share link:', error);
      alert('Failed to revoke share link');
    }
  };

  const copyToClipboard = async (text = shareLink) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopyStatus('Copied!');
      setTimeout(() => setCopyStatus(''), 2000);
    } catch (error) {
      // Fallback for browsers that don't support clipboard API
      const textArea = document.createElement('textarea');
      textArea.value = text;
      document.body.appendChild(textArea);
      textArea.select();
      document.execCommand('copy');
      document.body.removeChild(textArea);
      setCopyStatus('Copied!');
      setTimeout(() => setCopyStatus(''), 2000);
    }
  };

  const getExpirationOptions = () => [
    { value: 1, label: '1 hour' },
    { value: 24, label: '24 hours' },
    { value: 168, label: '7 days' },
    { value: 720, label: '30 days' },
    { value: null, label: 'Never expire' }
  ];

  const formatExpiration = (hours) => {
    if (!hours) return 'Never';
    if (hours < 24) return `${hours} hour${hours > 1 ? 's' : ''}`;
    const days = Math.floor(hours / 24);
    return `${days} day${days > 1 ? 's' : ''}`;
  };

  if (!isOpen) return null;

  return (
    <div className="chat-share-overlay" onClick={onClose}>
      <div className="chat-share-modal" onClick={(e) => e.stopPropagation()}>
        <div className="chat-share-header">
          <h3>Share Chat: {chatData?.title}</h3>
          <button className="chat-share-close" onClick={onClose}>×</button>
        </div>

        <div className="share-tabs">
          <button 
            className={`tab-button ${activeTab === 'new' ? 'active' : ''}`}
            onClick={() => setActiveTab('new')}
          >
            Create New Share
          </button>
          <button 
            className={`tab-button ${activeTab === 'existing' ? 'active' : ''}`}
            onClick={() => setActiveTab('existing')}
          >
            Existing Shares ({existingShares.length})
          </button>
        </div>

        <div className="chat-share-content">
          {activeTab === 'new' ? (
            !shareLink ? (
              <div className="share-options">
                <div className="option-group">
                  <label className="option-label">
                    <span>Title:</span>
                    <input
                      type="text"
                      value={shareOptions.title}
                      onChange={(e) => setShareOptions(prev => ({ ...prev, title: e.target.value }))}
                      className="option-input"
                      placeholder="Share title"
                    />
                  </label>
                </div>

                <div className="option-group">
                  <label className="option-label">
                    <span>Description:</span>
                    <textarea
                      value={shareOptions.description}
                      onChange={(e) => setShareOptions(prev => ({ ...prev, description: e.target.value }))}
                      className="option-textarea"
                      placeholder="Optional description"
                      rows="2"
                    />
                  </label>
                </div>

                <div className="option-group">
                  <label className="option-label">
                    <span>Expiration:</span>
                    <select 
                      value={shareOptions.expiresInHours || ''} 
                      onChange={(e) => setShareOptions(prev => ({ 
                        ...prev, 
                        expiresInHours: e.target.value ? parseInt(e.target.value) : null 
                      }))}
                      className="option-select"
                    >
                      {getExpirationOptions().map(opt => (
                        <option key={opt.label} value={opt.value || ''}>{opt.label}</option>
                      ))}
                    </select>
                  </label>
                </div>

                <div className="option-group">
                  <label className="option-label">
                    <span>Max Views (optional):</span>
                    <input
                      type="number"
                      value={shareOptions.maxViews || ''}
                      onChange={(e) => setShareOptions(prev => ({ 
                        ...prev, 
                        maxViews: e.target.value ? parseInt(e.target.value) : null 
                      }))}
                      className="option-input"
                      placeholder="Unlimited"
                      min="1"
                    />
                  </label>
                </div>

                <div className="option-group">
                  <label className="option-checkbox">
                    <input
                      type="checkbox"
                      checked={shareOptions.allowComments}
                      onChange={(e) => setShareOptions(prev => ({ ...prev, allowComments: e.target.checked }))}
                    />
                    <span>Allow comments</span>
                  </label>
                </div>

                <div className="option-group">
                  <label className="option-checkbox">
                    <input
                      type="checkbox"
                      checked={shareOptions.requirePassword}
                      onChange={(e) => setShareOptions(prev => ({ ...prev, requirePassword: e.target.checked }))}
                    />
                    <span>Protect with password</span>
                  </label>
                </div>

                {shareOptions.requirePassword && (
                  <div className="option-group">
                    <label className="option-label">
                      <span>Password:</span>
                      <input
                        type="password"
                        value={shareOptions.password}
                        onChange={(e) => setShareOptions(prev => ({ ...prev, password: e.target.value }))}
                        className="option-input"
                        placeholder="Enter password"
                      />
                    </label>
                  </div>
                )}

                <div className="share-summary">
                  <h4>Share Settings:</h4>
                  <ul>
                    <li>Title: {shareOptions.title || 'Not set'}</li>
                    <li>Expires: {formatExpiration(shareOptions.expiresInHours)}</li>
                    <li>Max Views: {shareOptions.maxViews || 'Unlimited'}</li>
                    <li>Comments: {shareOptions.allowComments ? 'Allowed' : 'Not allowed'}</li>
                    <li>Password: {shareOptions.requirePassword ? 'Protected' : 'None'}</li>
                  </ul>
                </div>
              </div>
          ) : (
            <div className="share-result">
              <div className="share-link-container">
                <label>Share Link:</label>
                <div className="share-link-input-group">
                  <input
                    type="text"
                    value={shareLink}
                    readOnly
                    className="share-link-input"
                  />
                  <button 
                    onClick={copyToClipboard}
                    className={`copy-button ${copyStatus ? 'copied' : ''}`}
                  >
                    {copyStatus || '📋 Copy'}
                  </button>
                </div>
              </div>

              <div className="share-actions">
                <button 
                  onClick={() => setShowQR(!showQR)}
                  className="qr-toggle-button"
                >
                  {showQR ? '📱 Hide QR Code' : '📱 Show QR Code'}
                </button>
                
                <button 
                  onClick={() => window.open(shareLink, '_blank')}
                  className="preview-button"
                >
                  🔗 Preview Link
                </button>
              </div>

              {showQR && qrCodeData && (
                <div className="qr-code-container">
                  <h4>Scan with Mobile Device:</h4>
                  <img src={qrCodeData} alt="QR Code" className="qr-code" />
                </div>
              )}

              <div className="share-info">
                <p><strong>Share Settings:</strong></p>
                <ul>
                  <li>Expires: {formatExpiration(shareOptions.expiresInHours)}</li>
                  <li>Created: {new Date().toLocaleString()}</li>
                  {shareOptions.requirePassword && <li>Password protected</li>}
                </ul>
              </div>
            </div>
          )
          ) : (
            <div className="existing-shares">
              {existingShares.length === 0 ? (
                <div className="no-shares">
                  <p>No existing share links for this chat.</p>
                  <p>Create a new share link to start sharing!</p>
                </div>
              ) : (
                <div className="shares-list">
                  {existingShares.map(share => (
                    <div key={share.id} className={`share-item ${!share.is_active ? 'inactive' : ''}`}>
                      <div className="share-item-header">
                        <h4>{share.title}</h4>
                        {!share.is_active && <span className="badge inactive">Inactive</span>}
                      </div>
                      
                      {share.description && (
                        <p className="share-description">{share.description}</p>
                      )}
                      
                      <div className="share-details">
                        <div className="detail-row">
                          <span>Created:</span>
                          <span>{new Date(share.created_at).toLocaleString()}</span>
                        </div>
                        <div className="detail-row">
                          <span>Expires:</span>
                          <span>{share.expires_at ? new Date(share.expires_at).toLocaleString() : 'Never'}</span>
                        </div>
                        <div className="detail-row">
                          <span>Views:</span>
                          <span>{share.current_views} {share.max_views ? `/ ${share.max_views}` : ''}</span>
                        </div>
                        {share.last_accessed && (
                          <div className="detail-row">
                            <span>Last accessed:</span>
                            <span>{new Date(share.last_accessed).toLocaleString()}</span>
                          </div>
                        )}
                      </div>
                      
                      <div className="share-item-actions">
                        <button 
                          onClick={() => copyToClipboard(share.share_url)}
                          className="action-button copy"
                        >
                          Copy Link
                        </button>
                        <button 
                          onClick={() => window.open(share.share_url, '_blank')}
                          className="action-button preview"
                        >
                          Preview
                        </button>
                        {share.is_active && (
                          <button 
                            onClick={() => revokeShareLink(share.id)}
                            className="action-button revoke"
                          >
                            Revoke
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="chat-share-footer">
          {activeTab === 'new' ? (
            !shareLink ? (
              <div className="footer-actions">
                <button onClick={onClose} className="cancel-button">
                  Cancel
                </button>
                <button 
                  onClick={generateShareLink} 
                  disabled={isGenerating || !shareOptions.title || (shareOptions.requirePassword && !shareOptions.password)}
                  className="generate-button"
                >
                  {isGenerating ? 'Generating...' : 'Generate Share Link'}
                </button>
              </div>
            ) : (
              <div className="footer-actions">
                <button onClick={() => setShareLink('')} className="back-button">
                  Back to Options
                </button>
                <button onClick={onClose} className="done-button">
                  Done
                </button>
              </div>
            )
          ) : (
            <div className="footer-actions">
              <button onClick={onClose} className="done-button">
                Close
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default ChatShare;
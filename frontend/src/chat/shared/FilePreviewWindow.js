import { useEffect } from 'react';

const FilePreviewWindow = ({ file, getFilePreview, onWindowOpen, onWindowClose }) => {
  useEffect(() => {
    if (!file) return;
    
    console.log('FilePreviewWindow received file:', file);

    // Helper function to escape HTML
    function escapeHtml(text) {
      const div = document.createElement('div');
      div.textContent = text;
      return div.innerHTML;
    }
    
    // Helper function to apply highlighting
    function highlightContent(text, start, end) {
      if (!text || start < 0 || end <= start) {
        return escapeHtml(text);
      }
      
      // Split text into three parts: before, highlight, after
      const before = text.substring(0, start);
      const highlight = text.substring(start, end);
      const after = text.substring(end);
      
      return escapeHtml(before) + 
             '<span class="highlight">' + escapeHtml(highlight) + '</span>' + 
             escapeHtml(after);
    }

    const openPreviewWindow = async (fileData) => {
      console.log('Opening preview for:', fileData);
      
      let contentToShow = '';
      let fullContent = '';
      let highlightStart = -1;
      let highlightEnd = -1;
      
      // If we have file_id, always try to fetch the full preview
      if (fileData.file_id && getFilePreview) {
        try {
          // Use chunk_content if available and meaningful, otherwise use a placeholder
          const chunkToSearch = (fileData.chunk_content && 
                                fileData.chunk_content !== "No relevant sentences found" && 
                                fileData.chunk_content.length > 10) 
                                ? fileData.chunk_content 
                                : fileData.question || "Show relevant content";
          
          const preview = await getFilePreview(
            fileData.file_id, 
            chunkToSearch,
            20,  // More context lines
            fileData.question  // Pass the question for context-aware highlighting
          );
          
          if (preview && preview.preview_text) {
            contentToShow = preview.preview_text;
            highlightStart = preview.highlight_start;
            highlightEnd = preview.highlight_end;
            console.log('Got preview with smart highlighting:', { highlightStart, highlightEnd });
          } else if (preview && preview.content) {
            // Alternative field name
            contentToShow = preview.content;
          } else if (fileData.chunk_content && fileData.chunk_content !== "No relevant sentences found") {
            // Fallback to chunk content if meaningful
            contentToShow = fileData.chunk_content;
          } else {
            // Final fallback
            contentToShow = "Loading full content from file...\n\nIf this message persists, the file content may not be available.";
          }
        } catch (err) {
          console.error('Error fetching preview:', err);
          contentToShow = fileData.chunk_content && fileData.chunk_content !== "No relevant sentences found" 
                          ? fileData.chunk_content 
                          : "Error loading preview. Please try again.";
        }
      } else if (fileData.file_url) {
        // For full file view with multiple excerpts
        if (fileData.all_excerpts && fileData.all_excerpts.length > 0) {
          // Show all excerpts with labels
          contentToShow = fileData.all_excerpts.map((excerpt, idx) => 
            `[Excerpt ${idx + 1}${fileData.questions?.[idx] ? ` - Question: "${fileData.questions[idx]}"` : ''}]\n${excerpt}`
          ).join('\n\n---\n\n');
          fullContent = `Note: This shows all relevant excerpts from this file. Click "Open Full File" to view the complete document.`;
        } else {
          contentToShow = fileData.chunk_content || fileData.preview_text || '';
          fullContent = `Note: Full file available at MinIO. This preview shows the relevant excerpt used in the response.`;
        }
      } else {
        // For citations without file_id
        contentToShow = fileData.chunk_content || fileData.preview_text || '';
      }
      
      // Create HTML content for the new window
      const htmlContent = `
        <!DOCTYPE html>
        <html>
        <head>
          <title>${fileData.file_name || 'Citation Preview'}</title>
          <style>
            * {
              margin: 0;
              padding: 0;
              box-sizing: border-box;
            }
            
            body {
              font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', 'Oxygen', 'Ubuntu', sans-serif;
              background: #1e1e1e;
              color: #d4d4d4;
              padding: 20px;
              line-height: 1.6;
            }
            
            .header {
              background: #2d2d30;
              padding: 20px;
              border-radius: 8px 8px 0 0;
              border-bottom: 1px solid #3e3e42;
              margin-bottom: 0;
              max-width: 1200px;
              margin: 0 auto 0 auto;
            }
            
            .header h1 {
              font-size: 24px;
              color: #ffffff;
              margin-bottom: 10px;
              display: flex;
              align-items: center;
              gap: 10px;
            }
            
            .file-icon {
              width: 24px;
              height: 24px;
              fill: #569cd6;
            }
            
            .metadata {
              display: flex;
              gap: 20px;
              font-size: 14px;
              color: #969696;
            }
            
            .metadata-item {
              display: flex;
              gap: 5px;
            }
            
            .metadata-label {
              font-weight: 600;
            }
            
            .content-container {
              background: #252526;
              border-radius: 0 0 8px 8px;
              padding: 30px;
              max-width: 1200px;
              margin: 0 auto;
              box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
            }
            
            .content-label {
              color: #58a6ff;
              font-size: 12px;
              font-weight: 600;
              text-transform: uppercase;
              letter-spacing: 1px;
              margin-bottom: 15px;
              padding-bottom: 8px;
              border-bottom: 1px solid #3e3e42;
            }
            
            .content {
              font-family: 'Consolas', 'Monaco', 'Courier New', monospace;
              font-size: 14px;
              line-height: 1.8;
              white-space: pre-wrap;
              word-wrap: break-word;
              color: #d4d4d4;
              background: #1e1e1e;
              padding: 20px;
              border-radius: 6px;
              border: 1px solid #3e3e42;
              position: relative;
            }
            
            .highlight {
              background: rgba(255, 220, 0, 0.4);
              color: #000;
              padding: 2px 4px;
              border-radius: 3px;
              font-weight: 600;
              box-shadow: 0 0 0 2px rgba(255, 220, 0, 0.2);
              animation: pulse 2s ease-in-out;
            }
            
            @keyframes pulse {
              0%, 100% { background: rgba(255, 220, 0, 0.4); }
              50% { background: rgba(255, 220, 0, 0.6); }
            }
            
            .controls {
              position: fixed;
              top: 20px;
              right: 20px;
              display: flex;
              gap: 10px;
              z-index: 1000;
            }
            
            .btn {
              background: #0e639c;
              color: white;
              border: none;
              padding: 8px 16px;
              border-radius: 4px;
              cursor: pointer;
              font-size: 14px;
              display: flex;
              align-items: center;
              gap: 6px;
              transition: background 0.2s;
            }
            
            .btn:hover {
              background: #1177bb;
            }
            
            .btn-secondary {
              background: #3c3c3c;
            }
            
            .btn-secondary:hover {
              background: #4e4e4e;
            }
            
            .info-box {
              background: #1e3a5f;
              border: 1px solid #58a6ff;
              border-radius: 6px;
              padding: 15px;
              margin-top: 20px;
              font-size: 13px;
              color: #b3d9ff;
            }
            
            .info-box strong {
              color: #58a6ff;
            }
            
            .question-context {
              background: #2d3142;
              border-left: 3px solid #8957e5;
              padding: 10px 15px;
              margin-bottom: 15px;
              border-radius: 0 4px 4px 0;
              font-size: 13px;
              color: #b8bcc8;
            }
            
            .question-context strong {
              color: #8957e5;
            }
          </style>
        </head>
        <body>
          <div class="controls">
            <button class="btn btn-secondary" onclick="copyContent()">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"/>
              </svg>
              Copy Text
            </button>
            ${fileData.file_url ? `
            <button class="btn btn-secondary" onclick="window.open('${fileData.file_url}', '_blank')">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M10 2H14V6M14 2L8 8M14 9V14H2V2H7" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
              </svg>
              Open Full File
            </button>
            ` : ''}
            <button class="btn" onclick="window.close()">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M6 18L18 6M6 6l12 12"/>
              </svg>
              Close
            </button>
          </div>
          
          <div class="header">
            <h1>
              <svg class="file-icon" viewBox="0 0 24 24" fill="currentColor">
                <path d="M14,2H6A2,2 0 0,0 4,4V20A2,2 0 0,0 6,22H18A2,2 0 0,0 20,20V8L14,2M18,20H6V4H13V9H18V20Z"/>
              </svg>
              ${fileData.file_name || 'Document Citation'}
            </h1>
            <div class="metadata">
              ${fileData.score ? `
                <div class="metadata-item">
                  <span class="metadata-label">Relevance:</span>
                  <span>${Math.round(fileData.score * 100)}%</span>
                </div>
              ` : ''}
              <div class="metadata-item">
                <span class="metadata-label">Source Type:</span>
                <span>${fileData.all_excerpts ? 'Multiple Citations' : 'Citation Extract'}</span>
              </div>
            </div>
          </div>
          
          <div class="content-container">
            ${fileData.question ? `
            <div class="question-context">
              <strong>Question Context:</strong> "${escapeHtml(fileData.question)}"
            </div>
            ` : ''}
            
            <div class="content-label">
              📌 ${fileData.all_excerpts ? 'All Relevant Excerpts from This File' : 
                   fileData.file_url ? 'Relevant Text Excerpt' : 
                   'Cited Text Used in Response'}
              ${highlightStart >= 0 ? ' (Smart Highlight Applied)' : ''}
            </div>
            
            <div class="content" id="content">
              ${highlightStart >= 0 && highlightEnd > highlightStart ? 
                highlightContent(contentToShow, highlightStart, highlightEnd) : 
                escapeHtml(contentToShow)}
            </div>
            
            <div class="info-box">
              <strong>ℹ️ Note:</strong> ${
                highlightStart >= 0 ? 
                  'The highlighted text shows the specific part that answers your question.' :
                fileData.all_excerpts ? 
                  'This shows all text excerpts from this file that were used in the conversation.' :
                fileData.file_url ? 
                  'This shows the relevant text excerpt. Click "Open Full File" to view the complete document in MinIO.' :
                  'This shows only the specific text excerpt that was used to answer your question.'
              }
              ${fullContent ? `<br/><br/>${fullContent}` : ''}
            </div>
          </div>
          
          <script>
            function copyContent() {
              const content = document.getElementById('content').innerText;
              navigator.clipboard.writeText(content).then(() => {
                const btn = event.target.closest('button');
                const originalHtml = btn.innerHTML;
                btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 6L9 17l-5-5"/></svg> Copied!';
                setTimeout(() => {
                  btn.innerHTML = originalHtml;
                }, 2000);
              }).catch(err => {
                console.error('Failed to copy:', err);
              });
            }
          </script>
        </body>
        </html>
      `;

      // Open the new window
      const width = Math.min(1000, window.screen.width * 0.8);
      const height = Math.min(700, window.screen.height * 0.8);
      const left = (window.screen.width - width) / 2;
      const top = (window.screen.height - height) / 2;
      
      const previewWindow = window.open(
        '',
        'CitationPreview_' + Date.now(),
        `width=${width},height=${height},left=${left},top=${top},` +
        'menubar=no,toolbar=no,location=no,status=no,scrollbars=yes,resizable=yes'
      );
      
      if (previewWindow) {
        try {
          previewWindow.document.write(htmlContent);
          previewWindow.document.close();
          previewWindow.focus();
          
          // Notify parent that window is opened
          if (onWindowOpen) {
            onWindowOpen(previewWindow);
          }
          
          // Monitor when window is closed
          const checkWindowClosed = setInterval(() => {
            if (previewWindow.closed) {
              clearInterval(checkWindowClosed);
              if (onWindowClose) {
                onWindowClose();
              }
            }
          }, 500);
        } catch (e) {
          console.log('Window opened but cannot write content - likely popup blocker or cross-origin');
          if (onWindowClose) {
            onWindowClose();
          }
        }
      } else {
        // Window failed to open
        if (onWindowClose) {
          onWindowClose();
        }
      }
    };

    // Open preview window with citation/file data
    openPreviewWindow(file);
    
  }, [file, getFilePreview, onWindowOpen, onWindowClose]);

  return null;
};

export default FilePreviewWindow;
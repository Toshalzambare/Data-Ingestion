# Complete Chat System Testing Guide

## Prerequisites
1. Ensure all services are running:
   - PostgreSQL (port 5432)
   - Redis (port 6379)
   - Qdrant (port 6333)
   - MinIO (port 9000)
   - Backend: `cd backend && uvicorn main:app --reload --port 8000`
   - Frontend: `cd frontend && npm start`
   - Celery: `celery -A celery_worker worker --loglevel=info --pool=gevent`

2. Login to the application via Google OAuth

## 1. BASIC CHAT FUNCTIONALITY

### Test 1.1: Create New Chat
- [ ] Click "New Chat" button
- [ ] Verify chat is created immediately (no red errors)
- [ ] Check that chat ID is numeric (not temp ID like "chat_1234...")
- [ ] Confirm empty chat shows welcome message

### Test 1.2: Send First Message
- [ ] Type "What is machine learning?" and press Enter
- [ ] Verify message appears in chat
- [ ] Check loading animation appears
- [ ] Confirm response is received
- [ ] **VERIFY: Chat title auto-generates from your question** (should show "What is machine learning?" or truncated version)

### Test 1.3: Send Multiple Messages
- [ ] Send 3-4 more questions
- [ ] Verify all messages appear in order
- [ ] Check that chat scrolls to bottom automatically
- [ ] Confirm all responses are received

### Test 1.4: Chat Persistence
- [ ] Refresh the page (F5)
- [ ] Verify chat list still shows your chat
- [ ] Click on the chat
- [ ] **VERIFY: All messages are still there**
- [ ] Check citations are preserved

## 2. CHAT MANAGEMENT

### Test 2.1: Rename Chat
- [ ] Right-click on chat in sidebar (or click rename icon)
- [ ] Enter new name "Test Chat Renamed"
- [ ] Press Enter or click Save
- [ ] Refresh page
- [ ] **VERIFY: New name persists**

### Test 2.2: Create Multiple Chats
- [ ] Create 3 new chats with different questions
- [ ] Verify each gets unique auto-generated title
- [ ] Switch between chats
- [ ] **VERIFY: No red errors when switching**
- [ ] Confirm each chat maintains its own messages

### Test 2.3: Delete Chat
- [ ] Select a chat
- [ ] Click delete button
- [ ] Confirm deletion
- [ ] **VERIFY: Chat is removed from list**
- [ ] Verify you're redirected to another chat or new chat

### Test 2.4: Previous Chat Access Bug Test
- [ ] Create new chat, ask a question
- [ ] Create another new chat
- [ ] Try to click on the first chat
- [ ] **VERIFY: First chat loads without red errors**
- [ ] Confirm messages are visible

## 3. CITATION SYSTEM

### Test 3.1: Basic Citations
- [ ] Ask a question about your documents
- [ ] Wait for response with citations
- [ ] **VERIFY: Citations appear in right panel**
- [ ] Check citation shows:
  - [ ] File name
  - [ ] File type (PDF, DOCX, etc.)
  - [ ] Source (Drive/Web/Local)
  - [ ] File location/path
  - [ ] Snippet of content
  - [ ] Confidence score
  - [ ] "From answer #X"

### Test 3.2: Citation Actions
- [ ] Click Download button (⬇️) on a citation
- [ ] Verify file downloads or opens
- [ ] Click Delete button (🗑️)
- [ ] Confirm citation is removed
- [ ] Click Pin to Focus button (📌)
- [ ] **VERIFY: File is added to focus tray**

### Test 3.3: Citation Search
- [ ] Type in citation search box
- [ ] Verify citations filter in real-time
- [ ] Clear search
- [ ] Confirm all citations return

### Test 3.4: Citation Persistence
- [ ] Note citations for a specific answer
- [ ] Refresh page
- [ ] Return to same chat
- [ ] **VERIFY: Citations are still there**

## 4. FOCUS MODE

### Test 4.1: Enter Focus Mode
- [ ] Pin 2-3 files from citations
- [ ] Click "Focus Mode" toggle
- [ ] **VERIFY: UI changes to focus mode**
- [ ] Confirm selected files shown in focus tray
- [ ] Citation panel should hide

### Test 4.2: Focus Mode Questions
- [ ] Ask questions about focused files
- [ ] Verify responses come only from selected files
- [ ] Check response time is faster
- [ ] Confirm no citations shown (focus mode doesn't show citations)

### Test 4.3: Exit Focus Mode
- [ ] Click Focus Mode toggle to exit
- [ ] **VERIFY: Returns to normal chat**
- [ ] Check that a focus mode indicator appears in chat
- [ ] Confirm "Re-use Focus Mode" button appears

### Test 4.4: Re-use Focus Mode
- [ ] Click "Re-use Focus Mode" button
- [ ] **VERIFY: Focus mode re-activates with same files**
- [ ] Try "Add Files to Selection" button
- [ ] Confirm files are added to current selection
- [ ] Test removing files from focus tray

### Test 4.5: Focus Mode History
- [ ] Create focus session, ask questions, exit
- [ ] Scroll through chat history
- [ ] **VERIFY: Focus mode sections are clearly marked**
- [ ] Check re-use buttons work for each session

## 5. SHARING & EXPORT

### Test 5.1: Share Chat
- [ ] Save a chat with messages
- [ ] Click Share button in citation panel
- [ ] **VERIFY: Share dialog appears**
- [ ] Try sharing unsaved (new) chat
- [ ] Confirm error message: "Please save the chat first"

### Test 5.2: Export Chat
- [ ] Click Export button
- [ ] Select format (JSON/Markdown/PDF)
- [ ] **VERIFY: Chat exports successfully**
- [ ] Check exported file contains all messages
- [ ] Verify citations are included

### Test 5.3: Share Link with Password
- [ ] Generate share link
- [ ] Set password (if option available)
- [ ] Copy link
- [ ] Open in incognito/private browser
- [ ] **VERIFY: Can access with password**

## 6. ERROR HANDLING

### Test 6.1: Error Notifications
- [ ] Trigger an error (e.g., disconnect network briefly)
- [ ] **VERIFY: Error notification is readable** (not harsh red)
- [ ] Check error message is clear
- [ ] Confirm notification auto-dismisses after 5 seconds

### Test 6.2: Cleanup Function
- [ ] Wait 5 minutes after opening app
- [ ] **VERIFY: Auto-cleanup runs without errors**
- [ ] Check no 422 errors in console
- [ ] Confirm old chats (>15 days) are cleaned

### Test 6.3: Network Recovery
- [ ] Disconnect network
- [ ] Try sending message
- [ ] Reconnect network
- [ ] **VERIFY: Can resume normal operation**

## 7. ADVANCED FEATURES

### Test 7.1: Chat Search
- [ ] Create chats with distinct topics
- [ ] Use search in chat sidebar
- [ ] **VERIFY: Chats filter correctly**

### Test 7.2: Keyboard Shortcuts
- [ ] Test Ctrl+N (new chat) if implemented
- [ ] Test Ctrl+S (save) if implemented
- [ ] Test Enter to send message
- [ ] Test Escape to cancel operations

### Test 7.3: Multi-file Focus
- [ ] Add 5+ files to focus mode
- [ ] Ask complex question
- [ ] **VERIFY: All files are considered**
- [ ] Check performance is acceptable

### Test 7.4: Long Conversations
- [ ] Have 20+ message exchanges
- [ ] **VERIFY: Chat remains responsive**
- [ ] Check scrolling performance
- [ ] Confirm all messages load

## 8. DATA INTEGRITY

### Test 8.1: Database Verification
```sql
-- Run these queries in PostgreSQL to verify data:

-- Check chat sessions
SELECT id, title, created_at, updated_at 
FROM chat_sessions 
WHERE user_email = 'your-email@example.com'
ORDER BY updated_at DESC;

-- Check messages for a chat
SELECT id, content, sender, timestamp 
FROM chat_messages 
WHERE session_id = [YOUR_CHAT_ID]
ORDER BY timestamp;

-- Check citations
SELECT cm.content, cc.file_name, cc.chunk_content 
FROM chat_messages cm
JOIN chat_citations cc ON cm.id = cc.message_id
WHERE cm.session_id = [YOUR_CHAT_ID];
```

### Test 8.2: Focus Mode Data
- [ ] Check focus_files column in chat_sessions table
- [ ] Verify JSON array contains correct file IDs

## 9. EDGE CASES

### Test 9.1: Rapid Operations
- [ ] Create and delete chats rapidly
- [ ] Switch between chats quickly
- [ ] **VERIFY: No errors or data loss**

### Test 9.2: Special Characters
- [ ] Create chat with emoji in title 🚀
- [ ] Send message with special chars: @#$%^&*
- [ ] **VERIFY: All handled correctly**

### Test 9.3: Empty States
- [ ] Delete all chats
- [ ] **VERIFY: Can create new chat**
- [ ] Check welcome state displays properly

### Test 9.4: Concurrent Sessions
- [ ] Open app in two browser tabs
- [ ] Create chat in tab 1
- [ ] **VERIFY: Chat appears in tab 2 after refresh**
- [ ] Send messages from both tabs

## 10. PERFORMANCE

### Test 10.1: Load Times
- [ ] Time chat list loading (<1 second expected)
- [ ] Time message sending (<2 seconds for response start)
- [ ] Time chat switching (<500ms expected)

### Test 10.2: Memory Usage
- [ ] Open browser dev tools (F12)
- [ ] Go to Memory/Performance tab
- [ ] Use app for 10 minutes
- [ ] **VERIFY: No memory leaks**

### Test 10.3: Large Data
- [ ] Create chat with 100+ messages
- [ ] **VERIFY: Still loads quickly**
- [ ] Check pagination works if implemented

## COMMON ISSUES TO WATCH FOR

1. **Red Error Notifications**: Should be soft white/gray, not harsh red
2. **Chat IDs**: Should always be numeric, never "chat_XXX_random"
3. **Message Persistence**: All messages should survive page refresh
4. **Citation 404s**: Should not see "404 Not Found" for citations
5. **Focus Mode State**: Should properly save and restore
6. **Cleanup 422 Errors**: Should not occur during auto-cleanup
7. **Previous Chat Access**: Should always be able to access old chats

## TESTING CHECKLIST SUMMARY

- [ ] All basic chat operations work
- [ ] Citations display and persist correctly
- [ ] Focus mode and re-use functionality works
- [ ] Share/Export features function properly
- [ ] Error handling is user-friendly
- [ ] Data persists across sessions
- [ ] Performance is acceptable
- [ ] No console errors during normal use

## AUTOMATED TEST SCRIPT

Run the automated test to verify core functionality:
```bash
cd backend
python test_chat_fixes.py
```

## WHEN TO REPORT ISSUES

Report if you encounter:
- Any 422 or 404 errors
- Red error notifications that are unreadable
- Loss of chat messages after refresh
- Inability to access previous chats
- Focus mode not restoring properly
- Citations not linking to messages
- Any data not persisting

## SUCCESS CRITERIA

The chat system is working properly when:
✅ All messages persist after refresh
✅ Can switch between chats without errors
✅ Citations are saved and displayed
✅ Focus mode can be re-used
✅ Auto-cleanup runs silently
✅ Error messages are readable
✅ No temp IDs causing 422 errors
✅ Chat titles auto-generate from first message
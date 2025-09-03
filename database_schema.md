# Database Schema Documentation

## All Tables in Database

1. **alembic_version** - Database migration tracking
2. **chat_citations** - File references in chat messages
3. **chat_messages** - Individual chat messages
4. **chat_sessions** - Chat conversation sessions
5. **focus_sessions** - Research mode focus sessions
6. **focus_templates** - Saved focus mode templates
7. **ingestion_rules** - File processing rules
8. **pending_updates** - Google Drive file changes pending sync
9. **share_access_logs** - Tracking shared chat access
10. **share_comments** - Comments on shared chats
11. **share_links** - Chat sharing links
12. **shared_chats** - Legacy sharing table
13. **synced_files** - Google Drive synced files
14. **users** - User accounts

## Database Relationship Diagram

### Core Tables

**USERS** (Main User Table)
- id (PK, INTEGER)
- email (VARCHAR, UNIQUE)
- name (VARCHAR)
- encrypted_refresh_token (BYTEA)
- google_drive_change_token (VARCHAR)
- sync_status (VARCHAR)

**CHAT_SESSIONS** (Chat Conversations)
- id (PK, INTEGER)
- user_email → USERS.email
- title (VARCHAR)
- mode (VARCHAR: 'general' or 'research')
- is_focus_mode (BOOLEAN)
- focus_files (JSON)
- created_at (TIMESTAMP)
- updated_at (TIMESTAMP)

**CHAT_MESSAGES** (Individual Messages)
- id (PK, INTEGER)
- session_id → CHAT_SESSIONS.id (FK)
- focus_session_id → FOCUS_SESSIONS.id (FK, optional)
- content (TEXT)
- sender (VARCHAR: 'user' or 'assistant')
- timestamp (TIMESTAMP)
- message_type (VARCHAR)

**CHAT_CITATIONS** (File References)
- id (PK, INTEGER)
- message_id → CHAT_MESSAGES.id (FK)
- file_name (VARCHAR)
- file_id (VARCHAR)
- source_url (VARCHAR)
- chunk_content (TEXT)
- highlight_start (INTEGER)
- highlight_end (INTEGER)

### Research Mode Tables

**FOCUS_SESSIONS** (Research Focus Mode)
- id (PK, INTEGER)
- chat_session_id → CHAT_SESSIONS.id (FK)
- name (VARCHAR)
- focus_files (JSON - array of file objects)
- state (VARCHAR: 'active' or 'closed')
- created_at (TIMESTAMP)
- closed_at (TIMESTAMP, optional)

**FOCUS_TEMPLATES** (Saved Templates)
- id (PK, INTEGER)
- user_email → USERS.email
- name (VARCHAR)
- description (VARCHAR)
- files (JSON)
- usage_count (INTEGER)
- last_used (TIMESTAMP)

### File Management Tables

**SYNCED_FILES** (Google Drive Files)
- id (PK, INTEGER)
- user_email → USERS.email
- file_id (VARCHAR - Google Drive ID)
- file_name (VARCHAR)

**PENDING_UPDATES** (File Change Queue)
- id (PK, INTEGER)
- user_email → USERS.email
- file_id (VARCHAR)
- file_name (VARCHAR)
- change_type (VARCHAR)
- timestamp (TIMESTAMP)

**INGESTION_RULES** (Processing Rules)
- id (PK, INTEGER)
- user_email → USERS.email
- rule_type (VARCHAR)
- value (VARCHAR)

### Sharing Tables

**SHARE_LINKS** (Modern Sharing)
- id (PK, INTEGER)
- user_id → USERS.id (FK)
- chat_session_id → CHAT_SESSIONS.id (FK)
- share_token (VARCHAR, UNIQUE)
- title (VARCHAR)
- description (TEXT)
- is_active (BOOLEAN)
- allow_comments (BOOLEAN)
- password_hash (VARCHAR)
- expires_at (TIMESTAMP)
- allowed_emails (JSON)

**SHARE_ACCESS_LOGS** (View Tracking)
- id (PK, INTEGER)
- share_link_id → SHARE_LINKS.id (FK)
- accessed_at (TIMESTAMP)
- ip_address (VARCHAR)
- user_agent (VARCHAR)
- viewer_email (VARCHAR)

**SHARE_COMMENTS** (User Comments)
- id (PK, INTEGER)
- share_link_id → SHARE_LINKS.id (FK)
- author_name (VARCHAR)
- author_email (VARCHAR)
- content (TEXT)
- created_at (TIMESTAMP)
- is_approved (BOOLEAN)

**SHARED_CHATS** (Legacy Sharing)
- id (PK, INTEGER)
- session_id → CHAT_SESSIONS.id (FK)
- share_token (VARCHAR)
- password_hash (VARCHAR)
- expires_at (TIMESTAMP)
- allow_download (BOOLEAN)
- include_files (BOOLEAN)

## Key Relationships

### One-to-Many Relationships

1. **USERS → CHAT_SESSIONS**
   - One user can have many chat sessions
   - Linked via user_email

2. **CHAT_SESSIONS → CHAT_MESSAGES**
   - One session contains many messages
   - Linked via session_id

3. **CHAT_MESSAGES → CHAT_CITATIONS**
   - One message can reference many files
   - Linked via message_id

4. **CHAT_SESSIONS → FOCUS_SESSIONS**
   - One chat session can have multiple focus sessions
   - Linked via chat_session_id

5. **FOCUS_SESSIONS → CHAT_MESSAGES**
   - Focus sessions can be linked to specific messages
   - Linked via focus_session_id

6. **USERS → SYNCED_FILES**
   - One user can have many synced files
   - Linked via user_email

7. **USERS → SHARE_LINKS**
   - Users can create multiple share links
   - Linked via user_id

8. **CHAT_SESSIONS → SHARE_LINKS**
   - One chat can have multiple share links
   - Linked via chat_session_id

9. **SHARE_LINKS → SHARE_ACCESS_LOGS**
   - One share link can have many access logs
   - Linked via share_link_id

10. **SHARE_LINKS → SHARE_COMMENTS**
    - One share link can have many comments
    - Linked via share_link_id

## Important Notes

### File Identification
- **file_id** in SYNCED_FILES: Google Drive file ID
- **file_id** in CHAT_CITATIONS: Can be Google Drive ID or generated hash
- **file_id** in Qdrant vectors: Now always present (either google_file_id or generated hash)

### JSON Fields
- **focus_files** in CHAT_SESSIONS and FOCUS_SESSIONS: Array of {file_id, file_name, file_type}
- **allowed_emails** in SHARE_LINKS: Array of email addresses
- **tags** in CHAT_SESSIONS: Array of string tags

### State Management
- **sync_status** in USERS: 'idle', 'syncing', 'cancelling', 'cancelled'
- **state** in FOCUS_SESSIONS: 'active', 'closed'
- **mode** in CHAT_SESSIONS: 'general', 'research'

### Timestamps
- Most tables have created_at timestamps
- Sessions have both created_at and updated_at
- Share links track expires_at and last_accessed
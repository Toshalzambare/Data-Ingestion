# Setup Instructions for Hybrid Authentication System

## Overview
The application now features a comprehensive hybrid authentication system with:
- Email/password registration and login
- Google OAuth authentication
- Service connectors for Google Drive, Gmail, OneDrive, etc.
- Permission-gated features
- User profile management

## Backend Setup

### 1. Install Python Dependencies
```bash
cd backend
pip install pydantic passlib[bcrypt] python-jose[cryptography] python-multipart
```

### 2. Configure Environment Variables
Copy `.env.template` to `.env` and fill in your credentials:
```bash
cp .env.template .env
```

Required variables:
- `JWT_SECRET_KEY`: Generate with `openssl rand -hex 32`
- `ENCRYPTION_KEY`: Generate with Python script in template
- `GOOGLE_CLIENT_ID` & `GOOGLE_CLIENT_SECRET`: From Google Cloud Console
- `SMTP_*`: Email service credentials for verification emails
- Database credentials

### 3. Initialize Database
```bash
cd backend
python -c "from database import create_db_and_tables; create_db_and_tables()"
```

### 4. Start Backend Server
```bash
cd backend
uvicorn main:app --reload --port 8000
```

## Frontend Setup

### 1. Install Dependencies
```bash
cd frontend
npm install
```

### 2. Start Frontend Server
```bash
npm start
```

## Features

### Authentication Flows
1. **Email/Password Registration**
   - User creates account with email, username, and password
   - Email verification required
   - Password strength validation

2. **Google OAuth Login**
   - Quick sign-in with Google account
   - Automatic user creation if new

3. **Password Recovery**
   - Secure reset via email link
   - Single-use tokens

### User Profile & Connectors
- Access via profile icon in navigation menu
- Manage personal information
- Connect/disconnect services:
  - Google Drive
  - Gmail
  - OneDrive (with Microsoft credentials)
  - Google Calendar
  - Google Photos

### Permission Gating
Features automatically check for required service connections:
- Drive Management requires Google Drive connection
- OneDrive Management requires OneDrive connection
- Email Explorer requires Gmail connection

### Security Features
- JWT tokens with HttpOnly cookies
- BCrypt password hashing
- Encrypted OAuth tokens
- CSRF protection
- Session refresh on activity

## Testing

### Test Accounts
1. Create a test account via registration
2. Use Google OAuth for quick testing
3. Connect services from Profile > Connectors

### API Endpoints
- `POST /auth/register` - Register new user
- `POST /auth/login` - Login with credentials
- `GET /auth/google/login` - Initiate Google OAuth
- `GET /auth/me` - Get current user
- `GET /auth/connectors` - List user's connectors
- `POST /auth/connectors/connect` - Connect a service
- `POST /auth/connectors/disconnect` - Disconnect a service

## Troubleshooting

### Common Issues

1. **"No ENCRYPTION_KEY set"**
   - Generate and add encryption key to .env

2. **Email verification not working**
   - Check SMTP credentials
   - For Gmail, use app-specific password

3. **Google OAuth redirect error**
   - Verify redirect URI in Google Cloud Console matches your config
   - Default: `http://localhost:8000/auth/callback`

4. **OneDrive connection fails**
   - Ensure Microsoft OAuth credentials are configured
   - Check Azure Portal app registration

5. **Database connection errors**
   - Verify PostgreSQL is running
   - Check database credentials in .env

## Next Steps

1. **Production Deployment**
   - Use HTTPS for all endpoints
   - Set secure cookie flags
   - Configure proper CORS origins
   - Use production database

2. **Additional Connectors**
   - Dropbox integration
   - Box integration
   - Slack integration
   - Custom enterprise connectors

3. **Enhanced Security**
   - Two-factor authentication
   - OAuth token rotation
   - Rate limiting
   - Audit logging
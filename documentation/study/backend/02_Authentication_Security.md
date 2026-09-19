# Backend Phase 6: Authentication & Security (Microscopic Detail)

This document provides a line-by-line, exhaustive explanation of every class, function, validation rule, and side-effect in the authentication and security modules.

---

## 1. Cryptography Primitives (`security.py` & `password_utils.py`)

These files define the absolute lowest-level cryptographic operations used to secure data at rest (database) and in memory.

### `password_utils.py`
This module specifically handles user passwords.
*   **Library:** Uses `passlib.context.CryptContext`.
*   **Warning Suppression:** The code explicitly calls `warnings.filterwarnings("ignore", message=".*error reading bcrypt version.*")`. *Why?* Newer versions of the `bcrypt` library throw a harmless but annoying warning when used with `passlib`. This suppresses it to keep logs clean.
*   **Context Configuration:** `pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)`. This forces the application to use the bcrypt algorithm with a "work factor" (rounds) of 12. A factor of 12 is mathematically expensive enough to deter brute-force attacks while being fast enough (~300ms) for normal logins.
*   **Functions:**
    *   `get_password_hash(password: str) -> str`: Takes a plain string and returns a bcrypt salted hash.
    *   `verify_password(plain_password: str, hashed_password: str) -> bool`: Takes the raw user input and the DB hash, hashes the input with the same salt, and securely compares them.

### `security.py`
This module imports the password functions from `password_utils.py` and adds symmetric encryption for API tokens.
*   **Library:** Uses `cryptography.fernet.Fernet`. Fernet guarantees that a message encrypted using it cannot be manipulated or read without the key.
*   **Initialization:** It loads `ENCRYPTION_KEY` from `config.py` (`settings.encryption_key`). If missing, it immediately throws a `ValueError` to prevent the app from starting in an insecure state. It then initializes `fernet = Fernet(ENCRYPTION_KEY.encode())`.
*   **Functions:**
    *   `encrypt_token(token: str) -> bytes`: Takes a raw OAuth token string (e.g., a Google Refresh Token), encodes it into bytes, runs it through the Fernet cipher, and returns the encrypted byte string to be saved in the database.
    *   `decrypt_token(encrypted_token: bytes) -> str`: Reverses the process, taking the byte string from the database, decrypting it, and decoding it back into a usable string for making API requests to Google/Microsoft.

---

## 2. Business Logic (`auth_service.py`)

This massive file isolates all the "thinking" regarding authentication.

### Data Validation (Pydantic Models)
Before any code runs, incoming HTTP requests are strictly validated by Pydantic.
*   **`UserCreate`**: Used for `/register`. Requires `email`, `username`, `password`, `name`.
    *   `@validator('username')`: Ensures length is >= 3. Replaces hyphens/underscores with empty strings, then checks `.isalnum()` to ensure no special characters are used. Forces the string to `.lower()`.
    *   `@validator('password')`: The core security rule. Fails the request if the password doesn't have: length >= 8, at least one uppercase letter (`c.isupper()`), one lowercase letter (`c.islower()`), and one digit (`c.isdigit()`).
*   **`UserLogin`**: Accepts `username_or_email` and `password`.
*   **`VerifyOTPRequest`**: Requires a 6-digit OTP. `@validator('otp')` enforces exactly 6 characters and `v.isdigit()`.
*   **`PasswordResetConfirm` / `ResetPasswordRequest`**: Both enforce the same strict password complexity rules as `UserCreate`.

### The `AuthService` Class Methods
This is a static class containing the core logic.

*   **`generate_token(length: int = 32) -> str`**: Uses Python's cryptographically secure `secrets` module (specifically `secrets.choice`) to select random characters from `string.ascii_letters + string.digits`. Used for generating email verification links and reset links.
*   **`create_jwt_token(user_id: int, email: str) -> str`**: 
    *   Builds a dictionary payload: `{"user_id": ..., "email": ..., "exp": <time>}`. The `exp` is calculated as `datetime.now(timezone.utc) + timedelta(hours=24)`.
    *   Uses `jose.jwt.encode` to cryptographically sign this dictionary using the `JWT_SECRET_KEY` and the `HS256` algorithm.
*   **`decode_jwt_token(token: str) -> Dict`**: Uses `jwt.decode` to read the token. If the signature is invalid or the token has expired, it intercepts the `JWTError` and throws a FastAPI `HTTPException` with a 401 status code.
*   **`send_email(to_email, subject, body_html)`**: 
    *   Constructs a `MIMEMultipart('alternative')` message.
    *   Attaches the HTML string using `MIMEText(..., 'html')`.
    *   Opens an `smtplib.SMTP` connection, upgrades it to secure TLS with `.starttls()`, logs in, and sends the payload.
*   **`create_user(db, user_data)`**:
    1.  Queries `User` table to see if the email OR username exists. Throws 400 if true.
    2.  Calls `get_password_hash()` on the raw password.
    3.  Instantiates a new `User` model, setting `email_verified=False`. Commits to DB.
    4.  Calls `generate_token()`. Creates an `EmailVerificationToken` record in DB, linking it to `user.id`, with a 48-hour expiration.
    5.  Builds an HTML email containing a link like `http://backend/auth/verify-email?token=...` and calls `send_email`.
*   **`verify_email(db, token)`**:
    1.  Queries `EmailVerificationToken` where the token matches, `used == False`, and the expiration date is in the future. Throws 400 if invalid.
    2.  Sets `token_record.used = True`.
    3.  Fetches the corresponding `User` and sets `email_verified = True`. Commits to DB.
*   **`authenticate_user(db, login_data)`**:
    1.  Queries `User` by username OR email.
    2.  *Critical Check:* If `user.hashed_password` is empty/null, it means the user registered via Google. It throws a 400 error: "This account uses social login...".
    3.  Calls `verify_password()`. Throws 401 on mismatch.
    4.  Checks `user.email_verified`. Throws 403 if false.
    5.  Updates `user.last_login` to `datetime.now()` and commits. Returns the `User` object.
*   **`authenticate_google_user(db, google_user_info)`**:
    1.  Called during OAuth callback. Extracts email from Google's JSON response.
    2.  If the user doesn't exist in DB, creates them instantly. Sets `email_verified=True` because Google already verified them.
    3.  If they DO exist, it updates their `last_login`, `profile_picture`, and `name` to ensure the local DB stays synced with their Google profile.
*   **The OTP Password Reset Flow (3 steps)**:
    1.  `send_password_reset_otp`: Looks up user. Generates a 6-digit random string. Deletes any existing OTPs for that user to prevent spam. Creates a `PasswordResetToken` record (expires in 15 mins). Emails the 6-digit code.
    2.  `verify_otp`: Checks the DB for the 6-digit code. If valid, marks it used. It then generates a *new*, highly secure 48-character string (`generate_token(48)`), saves it as a new `PasswordResetToken` (expires in 1 hour), and returns this string to the frontend.
    3.  `reset_password_with_token`: The frontend sends back the 48-character token and the new password. The backend verifies the token, hashes the new password, updates the user, and permanently deletes all used tokens for that user.
*   **`get_current_user(request, db)`**:
    1.  Tries to extract the token from `request.cookies.get("session_token")`.
    2.  If empty, looks at HTTP Headers: `request.headers.get("Authorization")` (expecting `Bearer <token>`).
    3.  Throws 401 if completely missing.
    4.  Calls `decode_jwt_token()`. Extracts `user_id` from the payload.
    5.  Queries the DB for that `user_id`. Returns the `User` object.

---

## 3. Dependency Injection (`auth_dependencies.py`)

FastAPI uses these functions to protect specific API routes.

*   **`get_current_user_dependency(request, db)`**: A simple wrapper around `AuthService.get_current_user`. If a route definition includes `user: User = Depends(get_current_user_dependency)`, FastAPI will run this function first. If the user isn't logged in, FastAPI halts and returns a 401 error before the route's code even begins.
*   **Service-Specific Constraints (`get_google_drive_credentials`, `get_gmail_credentials`, `get_onedrive_credentials`)**:
    1.  First, they call `get_current_user_dependency` to ensure the user is logged in.
    2.  They call `ConnectorService.get_connector_tokens(db, user.id, '<service_name>')`. This queries the `Connector` table.
    3.  If the query fails (meaning the user hasn't linked that cloud service), it raises a `403 Forbidden` exception: "Google Drive not connected...".
    4.  If successful, it returns a dictionary containing the decrypted `access_token` and `refresh_token`. Any API route using these dependencies is guaranteed to have valid OAuth credentials ready to use.
*   **`optional_service_credentials`**: Same logic as above, but intercepts the 403 error and returns `None` instead of failing the request. Useful for endpoints that enhance features if connected, but still work if not.

---

## 4. API Controllers (`auth_routes.py`)

This file binds HTTP paths (like `/auth/login`) to the business logic above.

### `/auth/login` (POST)
*   **Parameters:** `UserLogin` body, FastAPI `Response` object, `db` Session.
*   **Flow:**
    1.  Calls `AuthService.authenticate_user()`.
    2.  Calls `AuthService.create_jwt_token()`.
    3.  **Cookie Setup:** Calls `response.set_cookie()`. Keys used: 
        *   `key="session_token"`
        *   `httponly=True` (Javascript cannot read this cookie, preventing XSS stealing it).
        *   `samesite="lax"` (Prevents CSRF attacks).
        *   `secure=settings.is_production` (Only sends over HTTPS in prod).
        *   `max_age=86400` (1 day).
    4.  **Background Task Dispatch (Crucial!):** The route explicitly checks the `Connector` table. If the user has a Google Drive connector, it imports `delta_drive_sync_task` from Celery and calls `.delay(user.email)`. If they have OneDrive, it imports `delta_onedrive_sync_task` and calls `.delay(user.id)`. *Why?* This guarantees that the moment a user logs in, the backend silently wakes up and starts pulling in any new files they added to their cloud drives while they were offline.
    5.  Returns JSON with the token and user profile.

### `/auth/google/login` & `/auth/google/callback` (GET)
*   **Purpose:** Allows users to log in with their Google account.
*   **Login Flow:** Instantiates `google_auth_oauthlib.flow.Flow`. Sets scopes strictly to `['userinfo.profile', 'userinfo.email', 'openid']`. (It does NOT ask for Drive permissions here, only identity). Generates an `auth_url` and redirects the user.
*   **Callback Flow:** 
    1.  Receives the OAuth `code` via URL parameters.
    2.  Calls `flow.fetch_token(code=code)` to exchange it with Google servers.
    3.  Makes an HTTP GET request using `requests` to `https://www.googleapis.com/oauth2/v1/userinfo` with the token.
    4.  Passes the resulting JSON to `AuthService.authenticate_google_user()`.
    5.  Executes the exact same Background Task Dispatch (Delta Sync) logic as the standard login route.
    6.  Sets the HTTPOnly JWT cookie.
    7.  Returns a `RedirectResponse` to the frontend dashboard.

### Connector Routes (`/auth/connectors/...`)
*   **`/connectors/connect` (POST)**: Takes a `service_name`. Calls `ConnectorService.initiate_google_connector` or `initiate_microsoft_connector`. These functions request massive scopes (e.g., full read access to Google Drive) and return an OAuth URL to redirect the user to.
*   **`/connectors/callback/{service_name}` (GET)**: Catches the OAuth redirect. Exchanges the code for long-lived `refresh_tokens`. Calls `ConnectorService.handle_google_callback` to encrypt those tokens via Fernet and save them into the `Connector` DB table.
*   **`/microsoft/callback` (GET)**: Does the same but for OneDrive.
*   **`/connectors/disconnect` (POST)**: Deletes the record from the `Connector` table, effectively revoking the application's access to the user's cloud drive.

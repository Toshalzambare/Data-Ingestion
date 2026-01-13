# In backend/gmail_services.py

import base64
import email
from email.header import decode_header
from bs4 import BeautifulSoup
from datetime import datetime

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials
from qdrant_client import QdrantClient
from qdrant_client.http import models as rest
from minio import Minio
from minio.deleteobjects import DeleteObject

from config import settings
from database import SessionLocal
from models import User, Connector
from security import decrypt_token

# --- CLIENTS & CONSTANTS using centralized config ---
minio_client = Minio(
    settings.minio_endpoint,
    access_key=settings.minio_access_key,
    secret_key=settings.minio_secret_key,
    secure=settings.minio_secure
)
TEXT_COLLECTION_NAME = settings.text_collection_name
MEDIA_COLLECTION_NAME = settings.media_collection_name


def _get_gmail_credentials(user_email: str) -> Credentials | None:
    """Get Gmail-specific credentials from the Gmail connector"""
    db = SessionLocal()
    try:
        # Get the user
        db_user = db.query(User).filter(User.email == user_email).first()
        if not db_user:
            print(f"User {user_email} not found in database")
            return None
        
        # Get the Gmail connector
        connector = db.query(Connector).filter(
            Connector.user_id == db_user.id,
            Connector.service_name == 'gmail',
            Connector.is_active == True
        ).first()
        
        if not connector:
            print(f"No active Gmail connector found for user {user_email}")
            return None
        
        if not connector.encrypted_refresh_token:
            print(f"No refresh token found for Gmail connector for user {user_email}")
            return None
        
        # Decrypt the refresh token
        refresh_token = decrypt_token(connector.encrypted_refresh_token)
        
        # Create credentials object with Gmail scopes
        creds = Credentials(
            token=None,  # Will be refreshed automatically
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            scopes=['https://www.googleapis.com/auth/gmail.readonly']
        )
        
        return creds
    finally:
        db.close()


def _get_gmail_service(user_email: str):
    creds = _get_gmail_credentials(user_email)
    if not creds:
        print(f"Cannot get Gmail credentials for user {user_email}")
        return None
    return build('gmail', 'v1', credentials=creds)

def list_emails(user_email: str, category: str = 'INBOX', max_results: int = 50, page_token: str = None):
    service = _get_gmail_service(user_email)
    if not service:
        return {"error": "Could not create Gmail service."}
    try:
        results = service.users().messages().list(
            userId='me',
            labelIds=[category],
            maxResults=max_results,
            pageToken=page_token
        ).execute()
        messages = results.get('messages', [])
        email_headers = []
        for msg_ref in messages:
            msg_id = msg_ref['id']
            msg = service.users().messages().get(userId='me', id=msg_id, format='metadata').execute()
            headers = msg.get('payload', {}).get('headers', [])
            header_data = {'id': msg_id, 'threadId': msg.get('threadId'), 'snippet': msg.get('snippet')}
            for header in headers:
                if header['name'] in ['Subject', 'From', 'Date']:
                    header_data[header['name'].lower()] = header['value']
            email_headers.append(header_data)
        return {"emails": email_headers, "nextPageToken": results.get('nextPageToken')}
    except HttpError as error:
        print(f"An error occurred: {error}")
        return {"error": str(error)}

# In backend/gmail_services.py

def get_email_content(user_email: str, message_id: str):
    service = _get_gmail_service(user_email)
    if not service:
        return {"error": "Could not create Gmail service."}
    try:
        msg = service.users().messages().get(userId='me', id=message_id, format='raw').execute()
        raw_email = base64.urlsafe_b64decode(msg['raw'].encode('ASCII'))
        email_message = email.message_from_bytes(raw_email)

        # Correctly decode the subject from the parsed email message
        subject_header = decode_header(email_message.get('Subject', 'Untitled Email'))
        subject = ""
        for s, charset in subject_header:
            if isinstance(s, bytes):
                subject += s.decode(charset or 'utf-8')
            else:
                subject += s
        
        email_body = ""
        attachments = []
        # This loop to get the body and attachments is correct and remains unchanged
        for part in email_message.walk():
            content_disposition = str(part.get("Content-Disposition"))
            if "attachment" in content_disposition:
                filename = part.get_filename()
                if filename:
                    decoded_filename = decode_header(filename)
                    final_filename = ""
                    for s, charset in decoded_filename:
                        if isinstance(s, bytes):
                            final_filename += s.decode(charset or 'utf-8')
                        else:
                            final_filename += s
                    attachments.append({
                        "filename": final_filename,
                        "content_type": part.get_content_type(),
                        "data": part.get_payload(decode=True)
                    })
            elif part.get_content_maintype() == 'text' and "attachment" not in content_disposition:
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or 'utf-8'
                try:
                    text = payload.decode(charset)
                    if part.get_content_type() == 'text/html':
                        soup = BeautifulSoup(text, "html.parser")
                        email_body += soup.get_text(separator='\n', strip=True)
                    else:
                        email_body += text
                except (UnicodeDecodeError, AttributeError):
                    continue
        
        # --- THIS IS THE CORRECTED METADATA BLOCK ---
        # It now uses the parsed email_message object for everything, which is reliable.
        metadata = {
            'id': message_id, 
            'threadId': msg.get('threadId'),
            'subject': subject,
            'from': email_message.get('From'),
            'date': email_message.get('Date'),
        }

        # The old, incorrect 'for header in headers' loop has been removed.
        
        return { "metadata": metadata, "body": email_body.strip(), "attachments": attachments }

    except HttpError as error:
        print(f"An error occurred: {error}")
        return {"error": str(error)}

def get_all_message_ids(user_email: str, category: str = 'INBOX'):
    service = _get_gmail_service(user_email)
    if not service:
        return []
    all_message_ids = []
    page_token = None
    try:
        while True:
            response = service.users().messages().list(
                userId='me', labelIds=[category], pageToken=page_token
            ).execute()
            messages = response.get('messages', [])
            for msg in messages:
                all_message_ids.append(msg['id'])
            page_token = response.get('nextPageToken', None)
            if not page_token:
                break
    except HttpError as error:
        print(f"An error occurred while fetching all message IDs: {error}")
    return all_message_ids


def delete_email_by_id(user_email: str, message_id: str):
    qdrant_client_instance = QdrantClient(url="http://localhost:6333")
    attachment_files_to_delete = []
    for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
        points, _ = qdrant_client_instance.scroll(
            collection_name=coll_name,
            scroll_filter=rest.Filter(must=[
                rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
                rest.FieldCondition(key="metadata.parent_email_id", match=rest.MatchValue(value=message_id))
            ]),
            limit=1000, with_payload=["metadata.file_name"]
        )
        attachment_files_to_delete.extend([p.payload['metadata']['file_name'] for p in points])
    
    if attachment_files_to_delete:
        # Try both new and old paths for backward compatibility
        objects_to_delete = []
        for fname in set(attachment_files_to_delete):
            objects_to_delete.extend([
                DeleteObject(f"{user_email}/gmail/{fname}"),  # New path
                DeleteObject(f"{user_email}/{fname}")  # Legacy path
            ])
        errors = minio_client.remove_objects("documents", objects_to_delete)
        for error in errors: print("Error deleting object from MinIO:", error)

    delete_filter = rest.Filter(must=[rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))], should=[
            rest.FieldCondition(key="metadata.email_id", match=rest.MatchValue(value=message_id)),
            rest.FieldCondition(key="metadata.parent_email_id", match=rest.MatchValue(value=message_id))
    ])
    for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
        qdrant_client_instance.delete(collection_name=coll_name, points_selector=rest.FilterSelector(filter=delete_filter))
    
    print(f"--- Successfully de-synced email {message_id} and its attachments for user {user_email} ---")
    return {"status": "success"}

def delete_all_emails(user_email: str):
    qdrant_client_instance = QdrantClient(url="http://localhost:6333")
    all_attachment_files = []
    attachment_filter = rest.Filter(must=[
        rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email)),
        rest.Filter(must_not=[rest.IsEmptyCondition(is_empty=rest.PayloadField(key="metadata.parent_email_id"))]) # Correct negation
    ])
    for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
        points, next_page = qdrant_client_instance.scroll(collection_name=coll_name, scroll_filter=attachment_filter, limit=1000, with_payload=["metadata.file_name"])
        while True:
            all_attachment_files.extend([p.payload['metadata']['file_name'] for p in points])
            if next_page is None: break
            points, next_page = qdrant_client_instance.scroll(collection_name=coll_name, scroll_filter=attachment_filter, limit=1000, with_payload=["metadata.file_name"], offset=next_page)
    
    if all_attachment_files:
        # Try both new and old paths for backward compatibility
        objects_to_delete = []
        for fname in set(all_attachment_files):
            objects_to_delete.extend([
                DeleteObject(f"{user_email}/gmail/{fname}"),  # New path
                DeleteObject(f"{user_email}/{fname}")  # Legacy path
            ])
        errors = minio_client.remove_objects("documents", objects_to_delete)
        for error in errors: print("Error deleting object from MinIO:", error)

    user_email_filter = rest.Filter(must=[rest.FieldCondition(key="metadata.user_email", match=rest.MatchValue(value=user_email))], should=[
        rest.FieldCondition(key="metadata.source_type", match=rest.MatchValue(value="email")),
        rest.Filter(must_not=[rest.IsEmptyCondition(is_empty=rest.PayloadField(key="metadata.parent_email_id"))]) # Correct negation
    ])
    for coll_name in [TEXT_COLLECTION_NAME, MEDIA_COLLECTION_NAME]:
        qdrant_client_instance.delete(collection_name=coll_name, points_selector=rest.FilterSelector(filter=user_email_filter))
    
    print(f"--- Successfully de-synced all emails and attachments for user {user_email} ---")
    return {"status": "success"}
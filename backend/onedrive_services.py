"""
Microsoft OneDrive Services Module
Handles all OneDrive-related operations including:
- File listing and navigation
- File download and content retrieval
- Sync operations
- Metadata extraction
"""

import os
import requests
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
import mimetypes
import base64

from models import User, Connector
from connector_service import ConnectorService
from security import decrypt_token
from database import SessionLocal
from dotenv import load_dotenv

load_dotenv()

# Microsoft Graph API endpoints
GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"
GRAPH_BETA_URL = "https://graph.microsoft.com/beta"


class OneDriveService:
    """Service class for OneDrive operations"""
    
    @staticmethod
    def get_access_token(db: Session, user_id: int) -> str:
        """Get valid access token for OneDrive, refreshing if necessary"""
        connector = db.query(Connector).filter(
            Connector.user_id == user_id,
            Connector.service_name == 'onedrive',
            Connector.is_active == True
        ).first()
        
        if not connector:
            # Delete any inactive connector records
            inactive_connector = db.query(Connector).filter(
                Connector.user_id == user_id,
                Connector.service_name == 'onedrive'
            ).first()
            if inactive_connector:
                db.delete(inactive_connector)
                db.commit()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="OneDrive not connected. Please connect OneDrive from your profile."
            )
        
        # Check if connector has valid tokens
        if not connector.encrypted_access_token or not connector.encrypted_refresh_token:
            # Delete the connector to force reconnection
            db.delete(connector)
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="OneDrive tokens are invalid. Please reconnect OneDrive from your profile."
            )
        
        # Check if token is expired (handle both offset-naive and aware datetimes)
        if connector.token_expiry:
            # Make token_expiry timezone-aware if it isn't already
            token_expiry = connector.token_expiry
            if token_expiry.tzinfo is None:
                token_expiry = token_expiry.replace(tzinfo=timezone.utc)
            
            if datetime.now(timezone.utc) > token_expiry:
                # Refresh the token
                print(f"OneDrive token expired for user {user_id}, refreshing...")
                try:
                    new_token = ConnectorService.refresh_microsoft_token(db, connector)
                    print(f"Successfully refreshed OneDrive token for user {user_id}")
                    return new_token
                except Exception as e:
                    print(f"Failed to refresh OneDrive token for user {user_id}: {e}")
                    error_str = str(e)
                    # Check if it's a JWT or authentication error
                    if "JWT" in error_str or "401" in error_str or "InvalidAuthenticationToken" in error_str:
                        # Delete the connector to force reconnection
                        db.delete(connector)
                        db.commit()
                        raise HTTPException(
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="OneDrive authentication failed. Please reconnect OneDrive from your profile."
                        )
                    raise
        
        # Return existing token
        try:
            token = decrypt_token(connector.encrypted_access_token)
            # Check if token is valid (Microsoft Graph tokens may not always be JWT format)
            # Some tokens are opaque strings without dots
            if not token or token == "":
                print(f"Empty token for user {user_id}")
                # Try to refresh the token
                print(f"Attempting to refresh OneDrive token for user {user_id}")
                new_token = ConnectorService.refresh_microsoft_token(db, connector)
                print(f"Successfully refreshed OneDrive token for user {user_id}")
                return new_token
            
            # Microsoft tokens might be opaque strings, not always JWT
            # Just return the token and let the API call fail if it's invalid
            return token
        except Exception as e:
            print(f"Error decrypting token for user {user_id}: {e}")
            # Try to refresh the token
            try:
                print(f"Attempting to refresh OneDrive token for user {user_id} after decrypt error")
                new_token = ConnectorService.refresh_microsoft_token(db, connector)
                print(f"Successfully refreshed OneDrive token for user {user_id}")
                return new_token
            except Exception as refresh_error:
                print(f"Failed to refresh token after decrypt error: {refresh_error}")
                error_str = str(refresh_error)
                # Check if it's a JWT or authentication error and delete connector
                if "JWT" in error_str or "401" in error_str or "InvalidAuthenticationToken" in error_str:
                    db.delete(connector)
                    db.commit()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid OneDrive access token. Please reconnect OneDrive from your profile."
                )
    
    @staticmethod
    def list_drive_files(db: Session, user_id: int, folder_id: Optional[str] = None) -> List[Dict]:
        """List files in OneDrive, optionally within a specific folder"""
        access_token = OneDriveService.get_access_token(db, user_id)
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        # Build the URL based on whether we're listing root or a specific folder
        if folder_id:
            url = f"{GRAPH_BASE_URL}/me/drive/items/{folder_id}/children"
        else:
            url = f"{GRAPH_BASE_URL}/me/drive/root/children"
        
        # Add query parameters for better data
        params = {
            '$select': 'id,name,size,lastModifiedDateTime,folder,file,createdBy,parentReference,webUrl',
            '$orderby': 'name',
            '$top': 1000  # Get up to 1000 items
        }
        
        response = requests.get(url, headers=headers, params=params)
        
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to list OneDrive files: {response.text}"
            )
        
        data = response.json()
        files = []
        
        for item in data.get('value', []):
            file_info = {
                'id': item['id'],
                'name': item['name'],
                'mimeType': OneDriveService._get_mime_type(item),
                'isFolder': 'folder' in item,
                'size': item.get('size', 0),
                'lastModified': item.get('lastModifiedDateTime'),
                'webUrl': item.get('webUrl'),
                'parentId': item.get('parentReference', {}).get('id')
            }
            files.append(file_info)
        
        return files
    
    @staticmethod
    def get_full_drive_tree(db: Session, user_id: int) -> List[Dict]:
        """Get the complete OneDrive file tree structure"""
        access_token = OneDriveService.get_access_token(db, user_id)
        
        def fetch_folder_contents(folder_id: Optional[str] = None, path: str = "") -> List[Dict]:
            """Recursively fetch folder contents"""
            headers = {
                'Authorization': f'Bearer {access_token}',
                'Content-Type': 'application/json'
            }
            
            if folder_id:
                url = f"{GRAPH_BASE_URL}/me/drive/items/{folder_id}/children"
            else:
                url = f"{GRAPH_BASE_URL}/me/drive/root/children"
            
            params = {
                '$select': 'id,name,size,lastModifiedDateTime,folder,file,createdBy,parentReference,webUrl',
                '$orderby': 'name',
                '$top': 1000
            }
            
            response = requests.get(url, headers=headers, params=params)
            
            if response.status_code != 200:
                print(f"Error fetching folder {folder_id}: {response.text}")
                return []
            
            data = response.json()
            items = []
            
            for item in data.get('value', []):
                full_path = f"{path}/{item['name']}" if path else item['name']
                
                file_info = {
                    'id': item['id'],
                    'name': item['name'],
                    'path': full_path,
                    'mimeType': OneDriveService._get_mime_type(item),
                    'isFolder': 'folder' in item,
                    'size': item.get('size', 0),
                    'lastModified': item.get('lastModifiedDateTime'),
                    'webUrl': item.get('webUrl'),
                    'parentId': item.get('parentReference', {}).get('id'),
                    'children': []
                }
                
                # If it's a folder, recursively fetch its contents
                if file_info['isFolder']:
                    file_info['children'] = fetch_folder_contents(item['id'], full_path)
                
                items.append(file_info)
            
            return items
        
        # Start from root
        return fetch_folder_contents()
    
    @staticmethod
    def get_file_content(db: Session, user_id: int, file_id: str) -> bytes:
        """Download file content from OneDrive"""
        access_token = OneDriveService.get_access_token(db, user_id)
        
        headers = {
            'Authorization': f'Bearer {access_token}'
        }
        
        # Get file metadata first
        metadata_url = f"{GRAPH_BASE_URL}/me/drive/items/{file_id}"
        metadata_response = requests.get(metadata_url, headers=headers)
        
        if metadata_response.status_code != 200:
            raise HTTPException(
                status_code=metadata_response.status_code,
                detail=f"Failed to get file metadata: {metadata_response.text}"
            )
        
        metadata = metadata_response.json()
        
        # Check file size (limit to 100MB for safety)
        file_size = metadata.get('size', 0)
        if file_size > 100 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File too large. Maximum size is 100MB."
            )
        
        # Download file content
        content_url = f"{GRAPH_BASE_URL}/me/drive/items/{file_id}/content"
        content_response = requests.get(content_url, headers=headers, stream=True)
        
        if content_response.status_code != 200:
            raise HTTPException(
                status_code=content_response.status_code,
                detail=f"Failed to download file: {content_response.text}"
            )
        
        return content_response.content
    
    @staticmethod
    def get_file_metadata(db: Session, user_id: int, file_id: str) -> Dict:
        """Get detailed metadata for a file"""
        access_token = OneDriveService.get_access_token(db, user_id)
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        url = f"{GRAPH_BASE_URL}/me/drive/items/{file_id}"
        params = {
            '$expand': 'permissions,thumbnails'
        }
        
        response = requests.get(url, headers=headers, params=params)
        
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to get file metadata: {response.text}"
            )
        
        data = response.json()
        
        return {
            'id': data['id'],
            'name': data['name'],
            'mimeType': OneDriveService._get_mime_type(data),
            'size': data.get('size', 0),
            'createdDateTime': data.get('createdDateTime'),
            'lastModifiedDateTime': data.get('lastModifiedDateTime'),
            'webUrl': data.get('webUrl'),
            'downloadUrl': data.get('@microsoft.graph.downloadUrl'),
            'createdBy': data.get('createdBy', {}).get('user', {}).get('displayName'),
            'lastModifiedBy': data.get('lastModifiedBy', {}).get('user', {}).get('displayName'),
            'parentPath': data.get('parentReference', {}).get('path'),
            'thumbnails': OneDriveService._extract_thumbnails(data.get('thumbnails', []))
        }
    
    @staticmethod
    def search_files(db: Session, user_id: int, query: str) -> List[Dict]:
        """Search for files in OneDrive"""
        access_token = OneDriveService.get_access_token(db, user_id)
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        # Use search endpoint
        url = f"{GRAPH_BASE_URL}/me/drive/search(q='{query}')"
        params = {
            '$select': 'id,name,size,lastModifiedDateTime,folder,file,parentReference,webUrl',
            '$top': 100
        }
        
        response = requests.get(url, headers=headers, params=params)
        
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to search files: {response.text}"
            )
        
        data = response.json()
        files = []
        
        for item in data.get('value', []):
            file_info = {
                'id': item['id'],
                'name': item['name'],
                'mimeType': OneDriveService._get_mime_type(item),
                'isFolder': 'folder' in item,
                'size': item.get('size', 0),
                'lastModified': item.get('lastModifiedDateTime'),
                'webUrl': item.get('webUrl'),
                'parentPath': item.get('parentReference', {}).get('path')
            }
            files.append(file_info)
        
        return files
    
    @staticmethod
    def get_recent_files(db: Session, user_id: int, limit: int = 20) -> List[Dict]:
        """Get recently modified files from OneDrive"""
        access_token = OneDriveService.get_access_token(db, user_id)
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        # Use recent endpoint
        url = f"{GRAPH_BASE_URL}/me/drive/recent"
        params = {
            '$select': 'id,name,size,lastModifiedDateTime,folder,file,parentReference,webUrl',
            '$top': limit
        }
        
        response = requests.get(url, headers=headers, params=params)
        
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to get recent files: {response.text}"
            )
        
        data = response.json()
        files = []
        
        for item in data.get('value', []):
            file_info = {
                'id': item['id'],
                'name': item['name'],
                'mimeType': OneDriveService._get_mime_type(item),
                'isFolder': 'folder' in item,
                'size': item.get('size', 0),
                'lastModified': item.get('lastModifiedDateTime'),
                'webUrl': item.get('webUrl'),
                'parentPath': item.get('parentReference', {}).get('path')
            }
            files.append(file_info)
        
        return files
    
    @staticmethod
    def get_shared_files(db: Session, user_id: int) -> List[Dict]:
        """Get files shared with the user"""
        access_token = OneDriveService.get_access_token(db, user_id)
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        # Use shared with me endpoint
        url = f"{GRAPH_BASE_URL}/me/drive/sharedWithMe"
        params = {
            '$select': 'id,name,size,lastModifiedDateTime,folder,file,remoteItem,webUrl',
            '$top': 100
        }
        
        response = requests.get(url, headers=headers, params=params)
        
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to get shared files: {response.text}"
            )
        
        data = response.json()
        files = []
        
        for item in data.get('value', []):
            # Shared items have a remoteItem property
            remote_item = item.get('remoteItem', item)
            
            file_info = {
                'id': item['id'],
                'name': remote_item.get('name', item.get('name')),
                'mimeType': OneDriveService._get_mime_type(remote_item),
                'isFolder': 'folder' in remote_item,
                'size': remote_item.get('size', 0),
                'lastModified': remote_item.get('lastModifiedDateTime'),
                'webUrl': remote_item.get('webUrl'),
                'sharedBy': remote_item.get('createdBy', {}).get('user', {}).get('displayName'),
                'isShared': True
            }
            files.append(file_info)
        
        return files
    
    @staticmethod
    def perform_delta_sync(db: Session, user_id: int) -> List[Dict]:
        """
        Performs delta sync to detect changes in OneDrive files.
        Returns list of pending updates.
        """
        from models import PendingUpdate, User, SyncedFile
        from google_services import publish_progress
        
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return []
        
        access_token = OneDriveService.get_access_token(db, user_id)
        if not access_token:
            return []
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        publish_progress(user.email, 0, "Checking for OneDrive updates...", is_done=False)
        
        pending_updates = []
        
        # Get delta token from connector record or start fresh
        connector = db.query(Connector).filter(
            Connector.user_id == user_id,
            Connector.service_name == 'onedrive',
            Connector.is_active == True
        ).first()
        
        delta_link = connector.delta_token if connector else None
        
        if not delta_link:
            # Initial delta sync - get starting point
            url = f"{GRAPH_BASE_URL}/me/drive/root/delta"
        else:
            url = delta_link
        
        try:
            response = requests.get(url, headers=headers)
            
            if response.status_code != 200:
                print(f"OneDrive delta sync failed: {response.text}")
                return []
            
            data = response.json()
            changes = data.get('value', [])
            
            for item in changes:
                file_id = item.get('id')
                
                # Skip if update already pending
                if db.query(PendingUpdate).filter_by(
                    user_email=user.email,
                    file_id=file_id,
                    source_type='onedrive'
                ).first():
                    continue
                
                # Check if file is deleted
                if item.get('deleted'):
                    # File was deleted - check if we were tracking it
                    synced_file = db.query(SyncedFile).filter_by(
                        user_email=user.email,
                        file_id=file_id,
                        source_type='onedrive'
                    ).first()
                    
                    if synced_file:
                        new_update = PendingUpdate(
                            user_email=user.email,
                            file_id=file_id,
                            file_name=synced_file.file_name,
                            change_type='deleted',
                            source_type='onedrive'
                        )
                        db.add(new_update)
                        pending_updates.append({
                            'file_id': file_id,
                            'file_name': synced_file.file_name,
                            'change_type': 'deleted',
                            'source_type': 'onedrive'
                        })
                else:
                    # File exists - check if it's new or modified
                    file_name = item.get('name', 'Unnamed')
                    is_folder = 'folder' in item
                    
                    # Skip folders for now
                    if is_folder:
                        continue
                    
                    synced_file = db.query(SyncedFile).filter_by(
                        user_email=user.email,
                        file_id=file_id,
                        source_type='onedrive'
                    ).first()
                    
                    if synced_file:
                        # File exists in synced list - treat as potentially modified
                        # Since we don't store modification times, we'll create an update for the user to review
                        new_update = PendingUpdate(
                            user_email=user.email,
                            file_id=file_id,
                            file_name=file_name,
                            change_type='modified',
                            source_type='onedrive'
                        )
                        db.add(new_update)
                        pending_updates.append({
                            'file_id': file_id,
                            'file_name': file_name,
                            'change_type': 'modified',
                            'source_type': 'onedrive'
                        })
                    else:
                        # New file
                        new_update = PendingUpdate(
                            user_email=user.email,
                            file_id=file_id,
                            file_name=file_name,
                            change_type='added',
                            source_type='onedrive'
                        )
                        db.add(new_update)
                        pending_updates.append({
                            'file_id': file_id,
                            'file_name': file_name,
                            'change_type': 'added',
                            'source_type': 'onedrive'
                        })
            
            # Save delta token for next sync
            delta_token = data.get('@odata.deltaLink')
            if delta_token and connector:
                connector.delta_token = delta_token
                db.commit()
            
            # Notify if there are updates
            if pending_updates:
                publish_progress(user.email, 100, f"Found {len(pending_updates)} OneDrive updates", 
                               is_done=True, event="updates_pending")
            else:
                publish_progress(user.email, 100, "OneDrive is up to date", is_done=True)
            
            return pending_updates
            
        except Exception as e:
            print(f"OneDrive delta sync error: {str(e)}")
            publish_progress(user.email, 100, "OneDrive sync check failed", is_done=True)
            return []
    
    @staticmethod
    def ingest_single_file(db: Session, user_id: int, file_id: str) -> Dict:
        """
        Ingest a single file from OneDrive by downloading it and processing it.
        Similar to Google Drive's ingest_single_drive_file.
        """
        from models import User, SyncedFile
        from google_services import publish_progress
        from ingest import ingest_file
        import tempfile
        
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        access_token = OneDriveService.get_access_token(db, user_id)
        
        headers = {
            'Authorization': f'Bearer {access_token}',
        }
        
        temp_path = None
        try:
            # Get file metadata
            metadata_url = f"{GRAPH_BASE_URL}/me/drive/items/{file_id}"
            metadata_response = requests.get(metadata_url, headers=headers)
            
            if metadata_response.status_code != 200:
                raise HTTPException(
                    status_code=metadata_response.status_code,
                    detail=f"Failed to get file metadata: {metadata_response.text}"
                )
            
            file_metadata = metadata_response.json()
            file_name = file_metadata.get('name', 'Unknown')
            file_size = file_metadata.get('size', 0)
            mime_type = OneDriveService._get_mime_type(file_metadata)
            
            # Skip folders
            if 'folder' in file_metadata:
                print(f"Skipping folder: {file_name}")
                return {"status": "skipped", "reason": "Is a folder"}
            
            # Report starting
            publish_progress(user.email, 10, f"Starting to ingest {file_name} from OneDrive...")
            
            # Download file content
            download_url = f"{GRAPH_BASE_URL}/me/drive/items/{file_id}/content"
            download_response = requests.get(download_url, headers=headers, stream=True)
            
            if download_response.status_code != 200:
                raise HTTPException(
                    status_code=download_response.status_code,
                    detail=f"Failed to download file: {download_response.text}"
                )
            
            # Save to temporary file
            with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{file_name}") as tmp_file:
                temp_path = tmp_file.name
                for chunk in download_response.iter_content(chunk_size=8192):
                    if chunk:
                        tmp_file.write(chunk)
            
            publish_progress(user.email, 50, f"Downloaded {file_name}, processing...")
            
            # Ingest the file - pass file_id as onedrive_file_id for proper categorization
            ingest_file(temp_path, user.email, onedrive_file_id=file_id, file_name=file_name)
            
            # Update or create SyncedFile record
            synced_file = db.query(SyncedFile).filter(
                SyncedFile.file_id == file_id,
                SyncedFile.user_email == user.email
            ).first()
            
            if not synced_file:
                synced_file = SyncedFile(
                    user_email=user.email,
                    file_id=file_id,
                    file_name=file_name,
                    source_type='onedrive'
                )
                db.add(synced_file)
            else:
                synced_file.file_name = file_name
            
            db.commit()
            
            publish_progress(user.email, 100, f"Successfully ingested {file_name}", is_done=True, event="refresh_ui")
            
            return {
                "status": "success",
                "file_id": file_id,
                "file_name": file_name,
                "size": file_size
            }
            
        except Exception as e:
            print(f"Error ingesting OneDrive file {file_id}: {str(e)}")
            publish_progress(user.email, 100, f"Failed to ingest file: {str(e)}", is_done=True)
            raise
        finally:
            # Cleanup temp file
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except:
                    pass
    
    @staticmethod
    def get_storage_quota(db: Session, user_id: int) -> Dict:
        """Get OneDrive storage quota information"""
        access_token = OneDriveService.get_access_token(db, user_id)
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        url = f"{GRAPH_BASE_URL}/me/drive"
        response = requests.get(url, headers=headers)
        
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to get storage quota: {response.text}"
            )
        
        data = response.json()
        quota = data.get('quota', {})
        
        return {
            'total': quota.get('total', 0),
            'used': quota.get('used', 0),
            'remaining': quota.get('remaining', 0),
            'deleted': quota.get('deleted', 0),
            'state': quota.get('state', 'normal'),
            'percentUsed': round((quota.get('used', 0) / quota.get('total', 1)) * 100, 2)
        }
    
    @staticmethod
    def _get_mime_type(item: Dict) -> str:
        """Extract MIME type from OneDrive item"""
        if 'folder' in item:
            return 'application/vnd.google-apps.folder'
        elif 'file' in item:
            file_info = item['file']
            return file_info.get('mimeType', 'application/octet-stream')
        else:
            # Guess from filename
            name = item.get('name', '')
            mime_type, _ = mimetypes.guess_type(name)
            return mime_type or 'application/octet-stream'
    
    @staticmethod
    def _extract_thumbnails(thumbnails: List[Dict]) -> List[Dict]:
        """Extract thumbnail URLs from OneDrive response"""
        result = []
        for thumbnail_set in thumbnails:
            if 'large' in thumbnail_set:
                result.append({
                    'size': 'large',
                    'url': thumbnail_set['large']['url'],
                    'width': thumbnail_set['large'].get('width'),
                    'height': thumbnail_set['large'].get('height')
                })
            if 'medium' in thumbnail_set:
                result.append({
                    'size': 'medium',
                    'url': thumbnail_set['medium']['url'],
                    'width': thumbnail_set['medium'].get('width'),
                    'height': thumbnail_set['medium'].get('height')
                })
            if 'small' in thumbnail_set:
                result.append({
                    'size': 'small',
                    'url': thumbnail_set['small']['url'],
                    'width': thumbnail_set['small'].get('width'),
                    'height': thumbnail_set['small'].get('height')
                })
        return result
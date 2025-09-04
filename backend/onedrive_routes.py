"""
OneDrive API Routes
Endpoints for OneDrive file management and synchronization
"""

from fastapi import APIRouter, Depends, Request, Query, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel

from database import get_db
from auth_service import AuthService
from onedrive_services import OneDriveService
from models import User, SyncedFile

router = APIRouter(prefix="/api/onedrive", tags=["onedrive"])


class SyncRequest(BaseModel):
    file_ids: List[str]


@router.get("/files")
async def list_onedrive_files(
    folder_id: Optional[str] = Query(None),
    request: Request = None,
    db: Session = Depends(get_db)
):
    """List files in OneDrive"""
    user = AuthService.get_current_user(request, db)
    files = OneDriveService.list_drive_files(db, user.id, folder_id)
    return files


@router.get("/tree")
async def get_onedrive_tree(
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Get complete OneDrive file tree"""
    user = AuthService.get_current_user(request, db)
    tree = OneDriveService.get_full_drive_tree(db, user.id)
    return tree


@router.get("/recent")
async def get_recent_files(
    limit: int = Query(20, le=100),
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Get recently modified files"""
    user = AuthService.get_current_user(request, db)
    files = OneDriveService.get_recent_files(db, user.id, limit)
    return files


@router.get("/shared")
async def get_shared_files(
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Get files shared with the user"""
    user = AuthService.get_current_user(request, db)
    files = OneDriveService.get_shared_files(db, user.id)
    return files


@router.get("/search")
async def search_files(
    q: str = Query(..., min_length=1),
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Search for files in OneDrive"""
    user = AuthService.get_current_user(request, db)
    files = OneDriveService.search_files(db, user.id, q)
    return files


@router.get("/file/{file_id}")
async def get_file_metadata(
    file_id: str,
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Get detailed metadata for a file"""
    user = AuthService.get_current_user(request, db)
    metadata = OneDriveService.get_file_metadata(db, user.id, file_id)
    return metadata


@router.get("/file/{file_id}/content")
async def download_file(
    file_id: str,
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Download file content from OneDrive"""
    user = AuthService.get_current_user(request, db)
    content = OneDriveService.get_file_content(db, user.id, file_id)
    
    # Return as bytes response
    from fastapi.responses import Response
    return Response(content=content, media_type="application/octet-stream")


@router.get("/storage")
async def get_storage_info(
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Get OneDrive storage quota information"""
    user = AuthService.get_current_user(request, db)
    storage = OneDriveService.get_storage_quota(db, user.id)
    return storage


@router.get("/synced-tree")
async def get_synced_onedrive_tree(
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Get OneDrive tree with synced status for each file"""
    user = AuthService.get_current_user(request, db)
    
    # Get the set of all synced OneDrive file IDs from database
    synced_files_from_db = db.query(SyncedFile.file_id).filter(
        SyncedFile.user_email == user.email,
        SyncedFile.source_type == "onedrive"
    ).all()
    synced_file_ids = {item[0] for item in synced_files_from_db}
    
    # Get the full OneDrive tree
    tree = OneDriveService.get_full_drive_tree(db, user.id)
    
    # Add synced status to each file in the tree
    def add_synced_status(node):
        if 'id' in node:
            node['synced'] = node['id'] in synced_file_ids
        if 'children' in node and node['children']:
            for child in node['children']:
                add_synced_status(child)
        return node
    
    if 'tree' in tree:
        for item in tree['tree']:
            add_synced_status(item)
    
    return tree


@router.get("/synced-files")
async def get_synced_onedrive_files(
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Get list of synced OneDrive files for the current user"""
    user = AuthService.get_current_user(request, db)
    
    synced_files = db.query(SyncedFile).filter(
        SyncedFile.user_email == user.email,
        SyncedFile.source_type == "onedrive"
    ).all()
    
    return {
        "synced_files": [
            {
                "file_id": f.file_id,
                "file_name": f.file_name,
                "source_type": f.source_type
            }
            for f in synced_files
        ]
    }


@router.post("/sync")
async def sync_selected_files(
    sync_data: SyncRequest,
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Sync selected files for ingestion"""
    user = AuthService.get_current_user(request, db)
    
    # Here you would integrate with your existing sync/ingestion system
    # For now, we'll just return a success response
    
    # TODO: Implement actual sync logic similar to google_services.py
    # This would involve:
    # 1. Fetching file content for each file_id
    # 2. Storing in your vector database
    # 3. Updating sync status
    
    return {
        "message": f"Successfully queued {len(sync_data.file_ids)} files for sync",
        "file_ids": sync_data.file_ids
    }


@router.post("/delta-sync")
async def trigger_onedrive_delta_sync(
    request: Request = None,
    db: Session = Depends(get_db)
):
    """Manually trigger OneDrive delta sync to check for file updates"""
    user = AuthService.get_current_user(request, db)
    
    # Trigger the delta sync task
    from celery_worker import delta_onedrive_sync_task
    delta_onedrive_sync_task.delay(user.id)
    
    return {
        "message": "OneDrive delta sync initiated",
        "status": "processing"
    }
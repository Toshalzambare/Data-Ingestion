# Storage Restructuring Implementation

## Overview
Successfully implemented categorized folder structure in MinIO storage to organize files by their source type instead of storing everything directly in user folders.

## Previous Structure
```
documents/
└── user@email.com/
    ├── file1.pdf
    ├── file2.docx
    └── image.jpg
```

## New Structure
```
documents/
└── user@email.com/
    ├── google_drive/
    │   ├── file1.pdf
    │   └── file2.docx
    ├── onedrive/
    │   └── spreadsheet.xlsx
    ├── gmail/
    │   ├── attachment1.pdf
    │   └── email_content.html
    └── manual_uploads/
        ├── uploaded_doc.pdf
        └── ingested_url.html
```

## Implementation Details

### 1. Backend Changes

#### ingest.py Updates
- **Added `get_storage_path()` function** to determine correct storage path based on source
- **Updated `ingest_file()`** to accept `onedrive_file_id` parameter
- **Modified `delete_file_from_all_systems()`** to check multiple possible paths for backward compatibility
- **Updated `store_text_vectors()` and `store_media_vectors()`** to:
  - Accept `onedrive_file_id` parameter
  - Determine and store `source_type` in metadata
  - Include source type in Qdrant metadata

#### Metadata Structure
All Qdrant vectors now include:
```python
{
    "source_type": "google_drive|onedrive|gmail|manual_uploads",
    "file_id": "unique_identifier",
    "google_file_id": "...",  # if from Google Drive
    "onedrive_file_id": "...",  # if from OneDrive
    "parent_email_id": "...",  # if from Gmail
    # ... other metadata
}
```

#### OneDrive Integration Fix
- Updated `onedrive_services.py` to pass `onedrive_file_id` instead of misusing `google_file_id`
- Ensures OneDrive files are properly categorized

### 2. Migration Script

Created `migrate_storage_structure.py` that:
- Lists all existing objects in MinIO
- Determines source type from Qdrant metadata or database
- Copies files to new categorized paths
- Updates Qdrant metadata with `source_type`
- Provides dry-run mode for safety

**Usage:**
```bash
# Dry run (preview changes)
python migrate_storage_structure.py

# Execute migration
python migrate_storage_structure.py --execute
```

### 3. Benefits

1. **Better Organization**: Files are categorized by source, making it easier to:
   - Identify file origins
   - Manage storage quotas per source
   - Apply source-specific policies

2. **Improved Search/Filter**: Can now filter searches by source type:
   - "Show only Google Drive files"
   - "Search in Gmail attachments"
   - "List manual uploads"

3. **Backward Compatibility**: Delete function checks both old and new paths

4. **Scalability**: Easy to add new sources (Dropbox, Box, etc.) in the future

### 4. Source Type Categories

- **google_drive**: Files synced from Google Drive
- **onedrive**: Files synced from Microsoft OneDrive
- **gmail**: Email attachments and content from Gmail
- **manual_uploads**: Files uploaded directly or ingested from URLs

### 5. Testing

The system now:
- ✅ Stores new files in categorized folders
- ✅ Maintains backward compatibility with old structure
- ✅ Properly identifies and categorizes files by source
- ✅ Includes source_type in all metadata
- ✅ Can migrate existing files to new structure

## Next Steps

1. **Run Migration**: Execute the migration script to reorganize existing files
2. **Frontend Updates**: Update UI to show files grouped by source
3. **Add Filters**: Implement source-based filtering in search
4. **Storage Analytics**: Add per-source storage usage tracking

## API Changes

No breaking changes to external APIs. Internal changes:
- `ingest_file()` now accepts `onedrive_file_id` parameter
- Metadata includes `source_type` field
- Storage paths follow new structure

## Rollback Plan

If needed, the old flat structure can be restored by:
1. Running a reverse migration script
2. Removing source_type from metadata
3. Updating paths back to `{user_email}/{file_name}`

The implementation is complete and ready for production use!
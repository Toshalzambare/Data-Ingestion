from database import SessionLocal
from sqlalchemy import text

db = SessionLocal()
try:
    # Check synced_files columns
    print("Checking synced_files table...")
    result = db.execute(text("""
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name = 'synced_files'
        ORDER BY ordinal_position
    """))
    columns = [row[0] for row in result]
    print("Columns in synced_files table:")
    for col in columns:
        print(f"  - {col}")
        
    # Check if source_type exists
    if 'source_type' not in columns:
        print("\nAdding source_type column to synced_files...")
        db.execute(text("ALTER TABLE synced_files ADD COLUMN source_type VARCHAR DEFAULT 'google_drive'"))
        db.commit()
        print("SUCCESS: source_type column added to synced_files")
    else:
        print("\nSUCCESS: source_type column already exists in synced_files")
    
    # Update alembic version to mark migrations as applied
    print("\nUpdating alembic version table...")
    # Mark the source_type migrations as applied
    db.execute(text("UPDATE alembic_version SET version_num = 'add_source_type_002' WHERE version_num = 'add_source_type_001'"))
    db.commit()
    print("SUCCESS: Alembic version updated")
        
finally:
    db.close()

print("\nAll database fixes applied successfully!")
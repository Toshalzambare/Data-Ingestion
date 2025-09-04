from database import SessionLocal
from sqlalchemy import text

db = SessionLocal()
try:
    # Check pending_updates columns
    result = db.execute(text("""
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name = 'pending_updates'
        ORDER BY ordinal_position
    """))
    columns = [row[0] for row in result]
    print("Columns in pending_updates table:")
    for col in columns:
        print(f"  - {col}")
        
    # Check if source_type exists
    if 'source_type' not in columns:
        print("\nWARNING: source_type column is MISSING - needs to be added")
        
        # Add the missing column
        print("\nAdding source_type column...")
        db.execute(text("ALTER TABLE pending_updates ADD COLUMN source_type VARCHAR DEFAULT 'google_drive'"))
        db.commit()
        print("SUCCESS: source_type column added successfully")
    else:
        print("\nSUCCESS: source_type column already exists")
        
finally:
    db.close()
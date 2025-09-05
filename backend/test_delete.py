from ingest import delete_file_from_all_systems

# Test deletion for a Google Drive file
user_email = "69legendt@gmail.com"
file_name = "sample.pdf"
google_file_id = "1IMFQjJk-ftDSv4jTJ04aA_UDQIs6czI_"

print("Testing deletion of Google Drive file...")
delete_file_from_all_systems(user_email, file_name, google_file_id=google_file_id)
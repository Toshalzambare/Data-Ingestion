from minio import Minio

minio_client = Minio('localhost:9000', access_key='minioadmin', secret_key='minioadmin', secure=False)

print('All files in MinIO documents bucket:')
objects = list(minio_client.list_objects('documents', recursive=True))
for obj in objects:
    print(f'  {obj.object_name}')
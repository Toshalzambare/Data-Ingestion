#!/bin/bash

echo "============================================================"
echo "COMPLETE SYSTEM CLEANUP"
echo "============================================================"
echo "WARNING: This will DELETE ALL DATA including:"
echo "- All user accounts and profiles"
echo "- All files from MinIO storage"
echo "- All vectors from Qdrant"
echo "- All database records"
echo "============================================================"
echo ""
echo "Press Ctrl+C to cancel or Enter to continue..."
read

# Get the directory of this script
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

python cleanup_scripts.py --mode complete
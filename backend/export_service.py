"""
Advanced Export Service
Handles various export formats and batch operations for chat data
"""

import json
import csv
import io
import zipfile
from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
import markdown
import pdfkit
from docx import Document
from docx.shared import Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

class ExportService:
    """Service for exporting chat data in various formats"""
    
    @staticmethod
    def export_to_json(
        chat_sessions: List[Dict[str, Any]],
        include_metadata: bool = True,
        pretty_print: bool = True
    ) -> str:
        """Export chat sessions to JSON format"""
        
        export_data = {
            "export_date": datetime.utcnow().isoformat(),
            "total_chats": len(chat_sessions),
            "chats": []
        }
        
        for session in chat_sessions:
            chat_data = {
                "id": session.get("id"),
                "title": session.get("title"),
                "created_at": session.get("created_at"),
                "updated_at": session.get("updated_at"),
                "messages": session.get("messages", [])
            }
            
            if include_metadata:
                chat_data["metadata"] = {
                    "is_focus_mode": session.get("is_focus_mode", False),
                    "focus_files": session.get("focus_files", []),
                    "tags": session.get("tags", []),
                    "is_pinned": session.get("is_pinned", False),
                    "message_count": len(session.get("messages", []))
                }
            
            export_data["chats"].append(chat_data)
        
        if pretty_print:
            return json.dumps(export_data, indent=2, ensure_ascii=False)
        else:
            return json.dumps(export_data, ensure_ascii=False)
    
    @staticmethod
    def export_to_markdown(
        chat_sessions: List[Dict[str, Any]],
        include_toc: bool = True
    ) -> str:
        """Export chat sessions to Markdown format"""
        
        md_content = []
        
        # Header
        md_content.append("# Chat Export")
        md_content.append(f"\n*Exported on {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC*\n")
        
        # Table of Contents
        if include_toc and len(chat_sessions) > 1:
            md_content.append("## Table of Contents\n")
            for i, session in enumerate(chat_sessions, 1):
                title = session.get("title", f"Chat {i}")
                md_content.append(f"{i}. [{title}](#{i}-{title.lower().replace(' ', '-')})")
            md_content.append("")
        
        # Chat Sessions
        for i, session in enumerate(chat_sessions, 1):
            title = session.get("title", f"Chat {i}")
            md_content.append(f"\n## {i}. {title}\n")
            
            # Metadata
            created = session.get("created_at", "Unknown")
            md_content.append(f"**Created:** {created}  ")
            
            if session.get("tags"):
                tags = ", ".join(f"`{tag}`" for tag in session["tags"])
                md_content.append(f"**Tags:** {tags}  ")
            
            if session.get("is_focus_mode"):
                md_content.append(f"**Focus Mode:** Enabled  ")
                if session.get("focus_files"):
                    files = ", ".join(session["focus_files"])
                    md_content.append(f"**Focus Files:** {files}  ")
            
            md_content.append("")
            
            # Messages
            md_content.append("### Conversation\n")
            for msg in session.get("messages", []):
                sender = msg.get("sender", "unknown")
                content = msg.get("content", msg.get("text", ""))
                
                if sender == "user":
                    md_content.append(f"**User:** {content}\n")
                else:
                    md_content.append(f"**Assistant:** {content}\n")
            
            md_content.append("---")
        
        return "\n".join(md_content)
    
    @staticmethod
    def export_to_html(
        chat_sessions: List[Dict[str, Any]],
        include_styling: bool = True,
        dark_mode: bool = True
    ) -> str:
        """Export chat sessions to HTML format"""
        
        # Convert markdown to HTML
        md_content = ExportService.export_to_markdown(chat_sessions, include_toc=True)
        html_body = markdown.markdown(
            md_content, 
            extensions=['extra', 'codehilite', 'toc', 'tables']
        )
        
        # Add styling
        if include_styling:
            style = ExportService._get_html_style(dark_mode)
            html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Chat Export - {datetime.utcnow().strftime('%Y-%m-%d')}</title>
    <style>{style}</style>
</head>
<body>
    <div class="container">
        {html_body}
    </div>
    <script>{ExportService._get_html_script()}</script>
</body>
</html>
"""
        else:
            html = html_body
        
        return html
    
    @staticmethod
    def export_to_pdf(
        chat_sessions: List[Dict[str, Any]],
        output_path: Optional[str] = None
    ) -> bytes:
        """Export chat sessions to PDF format"""
        
        try:
            # Generate HTML first
            html_content = ExportService.export_to_html(chat_sessions, include_styling=True)
            
            # Configure PDF options
            options = {
                'page-size': 'A4',
                'margin-top': '20mm',
                'margin-right': '15mm',
                'margin-bottom': '20mm',
                'margin-left': '15mm',
                'encoding': "UTF-8",
                'no-outline': None,
                'enable-local-file-access': None
            }
            
            # Generate PDF
            if output_path:
                pdfkit.from_string(html_content, output_path, options=options)
                with open(output_path, 'rb') as f:
                    return f.read()
            else:
                return pdfkit.from_string(html_content, False, options=options)
        except Exception as e:
            # Fallback to HTML if PDF generation fails
            print(f"PDF generation failed: {e}. Returning HTML as fallback.")
            return ExportService.export_to_html(chat_sessions, include_styling=True).encode('utf-8')
    
    @staticmethod
    def export_to_docx(
        chat_sessions: List[Dict[str, Any]]
    ) -> io.BytesIO:
        """Export chat sessions to DOCX format"""
        
        doc = Document()
        
        # Title
        title = doc.add_heading('Chat Export', 0)
        title.alignment = 1  # Center
        
        # Export date
        date_para = doc.add_paragraph(f'Exported on {datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")} UTC')
        date_para.alignment = 1
        
        doc.add_page_break()
        
        # Chat sessions
        for i, session in enumerate(chat_sessions, 1):
            # Session title
            session_title = session.get("title", f"Chat {i}")
            doc.add_heading(session_title, 1)
            
            # Metadata
            metadata = doc.add_paragraph()
            metadata.add_run("Created: ").bold = True
            metadata.add_run(session.get("created_at", "Unknown"))
            
            if session.get("tags"):
                metadata.add_run("\nTags: ").bold = True
                metadata.add_run(", ".join(session["tags"]))
            
            # Messages
            doc.add_heading("Conversation", 2)
            
            for msg in session.get("messages", []):
                sender = msg.get("sender", "unknown")
                content = msg.get("content", msg.get("text", ""))
                
                msg_para = doc.add_paragraph()
                
                if sender == "user":
                    run = msg_para.add_run("User: ")
                    run.bold = True
                    run.font.color.rgb = RGBColor(0, 0, 255)
                else:
                    run = msg_para.add_run("Assistant: ")
                    run.bold = True
                    run.font.color.rgb = RGBColor(0, 128, 0)
                
                msg_para.add_run(content)
            
            if i < len(chat_sessions):
                doc.add_page_break()
        
        # Save to BytesIO
        docx_file = io.BytesIO()
        doc.save(docx_file)
        docx_file.seek(0)
        
        return docx_file
    
    @staticmethod
    def export_to_csv(
        chat_sessions: List[Dict[str, Any]]
    ) -> str:
        """Export chat sessions to CSV format"""
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Header
        writer.writerow([
            "Chat ID", "Chat Title", "Created At", "Updated At",
            "Message Sender", "Message Content", "Message Timestamp",
            "Is Focus Mode", "Tags", "Is Pinned"
        ])
        
        # Data rows
        for session in chat_sessions:
            base_row = [
                session.get("id"),
                session.get("title"),
                session.get("created_at"),
                session.get("updated_at")
            ]
            
            messages = session.get("messages", [])
            if messages:
                for msg in messages:
                    row = base_row + [
                        msg.get("sender"),
                        msg.get("content", msg.get("text", "")),
                        msg.get("timestamp", ""),
                        session.get("is_focus_mode", False),
                        ", ".join(session.get("tags", [])),
                        session.get("is_pinned", False)
                    ]
                    writer.writerow(row)
            else:
                # Write session info even if no messages
                row = base_row + [
                    "", "", "",
                    session.get("is_focus_mode", False),
                    ", ".join(session.get("tags", [])),
                    session.get("is_pinned", False)
                ]
                writer.writerow(row)
        
        return output.getvalue()
    
    @staticmethod
    def export_to_excel(
        chat_sessions: List[Dict[str, Any]]
    ) -> io.BytesIO:
        """Export chat sessions to Excel format with formatting"""
        
        wb = Workbook()
        
        # Summary sheet
        summary_sheet = wb.active
        summary_sheet.title = "Summary"
        
        # Summary headers
        summary_headers = ["Chat ID", "Title", "Created", "Messages", "Tags", "Focus Mode", "Pinned"]
        for col, header in enumerate(summary_headers, 1):
            cell = summary_sheet.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
            cell.alignment = Alignment(horizontal="center")
        
        # Summary data
        for row, session in enumerate(chat_sessions, 2):
            summary_sheet.cell(row=row, column=1, value=session.get("id"))
            summary_sheet.cell(row=row, column=2, value=session.get("title"))
            summary_sheet.cell(row=row, column=3, value=session.get("created_at"))
            summary_sheet.cell(row=row, column=4, value=len(session.get("messages", [])))
            summary_sheet.cell(row=row, column=5, value=", ".join(session.get("tags", [])))
            summary_sheet.cell(row=row, column=6, value="Yes" if session.get("is_focus_mode") else "No")
            summary_sheet.cell(row=row, column=7, value="Yes" if session.get("is_pinned") else "No")
        
        # Individual chat sheets (limit to 10 for performance)
        for i, session in enumerate(chat_sessions[:10], 1):
            sheet_title = f"Chat_{i}"[:31]  # Excel sheet name limit
            chat_sheet = wb.create_sheet(title=sheet_title)
            
            # Chat info
            chat_sheet.cell(row=1, column=1, value="Title:")
            chat_sheet.cell(row=1, column=2, value=session.get("title"))
            chat_sheet.cell(row=2, column=1, value="Created:")
            chat_sheet.cell(row=2, column=2, value=session.get("created_at"))
            
            # Messages header
            chat_sheet.cell(row=4, column=1, value="Sender")
            chat_sheet.cell(row=4, column=2, value="Message")
            chat_sheet.cell(row=4, column=1).font = Font(bold=True)
            chat_sheet.cell(row=4, column=2).font = Font(bold=True)
            
            # Messages
            for msg_row, msg in enumerate(session.get("messages", []), 5):
                chat_sheet.cell(row=msg_row, column=1, value=msg.get("sender"))
                chat_sheet.cell(row=msg_row, column=2, value=msg.get("content", msg.get("text", "")))
        
        # Save to BytesIO
        excel_file = io.BytesIO()
        wb.save(excel_file)
        excel_file.seek(0)
        
        return excel_file
    
    @staticmethod
    def create_batch_export(
        chat_sessions: List[Dict[str, Any]],
        formats: List[str]
    ) -> io.BytesIO:
        """Create a ZIP file containing exports in multiple formats"""
        
        zip_buffer = io.BytesIO()
        
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            
            for format_type in formats:
                if format_type == "json":
                    content = ExportService.export_to_json(chat_sessions)
                    zip_file.writestr(f"chat_export_{timestamp}.json", content)
                
                elif format_type == "markdown":
                    content = ExportService.export_to_markdown(chat_sessions)
                    zip_file.writestr(f"chat_export_{timestamp}.md", content)
                
                elif format_type == "html":
                    content = ExportService.export_to_html(chat_sessions)
                    zip_file.writestr(f"chat_export_{timestamp}.html", content)
                
                elif format_type == "csv":
                    content = ExportService.export_to_csv(chat_sessions)
                    zip_file.writestr(f"chat_export_{timestamp}.csv", content)
                
                elif format_type == "docx":
                    docx_buffer = ExportService.export_to_docx(chat_sessions)
                    zip_file.writestr(f"chat_export_{timestamp}.docx", docx_buffer.getvalue())
                
                elif format_type == "excel":
                    excel_buffer = ExportService.export_to_excel(chat_sessions)
                    zip_file.writestr(f"chat_export_{timestamp}.xlsx", excel_buffer.getvalue())
        
        zip_buffer.seek(0)
        return zip_buffer
    
    @staticmethod
    def _get_html_style(dark_mode: bool = True) -> str:
        """Get CSS styling for HTML export"""
        
        if dark_mode:
            return """
                body {
                    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                    background: #0a0e27;
                    color: #ffffff;
                    line-height: 1.6;
                    padding: 20px;
                }
                .container {
                    max-width: 900px;
                    margin: 0 auto;
                    background: #1a1f3a;
                    padding: 30px;
                    border-radius: 12px;
                    box-shadow: 0 4px 20px rgba(0,0,0,0.3);
                }
                h1, h2, h3 {
                    color: #818cf8;
                }
                strong {
                    color: #6366f1;
                }
                code {
                    background: #2a3150;
                    padding: 2px 6px;
                    border-radius: 4px;
                    color: #f59e0b;
                }
                blockquote {
                    border-left: 4px solid #6366f1;
                    padding-left: 20px;
                    margin: 20px 0;
                    color: #b8c5d6;
                }
                hr {
                    border: none;
                    border-top: 1px solid #2a3150;
                    margin: 30px 0;
                }
                a {
                    color: #818cf8;
                    text-decoration: none;
                }
                a:hover {
                    text-decoration: underline;
                }
            """
        else:
            return """
                body {
                    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                    background: #f9fafb;
                    color: #1f2937;
                    line-height: 1.6;
                    padding: 20px;
                }
                .container {
                    max-width: 900px;
                    margin: 0 auto;
                    background: white;
                    padding: 30px;
                    border-radius: 12px;
                    box-shadow: 0 4px 20px rgba(0,0,0,0.1);
                }
                h1, h2, h3 {
                    color: #4f46e5;
                }
                strong {
                    color: #6366f1;
                }
                code {
                    background: #f3f4f6;
                    padding: 2px 6px;
                    border-radius: 4px;
                    color: #dc2626;
                }
                blockquote {
                    border-left: 4px solid #6366f1;
                    padding-left: 20px;
                    margin: 20px 0;
                    color: #6b7280;
                }
                hr {
                    border: none;
                    border-top: 1px solid #e5e7eb;
                    margin: 30px 0;
                }
                a {
                    color: #4f46e5;
                    text-decoration: none;
                }
                a:hover {
                    text-decoration: underline;
                }
            """
    
    @staticmethod
    def _get_html_script() -> str:
        """Get JavaScript for HTML export interactivity"""
        
        return """
            // Add copy button to code blocks
            document.querySelectorAll('pre code').forEach(block => {
                const button = document.createElement('button');
                button.textContent = 'Copy';
                button.style.cssText = 'position: absolute; top: 5px; right: 5px; padding: 5px 10px; background: #6366f1; color: white; border: none; border-radius: 4px; cursor: pointer;';
                button.onclick = () => {
                    navigator.clipboard.writeText(block.textContent);
                    button.textContent = 'Copied!';
                    setTimeout(() => button.textContent = 'Copy', 2000);
                };
                block.parentElement.style.position = 'relative';
                block.parentElement.appendChild(button);
            });
            
            // Add smooth scrolling
            document.querySelectorAll('a[href^="#"]').forEach(anchor => {
                anchor.addEventListener('click', function (e) {
                    e.preventDefault();
                    const target = document.querySelector(this.getAttribute('href'));
                    if (target) {
                        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
                    }
                });
            });
        """
from django.contrib import admin
from .models import PDFDocument


@admin.register(PDFDocument)
class PDFDocumentAdmin(admin.ModelAdmin):
    list_display = ['file_name', 'uploaded_at', 'text_preview']
    list_filter = ['uploaded_at']
    search_fields = ['file_name', 'extracted_text']
    readonly_fields = ['uploaded_at']
    
    def text_preview(self, obj):
        """Show first 100 characters of extracted text"""
        if obj.extracted_text:
            return obj.extracted_text[:100] + '...' if len(obj.extracted_text) > 100 else obj.extracted_text
        return 'No text extracted'
    text_preview.short_description = 'Text Preview'

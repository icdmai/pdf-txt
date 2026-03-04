from django.db import models
from django.utils import timezone


class PDFDocument(models.Model):
    """Model to store PDF file and parsed bill data in fixed columns."""
    file = models.FileField(upload_to='pdfs/')
    uploaded_at = models.DateTimeField(default=timezone.now)
    extracted_text = models.TextField(blank=True)
    file_name = models.CharField(max_length=255, blank=True)
    # Parsed bill row (Firm_Name, Address, Bill_No, Amount, CGST, SGST, etc.) – stored once after extraction
    parsed_data = models.JSONField(default=dict, blank=True)
    
    class Meta:
        ordering = ['-uploaded_at']
    
    def __str__(self):
        return self.file_name or self.file.name

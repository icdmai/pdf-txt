from django import forms


class PDFUploadForm(forms.Form):
    """Form for uploading PDF files"""
    pdf_file = forms.FileField(
        label='Select PDF File',
        help_text='Upload a PDF file to convert to text',
        widget=forms.FileInput(attrs={
            'class': 'form-control',
            'accept': '.pdf',
        })
    )

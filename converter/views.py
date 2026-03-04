from django.shortcuts import render, redirect
from django.http import JsonResponse, HttpResponse
from django.contrib import messages
from .forms import PDFUploadForm
from .models import PDFDocument
from .utils import extract_text_from_pdf, parse_bill_text_to_row, BILL_CSV_COLUMNS
import csv
import io
import os


def home(request):
    """Home page with PDF upload form"""
    form = PDFUploadForm()
    recent_documents = PDFDocument.objects.all()[:10]
    
    context = {
        'form': form,
        'recent_documents': recent_documents,
    }
    return render(request, 'converter/home.html', context)


def upload_pdf(request):
    """Handle PDF upload and conversion"""
    if request.method == 'POST':
        form = PDFUploadForm(request.POST, request.FILES)
        if form.is_valid():
            pdf_file = request.FILES['pdf_file']
            
            # Validate file extension
            if not pdf_file.name.lower().endswith('.pdf'):
                messages.error(request, 'Please upload a valid PDF file.')
                return redirect('home')
            
            # Create PDFDocument instance
            pdf_doc = PDFDocument(file=pdf_file, file_name=pdf_file.name)
            pdf_doc.save()
            
            try:
                # Extract text from PDF
                extracted_text = extract_text_from_pdf(pdf_doc.file.path)
                pdf_doc.extracted_text = extracted_text
                # Interpret and store in fixed columns (Firm_Name, Address, Bill_No, Amount, CGST, SGST, etc.)
                pdf_doc.parsed_data = parse_bill_text_to_row(extracted_text)
                pdf_doc.save()
                
                messages.success(request, 'PDF converted successfully!')
                return redirect('view_text', pk=pdf_doc.pk)
            except Exception as e:
                messages.error(request, f'Error converting PDF: {str(e)}')
                pdf_doc.delete()  # Clean up if conversion fails
                return redirect('home')
    else:
        form = PDFUploadForm()
    
    return render(request, 'converter/home.html', {'form': form})


def view_text(request, pk):
    """Display extracted text from PDF"""
    try:
        pdf_doc = PDFDocument.objects.get(pk=pk)
        context = {
            'pdf_doc': pdf_doc,
        }
        return render(request, 'converter/view_text.html', context)
    except PDFDocument.DoesNotExist:
        messages.error(request, 'PDF document not found.')
        return redirect('home')


def download_text(request, pk):
    """Download extracted text as a .txt file"""
    try:
        pdf_doc = PDFDocument.objects.get(pk=pk)
        response = HttpResponse(pdf_doc.extracted_text, content_type='text/plain')
        response['Content-Disposition'] = f'attachment; filename="{pdf_doc.file_name.replace(".pdf", ".txt")}"'
        return response
    except PDFDocument.DoesNotExist:
        messages.error(request, 'PDF document not found.')
        return redirect('home')


def _get_parsed_row(pdf_doc):
    """Use stored parsed_data if present; else parse and return row (no save)."""
    if pdf_doc.parsed_data and isinstance(pdf_doc.parsed_data, dict):
        row = {k: (pdf_doc.parsed_data.get(k) or '') for k in BILL_CSV_COLUMNS}
        return row
    return parse_bill_text_to_row(pdf_doc.extracted_text)


def download_csv(request, pk):
    """Download this bill only as CSV (one row, fixed columns)."""
    try:
        pdf_doc = PDFDocument.objects.get(pk=pk)
        row = _get_parsed_row(pdf_doc)
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=BILL_CSV_COLUMNS, extrasaction='ignore')
        writer.writeheader()
        writer.writerow(row)
        buffer.seek(0)
        response = HttpResponse(buffer.getvalue(), content_type='text/csv')
        csv_name = pdf_doc.file_name.replace('.pdf', '.csv')
        response['Content-Disposition'] = f'attachment; filename="{csv_name}"'
        return response
    except PDFDocument.DoesNotExist:
        messages.error(request, 'PDF document not found.')
        return redirect('home')


def download_all_csv(request):
    """Download ONE CSV with ALL bills – each row from stored parsed_data (fixed columns)."""
    docs = PDFDocument.objects.all().order_by('-uploaded_at')
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=BILL_CSV_COLUMNS, extrasaction='ignore')
    writer.writeheader()
    for pdf_doc in docs:
        row = _get_parsed_row(pdf_doc)
        writer.writerow(row)
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="bills_export.csv"'
    return response

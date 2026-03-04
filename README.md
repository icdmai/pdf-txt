# PDF to Text Converter

A Django web application for converting PDF files to plain text format.

## Features

- Upload PDF files through a web interface
- Extract text from PDF documents
- View extracted text online
- Download extracted text as .txt files
- View conversion history

## Installation

1. **Create a virtual environment** (recommended):
```bash
python -m venv venv
```

2. **Activate the virtual environment**:
   - On Windows:
   ```bash
   venv\Scripts\activate
   ```
   - On Linux/Mac:
   ```bash
   source venv/bin/activate
   ```

3. **Install dependencies**:
```bash
pip install -r requirements.txt
```

4. **Run migrations**:
```bash
python manage.py migrate
```

5. **Create a superuser** (optional, for admin access):
```bash
python manage.py createsuperuser
```

6. **Run the development server**:
```bash
python manage.py runserver
```

7. **Access the application**:
   - Open your browser and go to: `http://127.0.0.1:8000/`
   - Admin panel: `http://127.0.0.1:8000/admin/`

## Usage

1. Navigate to the home page
2. Click "Choose File" and select a PDF file
3. Click "Convert to Text"
4. View the extracted text
5. Optionally download the text as a .txt file

## Technologies Used

- Django 4.2+
- PyPDF2 - PDF text extraction
- pdfplumber - Advanced PDF text extraction
- Bootstrap 5 - UI framework

## Project Structure

```
pdf-txt/
├── converter/          # Main app for PDF conversion
│   ├── models.py       # PDFDocument model
│   ├── views.py        # View functions
│   ├── forms.py        # Upload form
│   ├── utils.py        # PDF extraction utilities
│   └── templates/      # HTML templates
├── pdf_converter/      # Django project settings
│   ├── settings.py     # Project configuration
│   └── urls.py         # URL routing
├── manage.py           # Django management script
└── requirements.txt    # Python dependencies
```

## Database (MySQL)

The app uses **MySQL** with the same `.env` as your other projects:

- `DB_NAME` – database name (e.g. `pdf_converter`)
- `DB_USER` – MySQL user (e.g. `root`)
- `DB_PASSWORD` – MySQL password
- `DB_HOST` – host (e.g. `localhost`)
- `DB_PORT` – port (default: `3306`)

Create the database in MySQL, then run `python manage.py migrate`. Optional: set `DB_USE_SQLITE=1` in `.env` to use SQLite instead.

## AI bill extraction (optional)

Bill text is mapped to CSV columns (Firm_Name, Address, Bill_No, Amount, CGST, SGST, etc.) using either **rules** or an **AI/LM**:

- **OpenAI:** Set `OPENAI_API_KEY` (and optionally `OPENAI_MODEL`, default `gpt-4o-mini`) in `.env`. The app will use the API to interpret bill text and fill the columns.
- **Ollama (local):** Install [Ollama](https://ollama.com), run e.g. `ollama run llama3.2`, then set `OLLAMA_URL=http://localhost:11434` and optionally `OLLAMA_MODEL=llama3.2` in `.env`.

If no LM is configured, the built-in rule-based parser is used. Install with `pip install -r requirements.txt` (includes `openai` for the API).

## Notes

- The application uses both pdfplumber and PyPDF2 for text extraction, with pdfplumber as the primary method
- Uploaded PDFs are stored in the `media/pdfs/` directory
- The database is MySQL (connection in `pdf_converter/settings.py`)

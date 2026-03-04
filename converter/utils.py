"""
PDF text extraction and bill text interpretation.
Line-by-line recognition with flexible labels so data is mapped to fixed CSV columns.
"""
import re
import pdfplumber
import PyPDF2

# Fixed CSV format – all exports use these columns
BILL_CSV_COLUMNS = [
    'Firm_Name',
    'Address',
    'City_State_Pin',
    'GSTIN',
    'Bill_No',
    'Bill_Date',
    'Description',
    'Amount',
    'CGST',
    'SGST',
    'Total',
]

# Labels that map to our columns (order matters: first match wins for amounts)
LABEL_TO_COLUMN = [
    (['invoice no', 'invoice no.', 'inv no', 'inv no.', 'bill no', 'bill no.', 'bill #', 'invoice #', 'ref no', 'order no', 'voucher no'], 'Bill_No'),
    (['bill date', 'invoice date', 'date', 'dated', 'dt.', 'dt'], 'Bill_Date'),
    (['taxable value', 'taxable amount', 'subtotal', 'sub total', 'amount', 'base amount', 'assessable value'], 'Amount'),
    (['cgst', 'central gst', 'central tax'], 'CGST'),
    (['sgst', 'state gst', 'state tax'], 'SGST'),
    (['grand total', 'total', 'amount payable', 'balance due', 'net amount', 'sum total', 'total amount', 'bill amount', 'payable'], 'Total'),
]

# Amount regex: Rs. 1,234.56 or 1234.00 or 1,234.56 at end or after colon
AMOUNT_RE = re.compile(r'(?:Rs\.?|INR|\$|\€|£)?\s*([\d,]+(?:\.\d{2})?)\s*$|(?:Rs\.?|INR|\$|\€|£)?\s*([\d,]+(?:\.\d{2})?)', re.IGNORECASE)
# Date regex
DATE_RE = re.compile(r'(\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{2,4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{2,4})', re.IGNORECASE)
# GSTIN 15 char
GSTIN_RE = re.compile(r'\b(\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d][A-Z]\d{4}[A-Z]\d[ZA-Z]\d)\b')


def _to_num(s):
    if not s:
        return None
    try:
        return round(float(re.sub(r'[^\d.]', '', s)), 2)
    except (ValueError, TypeError):
        return None


def _normalize_line(s):
    """Single spaces, strip."""
    return ' '.join((s or '').split()).strip()


def _get_lines(text):
    """Split into lines by newline and by 2+ spaces (PDFs often have no newlines)."""
    text = (text or '').strip()
    by_newline = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(by_newline) <= 1 and len(text) > 80:
        by_newline = [s.strip() for s in re.split(r'\s{2,}', text) if s.strip()]
    return by_newline


def _extract_amount_from_line(line):
    """Return first amount found in line (e.g. 1234.56) or None."""
    line = _normalize_line(line)
    for m in AMOUNT_RE.finditer(line):
        for g in m.groups():
            if g:
                n = _to_num(g)
                if n is not None and 0 < n < 1e10:
                    return str(round(n, 2)), g
    return None


def _extract_date_from_line(line):
    m = DATE_RE.search(line)
    return m.group(1).strip() if m else None


def _extract_value_after_label(line, label_keys):
    """If line starts with one of label_keys (e.g. 'Invoice No'), return rest of line as value."""
    line_norm = _normalize_line(line).lower()
    for key in label_keys:
        if line_norm.startswith(key) or key + ':' in line_norm or key + ' ' in line_norm:
            # Value is after the label; label can have : or space
            rest = line
            for sep in [':', '\t']:
                if sep in rest and rest.split(sep, 1)[0].strip().lower().replace('.', '') == key.replace('.', ''):
                    rest = rest.split(sep, 1)[1].strip()
                    break
            if rest == line:
                rest = line[len(key):].lstrip(' :\t')
            return _normalize_line(rest)[:200] if rest else None
    return None


def _parse_line_for_labels(line, row):
    """Check if line contains any known label (Bill No, Date, Amount, CGST, SGST, Total); update row."""
    line_norm = _normalize_line(line)
    if not line_norm or len(line_norm) < 2:
        return
    lower = line_norm.lower()

    # Bill_No: "Invoice No. INV-123" or "Bill No : 12345" or "Inv No 123"
    for labels, col in LABEL_TO_COLUMN:
        if col != 'Bill_No':
            continue
        for lab in labels:
            if lab in lower:
                after = line_norm[lower.index(lab) + len(lab):].lstrip(' :.\t')
                after = _normalize_line(after)
                if after and re.search(r'[A-Za-z0-9]', after):
                    row['Bill_No'] = re.sub(r'^[\s:.\-]+', '', after).strip()[:100]
                break
        break

    # Bill_Date: "Date : 01/02/2026" or "Bill Date 01-02-2026"
    for labels, col in LABEL_TO_COLUMN:
        if col != 'Bill_Date':
            continue
        for lab in labels:
            if lab in lower:
                dt = _extract_date_from_line(line)
                if dt:
                    row['Bill_Date'] = dt
                break
        break

    # Amount columns: CGST, SGST, Total, Amount (label + number on same line)
    for labels, col in LABEL_TO_COLUMN:
        if col not in ('Amount', 'CGST', 'SGST', 'Total'):
            continue
        if row[col]:
            continue
        for lab in labels:
            if lab in lower:
                res = _extract_amount_from_line(line)
                if res:
                    row[col] = res[0]
                break


def _extract_firm_address(lines, row):
    """First non-number line = firm; next lines that look like address."""
    firm = ''
    addr = []
    for i, line in enumerate(lines):
        line = _normalize_line(line)
        if not line or len(line) < 2:
            continue
        # Skip pure numbers/dates at start
        if re.match(r'^[\d\s\-/.,]+$', line) or DATE_RE.match(line):
            continue
        # Firm: first text line or contains company suffix
        if not firm:
            if re.search(r'\b(Pvt|Ltd|Limited|Inc|LLP|Co\.?|Company)\b', line, re.I) or i < 5:
                firm = line[:300]
                continue
        # Address: has letters and (comma or 6-digit pin or long enough)
        if firm and len(addr) < 8 and re.search(r'[A-Za-z]', line):
            if ',' in line or re.search(r'\d{6}', line) or len(line) > 15:
                addr.append(line)
                continue
        break
    row['Firm_Name'] = firm
    row['Address'] = ' | '.join(addr)[:500] if addr else ''
    row['City_State_Pin'] = addr[-1][:200] if addr else ''


def parse_bill_text_to_row(extracted_text):
    """
    Extract bill data: try AI/LM first (OpenAI or Ollama) if configured,
    else use rule-based line-by-line parser.
    """
    text = (extracted_text or '').strip()
    if not text:
        return {col: '' for col in BILL_CSV_COLUMNS}

    # 1) Try AI/LM extraction if configured (OPENAI_API_KEY or OLLAMA_URL in .env)
    try:
        from .llm_extract import extract_bill_with_llm
        llm_row = extract_bill_with_llm(text)
        if llm_row and isinstance(llm_row, dict):
            return llm_row
    except Exception:
        pass

    # 2) Fallback: rule-based parser
    lines = _get_lines(text)
    row = {col: '' for col in BILL_CSV_COLUMNS}

    # 1) Firm and address from top lines
    _extract_firm_address(lines, row)

    # 2) GSTIN anywhere in text
    g = GSTIN_RE.search(text)
    if g:
        row['GSTIN'] = g.group(1)
    else:
        m = re.search(r'GSTIN\s*[:\s]*([A-Z0-9]{15})', text, re.IGNORECASE)
        if m:
            row['GSTIN'] = m.group(1).strip()

    # 3) Line-by-line: Bill_No, Bill_Date, Amount, CGST, SGST, Total
    for line in lines:
        _parse_line_for_labels(line, row)

    # 4) More regex fallbacks for whole text (in case label and value on different lines)
    if not row['Bill_No']:
        for pat in [
            r'(?:invoice|bill)\s*#?\s*[:\s]*([A-Za-z0-9\-/\s]+?)(?:\s|$)',
            r'(?:invoice|bill)\s*no\.?\s*[:\s]*([A-Za-z0-9\-/\s]+?)(?:\s|$)',
            r'#\s*([A-Za-z0-9\-/]{2,})',
        ]:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                row['Bill_No'] = _normalize_line(m.group(1))[:100]
                break

    if not row['Bill_Date']:
        m = DATE_RE.search(text)
        if m:
            row['Bill_Date'] = m.group(1).strip()

    # 5) Amounts: try label: amount patterns on whole text (multiline)
    if not row['Total']:
        for pat in [
            r'grand\s*total\s*[:\s]*(?:Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d{2})?)',
            r'total\s*[:\s]*(?:Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d{2})?)',
            r'amount\s*payable\s*[:\s]*(?:Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d{2})?)',
            r'net\s*amount\s*[:\s]*(?:Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d{2})?)',
        ]:
            m = re.search(pat, text, re.IGNORECASE)
            if m and _to_num(m.group(1)):
                row['Total'] = str(_to_num(m.group(1)))
                break
    if not row['CGST']:
        m = re.search(r'CGST\s*(?:@[^:]*)?[:\s]*(?:Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d{2})?)', text, re.IGNORECASE)
        if m:
            n = _to_num(m.group(1))
            if n is not None:
                row['CGST'] = str(n)
    if not row['SGST']:
        m = re.search(r'SGST\s*(?:@[^:]*)?[:\s]*(?:Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d{2})?)', text, re.IGNORECASE)
        if m:
            n = _to_num(m.group(1))
            if n is not None:
                row['SGST'] = str(n)
    if not row['Amount']:
        m = re.search(r'(?:taxable\s*value|subtotal|sub\s*total)\s*[:\s]*(?:Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d{2})?)', text, re.IGNORECASE)
        if m:
            n = _to_num(m.group(1))
            if n is not None:
                row['Amount'] = str(n)

    # 6) Total fallback: largest amount in document
    if not row['Total']:
        amounts = re.findall(r'[\d,]+\.\d{2}', text)
        nums = [_to_num(a) for a in amounts if _to_num(a) and 0 < _to_num(a) < 1e9]
        if nums:
            row['Total'] = str(max(nums))

    # 7) Amount = Total - CGST - SGST if Amount missing
    if not row['Amount'] and row['Total']:
        try:
            t = float(row['Total'])
            c = float(row['CGST']) if row['CGST'] else 0
            s = float(row['SGST']) if row['SGST'] else 0
            row['Amount'] = str(round(t - c - s, 2))
        except ValueError:
            pass

    # 8) Description: lines that are not purely numbers and not our labels
    skip = re.compile(
        r'^(total|grand\s*total|cgst|sgst|gst|amount|bill\s*no|invoice\s*no|date|gstin|address|firm)', re.I
    )
    desc_parts = []
    for line in lines:
        ln = _normalize_line(line)
        if len(ln) < 5 or re.match(r'^[\d\s.,\-/]+$', ln):
            continue
        if skip.match(ln):
            continue
        if re.search(r'[\d,]+\.\d{2}', ln) and len(ln) < 30:
            continue
        desc_parts.append(ln[:250])
    row['Description'] = ' | '.join(desc_parts[:10])[:500] if desc_parts else text[:400].replace('\n', ' ')

    return row


def extract_text_from_pdf(pdf_path):
    """Extract text from PDF using pdfplumber (primary) and PyPDF2 (fallback)."""
    text = ""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n\n"
    except Exception:
        try:
            with open(pdf_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    pt = page.extract_text()
                    if pt:
                        text += pt + "\n\n"
        except Exception as e2:
            raise Exception(f"Failed to extract text: {str(e2)}")
    if not text.strip():
        raise Exception("No text could be extracted from the PDF. The PDF might be image-based or corrupted.")
    return text.strip()

"""
AI/LM-based bill data extraction.
Uses OpenAI API or local Ollama to interpret bill text and return structured fields.
Set OPENAI_API_KEY in .env for OpenAI, or OLLAMA_URL for local (e.g. http://localhost:11434).
"""
import json
import os
import re

from .utils import BILL_CSV_COLUMNS

# Truncate bill text so we stay within LM context limits
MAX_TEXT_CHARS = 12000

EXTRACTION_PROMPT = """You are a bill/invoice data extractor. From the following bill or invoice text, extract exactly these fields and return ONLY a valid JSON object with these keys (use empty string "" for any missing value). Do not add any explanation or markdown.

Keys (use these exact names):
Firm_Name, Address, City_State_Pin, GSTIN, Bill_No, Bill_Date, Description, Amount, CGST, SGST, Total

Rules:
- Firm_Name: name of the company/seller issuing the bill
- Address: full address (can be multiple lines joined with |)
- City_State_Pin: city, state and pincode if present
- GSTIN: 15-character GST identification number if present
- Bill_No: invoice number / bill number / reference number
- Bill_Date: date of invoice (any standard format like DD/MM/YYYY or DD-MM-YYYY)
- Description: brief description of items or services (or first line of item list)
- Amount: taxable value / subtotal / amount before tax (number only, e.g. 1000.00)
- CGST: Central GST amount (number only)
- SGST: State GST amount (number only)
- Total: grand total / amount payable (number only)

Return only the JSON object, no other text.

Bill text:
---
{bill_text}
---"""


def _normalize_llm_row(data):
    """Ensure we have all columns and values are strings."""
    if not isinstance(data, dict):
        return None
    row = {}
    for col in BILL_CSV_COLUMNS:
        val = data.get(col) or data.get(col.replace('_', ' '))
        if val is None:
            val = ''
        row[col] = str(val).strip() if val else ''
    return row


def _extract_json_from_response(content):
    """Parse JSON from LM response (may be wrapped in markdown code block)."""
    if not content or not isinstance(content, str):
        return None
    content = content.strip()
    # Remove markdown code block if present
    for start in ['```json', '```']:
        if content.startswith(start):
            content = content[len(start):].strip()
        if content.endswith('```'):
            content = content[:-3].strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        # Try to find {...} in the response
        match = re.search(r'\{[^{}]*\}', content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    return None


def _call_openai(bill_text):
    """Call OpenAI API for extraction. Returns dict row or None."""
    api_key = os.environ.get('OPENAI_API_KEY', '').strip()
    if not api_key:
        return None
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        prompt = EXTRACTION_PROMPT.format(bill_text=bill_text[:MAX_TEXT_CHARS])
        response = client.chat.completions.create(
            model=os.environ.get('OPENAI_MODEL', 'gpt-4o-mini'),
            messages=[{'role': 'user', 'content': prompt}],
            temperature=0.1,
            max_tokens=1024,
        )
        content = (response.choices[0].message.content or '').strip()
        data = _extract_json_from_response(content)
        return _normalize_llm_row(data) if data else None
    except Exception:
        return None


def _call_ollama(bill_text):
    """Call local Ollama API for extraction. Returns dict row or None."""
    base_url = (os.environ.get('OLLAMA_URL') or 'http://localhost:11434').strip().rstrip('/')
    model = os.environ.get('OLLAMA_MODEL', 'llama3.2')
    if not base_url:
        return None
    try:
        import urllib.request
        import urllib.error
        prompt = EXTRACTION_PROMPT.format(bill_text=bill_text[:MAX_TEXT_CHARS])
        body = json.dumps({'model': model, 'prompt': prompt, 'stream': False}).encode('utf-8')
        req = urllib.request.Request(
            f'{base_url}/api/generate',
            data=body,
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            out = json.loads(resp.read().decode())
        content = (out.get('response') or '').strip()
        data = _extract_json_from_response(content)
        return _normalize_llm_row(data) if data else None
    except Exception:
        return None


def extract_bill_with_llm(bill_text):
    """
    Use AI/LM to extract bill fields from text.
    Tries OpenAI if OPENAI_API_KEY is set, else Ollama if OLLAMA_URL is set.
    Returns a dict with keys in BILL_CSV_COLUMNS, or None if LM not configured or fails.
    """
    text = (bill_text or '').strip()
    if not text:
        return None
    # Prefer OpenAI, then Ollama
    row = _call_openai(text)
    if row is not None:
        return row
    row = _call_ollama(text)
    return row

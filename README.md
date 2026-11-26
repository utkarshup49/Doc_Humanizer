# Doc Humanizer

Upload a report (PDF or Word). It rewrites the body paragraphs to sound more natural and gives the report back as Word or PDF. Images, diagrams, tables, headings, captions, equations, links and references are not touched.

Uses Groq's **free** API.

## How it works

1. A PDF is converted to Word first (`pdf2docx`).
2. `docx_processor.py` picks normal paragraphs (12+ words) and prose inside table cells (15+ words). It skips the front matter before "Abstract" (certificate, declaration), headings, captions, equations, links, code, number-heavy table cells and everything after "References".
3. Paragraphs go to Groq in small batches (up to 3 paragraphs or 350 words).
   - Pass 1 rewrites them in an engineering student's voice.
   - Pass 2 (optional) roughens the word choice and sentence order.
   - AI typing habits like em dashes and non-breaking hyphens are cleaned out.
4. If a rewrite drops a number or citation like `[3]`, or its length changes a lot, the original is kept.
5. The new text goes back into the same paragraph with the same formatting. Pictures are never touched.
6. Word is converted to PDF if you ask for it (LibreOffice).

## Run it on Windows

1. Install Python 3.10+ from python.org (tick "Add Python to PATH").
2. Install LibreOffice from libreoffice.org (only needed for PDF output).
3. Get a free key: console.groq.com, then API Keys, then Create API Key.
4. In this folder:
   ```
   pip install -r requirements.txt
   copy .env.example .env
   ```
   Open `.env` and paste your key.
5. Start it:
   ```
   streamlit run app.py
   ```
   The browser opens at http://localhost:8501.

## Test without an API key

```
python samples/make_sample.py
python test_pipeline.py
```

## Deploy free (link you can open from your phone)

1. Go to share.streamlit.io and sign in with GitHub.
2. Create an app from this repo with `app.py` as the main file.
3. In the app's Settings, open Secrets and paste `GROQ_API_KEY = "your_key"`.

`packages.txt` installs LibreOffice there so PDF output works.

## Free tier limits

Groq's free plan has per-minute and per-day token limits. The app waits and retries automatically when it hits the per-minute limit. A 60-page report takes roughly 10 to 15 minutes. Check your exact limits in the Groq console.

## Files

| File | What it does |
|---|---|
| `app.py` | The web page (Streamlit) |
| `docx_processor.py` | Finds safe paragraphs and replaces their text |
| `humanizer.py` | Rewriting prompt plus Groq calls. Change only this file to switch providers |
| `converter.py` | PDF to Word and Word to PDF |
| `test_pipeline.py` | Offline test with a fake rewriter |

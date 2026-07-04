from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
import requests
from bs4 import BeautifulSoup
import re
from pypdf import PdfReader
from io import BytesIO

app = FastAPI(title="CatONE Backend - Real Data + PDF Extractor")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_acts_from_page(url: str):
    """Estrae la lista degli atti da una pagina dell'Albo o Storico"""
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        r = requests.get(url, headers=headers, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")
        acts = []

        # Cerca tutti i link ai dettagli
        detail_links = soup.find_all("a", href=re.compile(r"/papca/display/"))

        for i, link in enumerate(detail_links[:30], 1):
            href = link.get("href", "")
            if not href.startswith("http"):
                href = "https://arzignano.trasparenza-valutazione-merito.it" + href

            text = link.get_text(strip=True) or "Atto"
            parent = link.find_parent()
            full_text = parent.get_text(separator=" ", strip=True) if parent else text

            acts.append({
                "progressivo": i,
                "tipo": "DETERMINAZIONE" if "DETERMINAZIONE" in full_text.upper() else 
                        "ORDINANZA" if "ORDINANZA" in full_text.upper() else "ATTO",
                "oggetto": text[:120],
                "descrizione": full_text[:280],
                "detail_url": href
            })
        return acts
    except Exception as e:
        return [{"error": str(e)}]


@app.get("/analyze")
def analyze(url: str = Query(...)):
    acts = get_acts_from_page(url)
    return {"success": True, "acts": acts}


@app.get("/extract_pdf")
def extract_pdf(detail_url: str = Query(...)):
    """Va sulla pagina dettaglio, trova il PDF e ne estrae il testo"""
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        # 1. Apri la pagina dettaglio
        r = requests.get(detail_url, headers=headers, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")

        # 2. Cerca il link al PDF (solitamente "Documento principale" o .pdf)
        pdf_link = None
        for a in soup.find_all("a", href=True):
            href = a["href"].lower()
            if ".pdf" in href or "documento" in a.get_text().lower():
                pdf_link = a["href"]
                break

        if not pdf_link:
            return {"success": False, "error": "PDF non trovato nella pagina dettaglio"}

        if not pdf_link.startswith("http"):
            pdf_link = "https://arzignano.trasparenza-valutazione-merito.it" + pdf_link

        # 3. Scarica il PDF
        pdf_response = requests.get(pdf_link, headers=headers, timeout=20)
        pdf_file = BytesIO(pdf_response.content)

        # 4. Estrai il testo
        reader = PdfReader(pdf_file)
        text = ""
        for page in reader.pages:
            text += page.extract_text() or ""

        return {
            "success": True,
            "pdf_url": pdf_link,
            "text": text[:8000]  # Limito a 8000 caratteri per non appesantire
        }

    except Exception as e:
        return {"success": False, "error": str(e)}

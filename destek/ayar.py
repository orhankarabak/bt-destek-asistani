"""Ortam değişkenlerinden okunan ayarlar."""
import os
from pathlib import Path

from dotenv import load_dotenv

KOK = Path(__file__).resolve().parent.parent
load_dotenv(KOK / ".env")

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
SOHBET_MODELI = os.getenv("SOHBET_MODELI", "qwen3:4b-instruct")
GOMME_MODELI = os.getenv("GOMME_MODELI", "qwen3-embedding:0.6b")
VERI_KLASORU = KOK / os.getenv("VERI_KLASORU", "var")
ADIM_SINIRI = int(os.getenv("ADIM_SINIRI", "6"))
BILGI_KLASORU = KOK / "bilgi"
EYLEM_SINIRI = 3
MESAJ_SINIRI = 1000

"""Rehber belgelerinde arama (RAG).

Yaklaşık 15 bölüm olduğu için ayrı bir vektör veritabanı yok: kosinüs benzerliği numpy ile
hesaplanır. Hata kodları gömme modellerinde iyi ayrışmaz; metinde kod geçiyorsa önce birebir
eşleşmeye bakılır.
"""
import hashlib
import re
from pathlib import Path

import httpx
import numpy as np

from . import ayar

KOD = re.compile(r"\b(?:VPN|AUTH|MAIL|PRN|PC)-\d+\b", re.I)
YONERGE = "Instruct: Given an IT support question, retrieve the guide section that answers it\nQuery: "


def bolumler(klasor: Path = ayar.BILGI_KLASORU) -> list[dict]:
    liste = []
    for dosya in sorted(klasor.glob("*.md")):
        for parca in dosya.read_text(encoding="utf-8").split("\n## ")[1:]:
            baslik, _, govde = parca.partition("\n")
            liste.append({"kaynak": dosya.name, "baslik": baslik.strip(), "metin": govde.strip()})
    return liste


def _gom(metinler: list[str]) -> np.ndarray:
    yanit = httpx.post(f"{ayar.OLLAMA_URL}/api/embed",
                       json={"model": ayar.GOMME_MODELI, "input": metinler}, timeout=120)
    yanit.raise_for_status()
    v = np.array(yanit.json()["embeddings"], dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


class Rehber:
    def __init__(self):
        self.bolumler = bolumler()
        self._vektorler = None

    def kodla(self, metin: str) -> dict | None:
        kod = KOD.search(metin)
        if not kod:
            return None
        return next((b for b in self.bolumler if kod[0].upper() in b["baslik"]), None)

    def ara(self, soru: str, adet: int = 3) -> list[dict]:
        kodlu = self.kodla(soru)
        if kodlu:
            return [kodlu | {"puan": 1.0}]
        puanlar = self._indeks() @ _gom([YONERGE + soru])[0]
        return [self.bolumler[i] | {"puan": float(puanlar[i])} for i in np.argsort(-puanlar)[:adet]]

    def _indeks(self) -> np.ndarray:
        if self._vektorler is None:
            metinler = [f"{b['baslik']}\n{b['metin']}" for b in self.bolumler]
            ozet = hashlib.sha256("\0".join([ayar.GOMME_MODELI, *metinler]).encode()).hexdigest()[:16]
            dosya = ayar.VERI_KLASORU / f"rehber-{ozet}.npy"
            if not dosya.exists():
                dosya.parent.mkdir(parents=True, exist_ok=True)
                np.save(dosya, _gom(metinler))
            self._vektorler = np.load(dosya)
        return self._vektorler

"""Komut satırından deneme: python cli.py --kisi C-101"""
import argparse

from destek.hizmet import Destek, IstekHatasi


def goster(olay: dict) -> None:
    tur = olay.pop("tur")
    if tur in ("cevap", "hata"):
        print(f"\n{olay['metin']}\n")
    elif tur != "bekliyor":
        print(f"  · {tur}: " + " | ".join(str(d) for d in olay.values()))


def main() -> None:
    p = argparse.ArgumentParser(description="BT destek asistanı")
    p.add_argument("--kisi", default="C-101")
    p.add_argument("--sifirla", action="store_true", help="demo verisini başa döndürür")
    a = p.parse_args()
    destek = Destek()
    if a.sifirla:
        destek.ortam.sifirla()
    try:
        oturum = destek.baslat(a.kisi)
    except IstekHatasi as e:
        p.error(str(e))
    print(f"{destek.ortam.kisi(a.kisi)['ad']} olarak bağlandınız. Çıkmak için boş bırakıp Enter'a basın.")
    while True:
        bekleyen = destek.bekleyen(oturum)
        try:
            if bekleyen:
                print(f"\n{bekleyen['baslik']}\n  {bekleyen['neden']}\n  {bekleyen['etki']}")
                olaylar = destek.karar(oturum, input("Devam edilsin mi? (e/h) ").strip().lower() == "e")
            else:
                metin = input("> ")
                if not metin.strip():
                    return
                olaylar = destek.mesaj(oturum, metin)
            for olay in olaylar:
                goster(olay)
        except IstekHatasi as e:
            print(e)
        except (EOFError, KeyboardInterrupt):
            return


if __name__ == "__main__":
    main()

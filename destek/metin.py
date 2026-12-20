"""Girdi ve çıktı denetimleri."""
import re

_GIZLI = re.compile(r"((?:parola|şifre|sifre|password)\w*)(\s*[:=]\s*|\s+)(\S+)", re.I)


def parolayi_gizle(metin: str) -> tuple[str, bool]:
    """Çalışan parolasını yazdıysa modele, kayda ve ekrana gitmeden önce siler."""
    bulundu = False

    def degistir(m: re.Match) -> str:
        nonlocal bulundu
        deger = m[3].strip(".,;!?")
        acik = any(c in m[2] for c in ":=")
        if acik or (re.search(r"\d", deger) and re.search(r"[^\W\d_]", deger)):
            bulundu = True
            return f"{m[1]}{m[2]}[gizlendi]"
        return m[0]

    return _GIZLI.sub(degistir, metin), bulundu


def sayilar_dayanakli(metin: str, dayanak: str) -> bool:
    """Metindeki her sayı ve kod kanıtlarda geçiyor mu? Geçmiyorsa model uydurmuştur."""
    return set(re.findall(r"\d+", metin)) <= set(re.findall(r"\d+", dayanak))

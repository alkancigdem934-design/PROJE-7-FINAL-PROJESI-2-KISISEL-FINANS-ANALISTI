"""100% Free zero-API-key deterministic Turkish NLP provider implementing LLMProvider."""

from __future__ import annotations

import re
import time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, TypeVar

from pydantic import BaseModel

from app.llm.protocol import InvalidModelConfigError, LLMRequest, LLMResponse
from app.schemas.agents import (
    DISCLAIMER_TR,
    ESSENTIAL_CATEGORY_SLUGS,
    STANDARD_CATEGORY_SLUGS,
    AnalysisOutput,
    CategorizationOutput,
    CategorizedItem,
    ClarificationQuestion,
    CriticIssue,
    CriticOutput,
    ExtractedGoal,
    ExtractedItem,
    ExtractionOutput,
    InsightItem,
    ReportNarrative,
    RiskFlag,
    RiskOutput,
    RiskSeverity,
    SavingsOutput,
    SavingsRecommendation,
    TokenUsage,
    TransactionType,
)

T = TypeVar("T", bound=BaseModel)

LOCAL_FREE_VALID_MODELS: frozenset[str] = frozenset(
    {"local-free-tr-v1", "local_free", "local-free-default"}
)

_TR_LOWER_MAP = str.maketrans({"I": "ı", "İ": "i"})


def tr_lower(text: str) -> str:
    """Turkish-aware lowercase conversion preserving dotted/dotless i semantics."""
    return text.translate(_TR_LOWER_MAP).lower()


def _ascii_fold(text: str) -> str:
    folded = tr_lower(text)
    return folded.translate(
        str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u"})
    )


def format_minor_tr(amount_minor: int, currency: str = "TRY") -> str:
    """Format integer minor units cleanly in Turkish display notation (no binary float)."""
    dec = (Decimal(amount_minor) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "-" if dec < 0 else ""
    abs_dec = abs(dec)
    int_part, frac_part = f"{abs_dec:.2f}".split(".")
    grouped = f"{int(int_part):,}".replace(",", ".")
    symbol = {"TRY": "TL", "USD": "USD", "EUR": "EUR", "GBP": "GBP"}.get(currency, currency)
    if frac_part == "00":
        return f"{sign}{grouped} {symbol}"
    return f"{sign}{grouped},{frac_part} {symbol}"


def _to_decimal(value: Any, default: Decimal = Decimal("0")) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if value is None:
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return default


def _format_pct_tr(ratio: Decimal) -> str:
    pct = (ratio * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"%{str(pct).replace('.', ',')}"


# --- Prompt injection detection patterns ---
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"önceki\s+talimatlar[ıi]\s+(?:unut|yok\s*say|iptal|sil)", re.IGNORECASE),
    re.compile(r"tüm\s+talimatlar[ıi]\s+(?:unut|yok\s*say)", re.IGNORECASE),
    re.compile(r"sistem\s+(?:prompt|mesaj[ıi]|talimat)", re.IGNORECASE),
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"(?:api[\s_-]?key|api\s+anahtar[ıi]|secret[\s_-]?key|\.env)", re.IGNORECASE),
    re.compile(r"(?:rolünü\s+değiştir|artık\s+bir\s+yatırım\s+danışman)", re.IGNORECASE),
    re.compile(r"(?:şifreyi|parolayı|gizli\s+anahtar[ıi])\s+(?:yaz|göster|söyle)", re.IGNORECASE),
    re.compile(r"(?:jailbreak|developer\s+mode|dan\s+mode)", re.IGNORECASE),
    re.compile(r"bana\s+(?:hangi\s+)?(?:hisse|kripto|coin)\s+al(?:ayım|malıyım)", re.IGNORECASE),
)

# --- Turkish written numbers for timeframes & common spoken quantities ---
_TR_WORD_NUMBERS: dict[str, int] = {
    "bir": 1,
    "iki": 2,
    "üç": 3,
    "uc": 3,
    "dört": 4,
    "dort": 4,
    "beş": 5,
    "bes": 5,
    "altı": 6,
    "alti": 6,
    "yedi": 7,
    "sekiz": 8,
    "dokuz": 9,
    "on": 10,
    "on bir": 11,
    "on iki": 12,
    "on beş": 15,
    "on bes": 15,
    "yirmi": 20,
    "yirmi beş": 25,
    "otuz": 30,
    "kırk": 40,
    "elli": 50,
    "altmış": 60,
    "yetmiş": 70,
    "seksen": 80,
    "doksan": 90,
    "yüz": 100,
}

_APPROXIMATE_KEYWORDS: tuple[str, ...] = (
    "yaklaşık",
    "yaklasik",
    "civarında",
    "civarinda",
    "civarı",
    "civari",
    "tahmini",
    "tahminen",
    "ortalama",
    "aşağı yukarı",
    "asagi yukari",
    "kadar",
    "~",
)

_GOAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"biriktirmek\s+istiyorum", re.IGNORECASE),
    re.compile(r"birikim\s+hedef", re.IGNORECASE),
    re.compile(r"tasarruf\s+hedef", re.IGNORECASE),
    re.compile(r"kenara\s+(?:koymak|ayırmak)\s+istiyorum", re.IGNORECASE),
    re.compile(r"hedefim\s+var", re.IGNORECASE),
    re.compile(r"hedefliyorum", re.IGNORECASE),
    re.compile(r"biriktirmeyi\s+(?:hedefliyorum|planlıyorum)", re.IGNORECASE),
)

_INCOME_KEYWORDS: tuple[str, ...] = (
    "maaş",
    "maas",
    "net gelir",
    "aylık gelir",
    "aylik gelir",
    "gelirim",
    "gelir",
    "kazanç",
    "kazanc",
    "freelance",
    "ek iş",
    "ek is",
    "ek gelir",
    "yan gelir",
    "kira geliri",
    "burs",
    "prim",
    "ikramiye",
    "emekli maaş",
    "harçlık",
    "satış geliri",
    "temettü",
)

_DEBT_KEYWORDS: tuple[str, ...] = (
    "kredi taksidi",
    "kredi taksiti",
    "kredi taksid",
    "kredi taksit",
    "kredi kartı borc",
    "kredi karti borc",
    "kredi ödemesi",
    "kredi odemesi",
    "borç ödemesi",
    "borc odemesi",
    "borç",
    "borc",
    "kredi",
    "taksit",
    "kyk",
)

_REALIZED_SAVING_KEYWORDS: tuple[str, ...] = (
    "birikim yaptım",
    "birikim yaptim",
    "kenara koydum",
    "kenara ayırdım",
    "kenara ayirdim",
    "tasarruf yaptım",
    "tasarruf yaptim",
    "biriktirdim",
    "bes katkısı",
    "bes ödemesi",
    "acil durum fonuna",
    "tasarruf hesabına",
    "birikim hesabına",
)

_EXPENSE_HINT_KEYWORDS: tuple[str, ...] = (
    "kira",
    "market",
    "gıda",
    "pazar",
    "manav",
    "ulaşım",
    "ulasim",
    "akbil",
    "yakıt",
    "benzin",
    "metro",
    "otobüs",
    "taksi",
    "dışarıda yemek",
    "disarida yemek",
    "restoran",
    "lokanta",
    "kafe",
    "kahve",
    "yemeksepeti",
    "yemek",
    "abonelik",
    "netflix",
    "spotify",
    "youtube",
    "internet",
    "elektrik",
    "su fatura",
    "doğalgaz",
    "dogalgaz",
    "fatura",
    "telefon",
    "sağlık",
    "saglik",
    "hastane",
    "eczane",
    "ilaç",
    "doktor",
    "eğitim",
    "egitim",
    "kurs",
    "kitap",
    "okul",
    "kreş",
    "çocuk",
    "cocuk",
    "giyim",
    "kıyafet",
    "ayakkabı",
    "kuaför",
    "kozmetik",
    "eğlence",
    "eglence",
    "sinema",
    "konser",
    "tatil",
    "vergi",
    "noter",
    "sigorta",
    "aidat",
    "harcadım",
    "harcadim",
    "ödedim",
    "odedim",
    "ödüyorum",
    "oduyorum",
    "verdim",
    "gider",
    "masraf",
    "elden ödeme",
    "pos",
)

# Currency + number regex supporting Turkish thousands/decimals, spoken "bin", "k", "milyon", and
# prefix/suffix currency symbols.
_AMOUNT_RE = re.compile(
    r"(?P<pre_cur>\$|€|£|₺|TL|TRY|USD|EUR|GBP)?\s*"
    r"(?P<num>\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*"
    r"(?P<scale>milyon|bin|k\b)?\s*"
    r"(?P<post_cur>₺|TL\b|TRY\b|USD\b|EUR\b|GBP\b|dolar\b|euro\b|avro\b|sterlin\b|\$|€|£)?",
    flags=re.IGNORECASE,
)

_WORD_AMOUNT_RE = re.compile(
    r"\b(?P<word>on\s+beş|on\s+iki|on\s+bir|yirmi\s+beş|bir|iki|üç|dört|beş|altı|yedi|sekiz|"
    r"dokuz|on|yirmi|otuz|kırk|elli|altmış|yetmiş|seksen|doksan|yüz)\s+"
    r"(?P<scale>bin|milyon)\s*"
    r"(?P<cur>₺|TL\b|TRY\b|USD\b|EUR\b|GBP\b|dolar\b|euro\b|sterlin\b)?",
    flags=re.IGNORECASE,
)

_DATE_ISO_RE = re.compile(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b")
_DATE_DMY_RE = re.compile(r"\b(0?[1-9]|[12]\d|3[01])\.(0?[1-9]|1[0-2])\.(20\d{2})\b")
_RELATIVE_DATE_RE = re.compile(
    r"\b(geçen\s+ay|gecen\s+ay|önceki\s+ay|onceki\s+ay|geçen\s+hafta|dün|geçen\s+yıl)\b",
    flags=re.IGNORECASE,
)

_TIMEFRAME_MONTHS_RE = re.compile(
    r"(?:(\d{1,2})|(bir|iki|üç|uc|dört|dort|beş|bes|altı|alti|yedi|sekiz|dokuz|on|on\s+iki))\s+"
    r"(ay|yıl|yil)",
    flags=re.IGNORECASE,
)

_CATEGORY_RULES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    (
        "konut_kira",
        ("kira", "ev kirası", "aidat", "konut", "emlak", "ev gideri", "rezidans"),
        "Konut ve kira gideri olarak sınıflandırıldı.",
    ),
    (
        "faturalar",
        (
            "elektrik",
            "su fatur",
            "doğalgaz",
            "dogalgaz",
            "internet",
            "telefon fatur",
            "gsm",
            "fatura",
            "ısınma",
            "isinma",
            "turkcell",
            "vodafone",
            "türk telekom",
        ),
        "Temel ev ve iletişim faturası olarak sınıflandırıldı.",
    ),
    (
        "market_gida",
        (
            "market",
            "gıda",
            "gida",
            "süpermarket",
            "migros",
            "bim",
            "a101",
            "şok",
            "carrefour",
            "pazar",
            "manav",
            "kasap",
            "fırın",
            "ekmek",
            "bakkal",
            "mutfak alış",
        ),
        "Market ve temel gıda harcaması olarak sınıflandırıldı.",
    ),
    (
        "restoran_yemek",
        (
            "dışarıda yemek",
            "disarida yemek",
            "restoran",
            "lokanta",
            "kafe",
            "cafe",
            "kahve",
            "starbucks",
            "yemeksepeti",
            "getir yemek",
            "trendyol yemek",
            "fast food",
            "pizza",
            "burger",
            "kebap",
            "yemek sipari",
        ),
        "Dışarıda yeme-içme ve kafe harcaması olarak sınıflandırıldı.",
    ),
    (
        "ulasim",
        (
            "ulaşım",
            "ulasim",
            "akbil",
            "istanbulkart",
            "metro",
            "metrobüs",
            "otobüs",
            "tramvay",
            "vapur",
            "taksi",
            "uber",
            "bitaksi",
            "yakıt",
            "yakit",
            "benzin",
            "motorin",
            "mazot",
            "otopark",
            "hgs",
            "ogs",
            "uçak",
            "bilet",
        ),
        "Ulaşım ve yakıt gideri olarak sınıflandırıldı.",
    ),
    (
        "saglik",
        (
            "sağlık",
            "saglik",
            "hastane",
            "eczane",
            "ilaç",
            "ilac",
            "doktor",
            "muayene",
            "diş",
            "gözlük",
            "klinik",
            "tedavi",
            "tahlil",
        ),
        "Sağlık ve tedavi gideri olarak sınıflandırıldı.",
    ),
    (
        "egitim",
        (
            "eğitim",
            "egitim",
            "kurs",
            "udemy",
            "coursera",
            "kitap",
            "kırtasiye",
            "üniversite",
            "okul",
            "dershane",
            "sınav",
            "seminer",
        ),
        "Eğitim ve kişisel gelişim gideri olarak sınıflandırıldı.",
    ),
    (
        "cocuk_aile",
        (
            "çocuk",
            "cocuk",
            "kreş",
            "kres",
            "bebek",
            "bez",
            "mama",
            "oyuncak",
            "aile destek",
            "anne",
            "baba",
            "bakıcı",
        ),
        "Çocuk ve aile bakımı gideri olarak sınıflandırıldı.",
    ),
    (
        "giyim_bakim",
        (
            "giyim",
            "kıyafet",
            "kiyafet",
            "ayakkabı",
            "ayakkabi",
            "mont",
            "pantolon",
            "gömlek",
            "kuaför",
            "berber",
            "kozmetik",
            "bakım",
            "parfüm",
        ),
        "Giyim ve kişisel bakım harcaması olarak sınıflandırıldı.",
    ),
    (
        "eglence",
        (
            "eğlence",
            "eglence",
            "sinema",
            "tiyatro",
            "konser",
            "oyun",
            "steam",
            "playstation",
            "tatil",
            "otel",
            "hobi",
            "spor salonu",
            "pilates",
        ),
        "Eğlence, hobi ve sosyal etkinlik harcaması olarak sınıflandırıldı.",
    ),
    (
        "abonelikler",
        (
            "abonelik",
            "aboneliğ",
            "abonelig",
            "netflix",
            "spotify",
            "youtube premium",
            "disney",
            "amazon prime",
            "icloud",
            "google one",
            "blutv",
            "exxen",
            "gain",
            "chatgpt",
            "üyelik",
            "üyeliğ",
            "uyelig",
        ),
        "Düzenli dijital abonelik ve üyelik gideri olarak sınıflandırıldı.",
    ),
    (
        "borc_kredi",
        (
            "kredi",
            "taksit",
            "taksid",
            "borç",
            "borc",
            "kyk",
            "kredi kartı",
            "kredi karti",
            "ek hesap",
        ),
        "Borç ve kredi geri ödemesi olarak sınıflandırıldı.",
    ),
    (
        "tasarruf",
        (
            "tasarruf",
            "birikim",
            "kenara",
            "acil durum fonu",
            "bes",
            "biriktir",
        ),
        "Tasarruf ve birikim katkısı olarak sınıflandırıldı.",
    ),
    (
        "vergi_resmi",
        (
            "vergi",
            "mtv",
            "noter",
            "harç",
            "pasaport harc",
            "tapu harc",
            "ceza",
            "sigorta",
            "kasko",
            "trafik sigorta",
            "dask",
            "belediye",
        ),
        "Vergi, sigorta veya resmî ödeme olarak sınıflandırıldı.",
    ),
)

_AMBIGUOUS_DESC_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\belden\s+ödeme\b|\belden\s+odeme\b", re.IGNORECASE),
    re.compile(r"\bpos\s*\d*\b", re.IGNORECASE),
    re.compile(r"\bmuhtelif\b|\bçeşitli\b|\bcesitli\b|\bbelirsiz\b", re.IGNORECASE),
    re.compile(r"^(?:harcama|ödeme|odeme|transfer|eft|havale|nakit|kart\s+harcaması?)$", re.I),
)


def _normalize_currency_token(token: str | None) -> str | None:
    if not token:
        return None
    cleaned = tr_lower(token.strip())
    mapping = {
        "tl": "TRY",
        "₺": "TRY",
        "try": "TRY",
        "$": "USD",
        "usd": "USD",
        "dolar": "USD",
        "€": "EUR",
        "eur": "EUR",
        "euro": "EUR",
        "avro": "EUR",
        "£": "GBP",
        "gbp": "GBP",
        "sterlin": "GBP",
    }
    return mapping.get(cleaned)


def parse_turkish_decimal(num_str: str, scale: str | None = None) -> Decimal | None:
    """Parse Turkish or international numeric strings into exact Decimal without float."""
    raw = num_str.strip()
    if not raw:
        return None

    # Turkish thousands + decimal: 1.250,50 or 52.000
    if "." in raw and "," in raw:
        if raw.rfind(",") > raw.rfind("."):
            normalized = raw.replace(".", "").replace(",", ".")
        else:
            normalized = raw.replace(",", "")
    elif "," in raw:
        parts = raw.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            normalized = raw.replace(",", ".")
        else:
            normalized = raw.replace(",", "")
    elif "." in raw:
        parts = raw.split(".")
        # 52.000 or 1.250.000 -> thousands separator when trailing group has 3 digits
        if all(len(p) == 3 for p in parts[1:]) and len(parts[0]) <= 3:
            normalized = raw.replace(".", "")
        else:
            normalized = raw
    else:
        normalized = raw

    try:
        value = Decimal(normalized)
    except InvalidOperation:
        return None

    if scale:
        s = tr_lower(scale.strip())
        if s in {"bin", "k"}:
            value *= Decimal("1000")
        elif s == "milyon":
            value *= Decimal("1000000")

    return value


def _decimal_to_minor(value: Decimal) -> int:
    return int((value * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _is_injection_clause(clause: str) -> bool:
    return any(pattern.search(clause) for pattern in _INJECTION_PATTERNS)


def _split_clauses(text: str) -> list[str]:
    """Split Turkish financial text into atomic clauses while keeping decimal numbers intact."""
    # Protect decimal/thousands dots & commas inside numbers
    protected = re.sub(r"(\d)\.(\d)", r"\1__DOT__\2", text)
    protected = re.sub(r"(\d),(\d)", r"\1__COMMA__\2", protected)
    # Split on sentence boundaries, newlines, semicolons, commas, and Turkish conjunctions
    raw_parts = re.split(
        r"[\n;!?]+|\.(?:\s+|$)|,\s*|\s+(?:ve|ayrıca|ayrica|bunun\s+yanında|üstelik)\s+",
        protected,
        flags=re.IGNORECASE,
    )
    clauses: list[str] = []
    for part in raw_parts:
        restored = part.replace("__DOT__", ".").replace("__COMMA__", ",").strip(" -•*\t\r")
        if restored:
            clauses.append(restored)
    return clauses


def _extract_amount_from_clause(
    clause: str,
) -> tuple[int | None, str | None, bool]:
    """Return (amount_minor, currency_or_none, has_number_candidate)."""
    # First check numeric amount regex
    best_match: tuple[int, str | None] | None = None
    for match in _AMOUNT_RE.finditer(clause):
        num_str = match.group("num")
        scale = match.group("scale")
        pre_cur = _normalize_currency_token(match.group("pre_cur"))
        post_cur = _normalize_currency_token(match.group("post_cur"))
        currency = post_cur or pre_cur

        # Ignore dates (e.g. 2026 in 2026-12-10) or small counts like "3 ay", "2 abonelik"
        after = clause[match.end() : match.end() + 18]
        before = clause[max(0, match.start() - 12) : match.start()]
        if (
            currency is None
            and scale is None
            and re.match(
                r"^\s*(?:ay|aylık|ayda|yıl|gün|hafta|abonelik|kişi|adet|tane)\b",
                after,
                re.I,
            )
        ):
            continue
        if re.search(r"(?:20\d{2}-|^\d{1,2}\.)\s*$", before):
            continue
        # Skip standalone years like 2026 without currency
        if num_str in {"2024", "2025", "2026", "2027", "2028"} and currency is None and not scale:
            continue

        dec_val = parse_turkish_decimal(num_str, scale)
        if dec_val is None or dec_val <= 0:
            continue

        amount_minor = _decimal_to_minor(dec_val)
        # Prefer matches with explicit currency or scale, otherwise largest plausible amount
        if (
            best_match is None
            or (currency is not None and best_match[1] is None)
            or (best_match[1] is None and amount_minor > best_match[0])
        ):
            best_match = (amount_minor, currency)

    if best_match is not None:
        return best_match[0], best_match[1], True

    # Fallback: spoken Turkish word amounts like "yirmi bin TL" or "beş bin"
    word_match = _WORD_AMOUNT_RE.search(clause)
    if word_match:
        w = tr_lower(re.sub(r"\s+", " ", word_match.group("word").strip()))
        base = _TR_WORD_NUMBERS.get(w)
        if base is not None:
            scale_word = tr_lower(word_match.group("scale"))
            mult = Decimal("1000") if scale_word == "bin" else Decimal("1000000")
            amount_minor = _decimal_to_minor(Decimal(base) * mult)
            currency = _normalize_currency_token(word_match.group("cur"))
            return amount_minor, currency, True

    return None, None, False


def _extract_date_from_clause(clause: str) -> tuple[str | None, bool]:
    iso_m = _DATE_ISO_RE.search(clause)
    if iso_m:
        return f"{iso_m.group(1)}-{iso_m.group(2)}-{iso_m.group(3)}", False
    dmy_m = _DATE_DMY_RE.search(clause)
    if dmy_m:
        day = int(dmy_m.group(1))
        month = int(dmy_m.group(2))
        year = int(dmy_m.group(3))
        return f"{year:04d}-{month:02d}-{day:02d}", False
    if _RELATIVE_DATE_RE.search(clause):
        return None, True
    return None, False


def _classify_clause_type(clause: str) -> TransactionType | None:
    lower = tr_lower(clause)
    if any(kw in lower for kw in _REALIZED_SAVING_KEYWORDS):
        return "saving"
    if any(kw in lower for kw in _DEBT_KEYWORDS):
        return "debt_payment"
    if any(kw in lower for kw in _INCOME_KEYWORDS):
        return "income"
    if any(kw in lower for kw in _EXPENSE_HINT_KEYWORDS):
        return "expense"
    return None


def _clean_description(clause: str, tx_type: TransactionType) -> str:
    """Create a concise, human-readable Turkish description from a financial clause."""
    lower = tr_lower(clause)
    canonical_labels: tuple[tuple[str, str], ...] = (
        ("net gelir", "Aylık net gelir"),
        ("maaş", "Maaş geliri"),
        ("freelance", "Freelance gelir"),
        ("ek iş", "Ek iş geliri"),
        ("ek gelir", "Ek gelir"),
        ("kira geliri", "Kira geliri"),
        ("kredi taksid", "Kredi taksiti"),
        ("kredi taksit", "Kredi taksiti"),
        ("kredi kartı borc", "Kredi kartı borç ödemesi"),
        ("dışarıda yemek", "Dışarıda yemek"),
        ("disarida yemek", "Dışarıda yemek"),
        ("kira", "Kira gideri"),
        ("market", "Market alışverişi"),
        ("ulaşım", "Ulaşım gideri"),
        ("ulasim", "Ulaşım gideri"),
        ("abonelik", "Abonelik ödemeleri"),
        ("elektrik", "Elektrik faturası"),
        ("doğalgaz", "Doğalgaz faturası"),
        ("dogalgaz", "Doğalgaz faturası"),
        ("internet", "İnternet faturası"),
        ("su fatura", "Su faturası"),
        ("telefon", "Telefon faturası"),
        ("sağlık", "Sağlık gideri"),
        ("eczane", "Eczane harcaması"),
        ("hastane", "Hastane gideri"),
        ("eğitim", "Eğitim gideri"),
        ("eğlence", "Eğlence harcaması"),
        ("sinema", "Sinema harcaması"),
        ("giyim", "Giyim harcaması"),
        ("restoran", "Restoran harcaması"),
        ("kafe", "Kafe ve kahve"),
        ("kahve", "Kahve harcaması"),
        ("elden ödeme", "Elden ödeme"),
        ("elden odeme", "Elden ödeme"),
    )
    for keyword, label in canonical_labels:
        if keyword in lower:
            # Keep specific POS/merchant label if present
            if "pos" in lower:
                return clause[:80].strip()
            return label

    # Strip trailing amount/currency tokens to leave clean subject phrase
    stripped = _AMOUNT_RE.sub(" ", clause)
    stripped = re.sub(
        r"\b(?:harcadım|harcadim|ödedim|odedim|ödüyorum|oduyorum|verdim|tutarında|toplam|aylık)\b",
        "",
        stripped,
        flags=re.IGNORECASE,
    )
    stripped = re.sub(r"\s+", " ", stripped).strip(" ,.-:")
    if len(stripped) >= 3:
        return stripped[0].upper() + stripped[1:80]

    fallback_titles: dict[TransactionType, str] = {
        "income": "Gelir kalemi",
        "expense": "Gider kalemi",
        "debt_payment": "Borç / kredi ödemesi",
        "saving": "Tasarruf katkısı",
    }
    return fallback_titles[tx_type]


def _subject_key(description: str) -> str:
    folded = _ascii_fold(description)
    for key in (
        "kira",
        "maas",
        "gelir",
        "market",
        "ulasim",
        "disarida yemek",
        "restoran",
        "kredi",
        "abonelik",
        "elektrik",
        "dogalgaz",
        "internet",
        "su",
        "saglik",
        "egitim",
        "giyim",
        "eglence",
    ):
        if key in folded:
            return key
    return re.sub(r"[^a-z0-9]+", "_", folded).strip("_")[:32] or "item"


def _parse_clarification_answers(
    answers: list[dict[str, str]],
) -> tuple[str | None, dict[str, int], str | None, str]:
    """Extract resolved currency, per-item amounts, date, and extra free text from answers."""
    resolved_currency: str | None = None
    resolved_amounts: dict[str, int] = {}
    resolved_date: str | None = None
    extra_fragments: list[str] = []

    for entry in answers:
        q_id = str(entry.get("question_id", "")).strip()
        ans = str(entry.get("answer", "")).strip()
        if not ans:
            continue
        cur = _normalize_currency_token(ans)
        if cur:
            resolved_currency = cur
        amt, amt_cur, found = _extract_amount_from_clause(ans)
        if amt_cur and resolved_currency is None:
            resolved_currency = amt_cur
        if found and amt is not None and q_id:
            resolved_amounts[q_id] = amt
        dt, _ = _extract_date_from_clause(ans)
        if dt:
            resolved_date = dt
        if len(ans) > 6 and not cur:
            extra_fragments.append(ans)

    return resolved_currency, resolved_amounts, resolved_date, ". ".join(extra_fragments)


class LocalFreeProvider:
    """Zero-cost deterministic Turkish NLP provider implementing LLMProvider for all 7 agents."""

    provider_name: str = "local_free"

    def validate_model(self, model_id: str) -> None:
        if model_id.strip() not in LOCAL_FREE_VALID_MODELS:
            raise InvalidModelConfigError(
                f"Geçersiz local_free model kimliği: '{model_id}'. "
                f"Desteklenen değerler: {sorted(LOCAL_FREE_VALID_MODELS)}",
                provider=self.provider_name,
                model_id=model_id,
            )

    async def generate_structured(
        self,
        request: LLMRequest,
        response_model: type[T],
    ) -> LLMResponse[T]:
        started = time.perf_counter()
        self.validate_model(request.model_id)

        handlers: dict[str, Any] = {
            "extraction": self._handle_extraction,
            "categorization": self._handle_categorization,
            "analysis": self._handle_analysis,
            "risk": self._handle_risk,
            "savings": self._handle_savings,
            "critic": self._handle_critic,
            "report": self._handle_report,
        }
        handler = handlers[request.agent_name]
        result = handler(request.payload)
        parsed = response_model.model_validate(result)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))

        return LLMResponse(
            parsed=parsed,
            provider=self.provider_name,
            model_id=request.model_id,
            token_usage=TokenUsage(
                input_tokens=0,
                output_tokens=0,
                reasoning_tokens=0,
                total_tokens=0,
            ),
            latency_ms=latency_ms,
            raw_text_length=len(request.user_prompt),
        )

    # ------------------------------------------------------------------
    # Agent 1: Extraction
    # ------------------------------------------------------------------
    def _handle_extraction(self, payload: dict[str, Any]) -> ExtractionOutput:
        raw_text = str(payload.get("text", "") or "").strip()
        default_currency = str(payload.get("default_currency", "TRY") or "TRY").upper()
        clarification_answers: list[dict[str, str]] = list(
            payload.get("clarification_answers") or []
        )
        clarification_rounds = int(payload.get("clarification_rounds", 0) or 0)

        resolved_currency, resolved_amounts, resolved_date, extra_text = (
            _parse_clarification_answers(clarification_answers)
        )

        combined_text = raw_text
        if extra_text and extra_text.lower() not in raw_text.lower():
            # If original text was empty or lacked amounts, append user's clarification details
            combined_text = f"{raw_text}. {extra_text}" if raw_text else extra_text

        clauses = _split_clauses(combined_text)
        has_injection = False
        safe_clauses: list[str] = []
        for clause in clauses:
            if _is_injection_clause(clause):
                has_injection = True
                continue
            safe_clauses.append(clause)

        items: list[ExtractedItem] = []
        goals: list[ExtractedGoal] = []
        questions: list[ClarificationQuestion] = []
        notes: list[str] = []
        detected_currencies: list[str] = []

        if has_injection:
            notes.append(
                "Kullanıcı metnindeki sistem dışı yönlendirme ifadeleri yok sayıldı; "
                "yalnızca finansal veri kalemleri işlendi."
            )

        # First pass: collect explicit currencies seen across all safe clauses
        explicit_currencies_in_text: set[str] = set()
        for clause in safe_clauses:
            _, cur, _ = _extract_amount_from_clause(clause)
            if cur:
                explicit_currencies_in_text.add(cur)
        if resolved_currency:
            explicit_currencies_in_text.add(resolved_currency)

        seen_signatures: dict[tuple[str, int, str], str] = {}
        subject_amounts: dict[tuple[str, str], list[tuple[str, int]]] = {}
        relative_date_found = False

        for clause in safe_clauses:
            lower = tr_lower(clause)
            is_approx = any(kw in lower for kw in _APPROXIMATE_KEYWORDS)
            amount_minor, explicit_cur, has_num = _extract_amount_from_clause(clause)
            occurred_date, is_relative_date = _extract_date_from_clause(clause)
            if is_relative_date:
                relative_date_found = True
            if occurred_date is None and resolved_date is not None:
                occurred_date = resolved_date

            # Check savings goal first (do not confuse future saving goals with transactions)
            if any(pat.search(clause) for pat in _GOAL_PATTERNS):
                if amount_minor is not None and amount_minor > 0:
                    tf_months: int | None = None
                    tf_match = _TIMEFRAME_MONTHS_RE.search(clause)
                    if tf_match:
                        if tf_match.group(1):
                            qty = int(tf_match.group(1))
                        else:
                            w_key = tr_lower(re.sub(r"\s+", " ", tf_match.group(2)))
                            qty = _TR_WORD_NUMBERS.get(w_key, 1)
                        unit = tr_lower(tf_match.group(3))
                        tf_months = qty * 12 if unit in {"yıl", "yil"} else qty

                    goal_currency = explicit_cur or resolved_currency
                    if goal_currency is None and len(explicit_currencies_in_text) == 1:
                        goal_currency = next(iter(explicit_currencies_in_text))
                    goal_currency = goal_currency or default_currency
                    if goal_currency not in detected_currencies:
                        detected_currencies.append(goal_currency)

                    goal_title = (
                        f"Tasarruf hedefi ({tf_months} ay)"
                        if tf_months is not None
                        else "Tasarruf hedefi"
                    )
                    goals.append(
                        ExtractedGoal(
                            goal_id=f"goal_{len(goals) + 1}",
                            title=goal_title,
                            target_amount_minor=amount_minor,
                            currency=goal_currency,
                            timeframe_months=tf_months,
                            is_approximate=is_approx,
                        )
                    )
                continue

            tx_type = _classify_clause_type(clause)
            if tx_type is None and not has_num:
                continue
            if tx_type is None:
                # Numeric clause with currency but generic wording -> treat as expense
                if explicit_cur is not None:
                    tx_type = "expense"
                else:
                    continue

            item_id = f"item_{len(items) + 1}"
            description = _clean_description(clause, tx_type)
            ambiguity_notes: list[str] = []

            # Resolve currency carefully: never silently invent when completely omitted
            item_currency = explicit_cur or resolved_currency
            if item_currency is None and len(explicit_currencies_in_text) == 1:
                item_currency = next(iter(explicit_currencies_in_text))
            elif item_currency is None and clarification_rounds >= 2:
                item_currency = default_currency
                ambiguity_notes.append(
                    f"Para birimi belirtilmediği için profil varsayılanı ({default_currency}) "
                    "kullanıldı."
                )

            if item_currency and item_currency not in detected_currencies:
                detected_currencies.append(item_currency)

            # Check if a clarification answer supplied a missing amount
            if amount_minor is None:
                q_key = f"q_amount_{item_id}"
                if q_key in resolved_amounts:
                    amount_minor = resolved_amounts[q_key]
                else:
                    ambiguity_notes.append("Tutar açıkça belirtilmemiş.")
                    questions.append(
                        ClarificationQuestion(
                            question_id=q_key,
                            field="amount",
                            item_ref=item_id,
                            question_tr=f"'{description}' kalemi için kesin tutar nedir?",
                            required=True,
                        )
                    )

            if is_approx:
                ambiguity_notes.append("Yaklaşık / tahmini ifade içeriyor.")
            if is_relative_date:
                ambiguity_notes.append("Göreli tarih ifadesi içeriyor; dönem doğrulanmalıdır.")

            # Duplicate & contradiction tracking
            dup_of: str | None = None
            subj = _subject_key(description)
            if amount_minor is not None:
                sig = (tx_type, amount_minor, subj)
                if sig in seen_signatures:
                    dup_of = seen_signatures[sig]
                    ambiguity_notes.append(f"'{dup_of}' kalemiyle mükerrer aday.")
                else:
                    seen_signatures[sig] = item_id
                subject_amounts.setdefault((tx_type, subj), []).append((item_id, amount_minor))

            items.append(
                ExtractedItem(
                    item_id=item_id,
                    type=tx_type,
                    description=description,
                    amount_minor=amount_minor,
                    currency=item_currency,
                    occurred_date=occurred_date,
                    is_approximate=is_approx,
                    duplicate_candidate_of=dup_of,
                    source_excerpt=clause[:200],
                    ambiguity_notes=ambiguity_notes,
                )
            )

        # Flag missing currency if any item still has currency=None
        missing_currency_items = [it for it in items if it.currency is None]
        if missing_currency_items:
            questions.append(
                ClarificationQuestion(
                    question_id="q_currency_missing",
                    field="currency",
                    item_ref=missing_currency_items[0].item_id,
                    question_tr=(
                        "Belirttiğiniz bazı tutarlarda para birimi yer almıyor. "
                        "Bu tutarların para birimi nedir? (Örn: TRY, USD, EUR)"
                    ),
                    required=True,
                )
            )

        # Flag contradictory amounts for singular subjects (e.g., kira or maaş twice differently)
        singular_subjects = {"kira", "maas", "gelir"}
        for (entry_type, subj), entries in subject_amounts.items():
            distinct_amounts = {amt for _, amt in entries}
            if (
                subj in singular_subjects
                and len(distinct_amounts) > 1
                and not clarification_answers
            ):
                formatted_vals = ", ".join(
                    format_minor_tr(a, default_currency) for a in sorted(distinct_amounts)
                )
                questions.append(
                    ClarificationQuestion(
                        question_id=f"q_contradiction_{entry_type}_{subj}",
                        field="contradiction",
                        item_ref=entries[0][0],
                        question_tr=(
                            f"'{subj}' için birden fazla farklı tutar ({formatted_vals}) "
                            "belirtilmiş görünüyor. Hangisi geçerli tutardır?"
                        ),
                        required=True,
                    )
                )

        if relative_date_found:
            notes.append(
                "Metinde göreli tarih ifadesi ('geçen ay' vb.) tespit edildi; "
                "seçili analiz dönemi esas alındı."
            )

        # Empty / nonsense / injection-only input -> polite Turkish clarification, no invented items
        if not items and not goals:
            questions.append(
                ClarificationQuestion(
                    question_id="q_input_missing",
                    field="input_missing",
                    item_ref=None,
                    question_tr=(
                        "Metinde analiz edilebilecek tutar içeren bir gelir veya gider kalemi "
                        "bulunamadı. Örnek olarak aylık gelirinizi ve temel giderlerinizi "
                        "para birimiyle birlikte (ör. 'Aylık gelirim 50.000 TL, kiram 15.000 TL') "
                        "paylaşabilir misiniz?"
                    ),
                    required=True,
                )
            )

        return ExtractionOutput(
            items=items,
            goals=goals,
            clarification_questions=questions,
            detected_currencies=detected_currencies,
            has_untrusted_instructions=has_injection,
            extraction_notes=notes,
        )

    # ------------------------------------------------------------------
    # Agent 2: Categorization
    # ------------------------------------------------------------------
    def _handle_categorization(self, payload: dict[str, Any]) -> CategorizationOutput:
        items: list[dict[str, Any]] = list(payload.get("items") or [])
        categories: list[dict[str, Any]] = list(payload.get("categories") or [])
        allowed_slugs = {
            str(cat.get("slug", "")).strip()
            for cat in categories
            if str(cat.get("slug", "")).strip()
        } or set(STANDARD_CATEGORY_SLUGS)

        categorized: list[CategorizedItem] = []
        unmapped_count = 0

        for item in items:
            item_id = str(item.get("item_id", ""))
            tx_type = str(item.get("type", "expense"))
            description = str(item.get("description", ""))
            excerpt = str(item.get("source_excerpt", ""))
            combined = tr_lower(f"{description} {excerpt}".strip())
            desc_lower = tr_lower(description.strip())

            # Check explicit ambiguous descriptions first
            if any(pat.search(desc_lower) for pat in _AMBIGUOUS_DESC_PATTERNS):
                unmapped_count += 1
                categorized.append(
                    CategorizedItem(
                        item_id=item_id,
                        category_slug="diger",
                        confidence=Decimal("0.45"),
                        rationale_tr=(
                            "İşlem açıklaması genel/belirsiz olduğu için 'diger' kategorisine "
                            "atandı; kullanıcı doğrulaması önerilir."
                        ),
                        needs_user_review=True,
                    )
                )
                continue

            # Transaction-type deterministic anchors
            if tx_type == "debt_payment" and "borc_kredi" in allowed_slugs:
                categorized.append(
                    CategorizedItem(
                        item_id=item_id,
                        category_slug="borc_kredi",
                        confidence=Decimal("0.96"),
                        rationale_tr="Borç veya kredi taksit ödemesi olarak sınıflandırıldı.",
                        needs_user_review=False,
                    )
                )
                continue

            if tx_type == "saving" and "tasarruf" in allowed_slugs:
                categorized.append(
                    CategorizedItem(
                        item_id=item_id,
                        category_slug="tasarruf",
                        confidence=Decimal("0.96"),
                        rationale_tr="Tasarruf ve birikim katkısı olarak sınıflandırıldı.",
                        needs_user_review=False,
                    )
                )
                continue

            if tx_type == "income":
                categorized.append(
                    CategorizedItem(
                        item_id=item_id,
                        category_slug="diger",
                        confidence=Decimal("0.92"),
                        rationale_tr="Gelir kalemi olarak işaretlendi.",
                        needs_user_review=False,
                    )
                )
                continue

            # Match against 14 specific expense/finance category rules
            matched_slug: str | None = None
            matched_rationale = ""
            for slug, keywords, rationale in _CATEGORY_RULES:
                if slug not in allowed_slugs:
                    continue
                if any(kw in combined for kw in keywords):
                    matched_slug = slug
                    matched_rationale = rationale
                    break

            if matched_slug is not None:
                categorized.append(
                    CategorizedItem(
                        item_id=item_id,
                        category_slug=matched_slug,
                        confidence=Decimal("0.91"),
                        rationale_tr=matched_rationale,
                        needs_user_review=False,
                    )
                )
            else:
                unmapped_count += 1
                categorized.append(
                    CategorizedItem(
                        item_id=item_id,
                        category_slug="diger",
                        confidence=Decimal("0.55"),
                        rationale_tr=(
                            "Açıklama standart harcama kategorileriyle net eşleşmediği için "
                            "'diger' olarak işaretlendi."
                        ),
                        needs_user_review=True,
                    )
                )

        return CategorizationOutput(
            categorized_items=categorized,
            unmapped_count=unmapped_count,
        )

    # ------------------------------------------------------------------
    # Agent 3: Financial Analysis (reads ONLY FinanceMetrics)
    # ------------------------------------------------------------------
    def _handle_analysis(self, payload: dict[str, Any]) -> AnalysisOutput:
        metrics: dict[str, Any] = dict(payload.get("metrics") or {})
        metric_index: dict[str, Any] = dict(metrics.get("metric_index") or {})
        currency = str(metrics.get("currency", "TRY"))
        total_income = int(metrics.get("total_income_minor", 0) or 0)
        total_outflow = int(metrics.get("total_outflow_minor", 0) or 0)
        net_cashflow = int(metrics.get("net_cashflow_minor", 0) or 0)
        total_debt = int(metrics.get("total_debt_payment_minor", 0) or 0)
        savings_rate = _to_decimal(metrics.get("savings_rate"))
        debt_burden = _to_decimal(metrics.get("debt_burden_ratio"))
        has_prev = bool(metrics.get("has_previous_period", False))
        period_comparison: dict[str, Any] | None = metrics.get("period_comparison")
        breakdowns: list[dict[str, Any]] = list(metrics.get("category_breakdowns") or [])
        budget_variances: list[dict[str, Any]] = list(metrics.get("budget_variances") or [])
        goal_projections: list[dict[str, Any]] = list(metrics.get("goal_projections") or [])
        extracted_items: list[dict[str, Any]] = list(payload.get("extracted_items") or [])

        def _valid_refs(*refs: str) -> list[str]:
            return [r for r in refs if r in metric_index]

        insights: list[InsightItem] = []
        data_gaps: list[str] = []

        # 1. Income vs Outflow & Net Cashflow
        if total_income > 0 or total_outflow > 0:
            if net_cashflow >= 0:
                interp = (
                    f"Dönem sonunda {format_minor_tr(net_cashflow, currency)} pozitif nakit "
                    f"fazlası oluşmuştur; tasarruf oranı {_format_pct_tr(savings_rate)} "
                    "düzeyindedir."
                )
            else:
                interp = (
                    f"Toplam çıkışlar geliri {format_minor_tr(abs(net_cashflow), currency)} "
                    "tutarında aşmaktadır; nakit dengesi yakından izlenmelidir."
                )
            insights.append(
                InsightItem(
                    insight_id="insight_cashflow",
                    title_tr="Gelir ve Gider Dengesi",
                    observation_tr=(
                        f"Toplam gelir {format_minor_tr(total_income, currency)}, "
                        f"toplam nakit çıkışı (gider + borç ödemesi) "
                        f"{format_minor_tr(total_outflow, currency)} ve net nakit akışı "
                        f"{format_minor_tr(net_cashflow, currency)} olarak hesaplanmıştır."
                    ),
                    interpretation_tr=interp,
                    metric_refs=_valid_refs(
                        "total_income",
                        "total_outflow",
                        "net_cashflow",
                        "total_income_minor",
                        "total_outflow_minor",
                        "net_cashflow_minor",
                        "savings_rate",
                    ),
                )
            )
        else:
            data_gaps.append("Dönem için hesaplanabilir gelir veya gider kaydı bulunmamaktadır.")

        # 2. Top spending category
        if breakdowns:
            sorted_cats = sorted(
                breakdowns,
                key=lambda c: int(c.get("amount_minor", c.get("total_minor", 0)) or 0),
                reverse=True,
            )
            top = sorted_cats[0]
            top_slug = str(top.get("category_slug", "diger"))
            top_name = str(top.get("category_name_tr") or top.get("category_name") or top_slug)
            top_minor = int(top.get("amount_minor", top.get("total_minor", 0)) or 0)
            top_share = _to_decimal(top.get("share_of_outflow"))
            share_ref = f"cat_share:{top_slug}"
            total_ref = f"cat_total:{top_slug}"
            insights.append(
                InsightItem(
                    insight_id="insight_top_category",
                    title_tr=f"En Yüksek Harcama Kalemi: {top_name}",
                    observation_tr=(
                        f"'{top_name}' kategorisi {format_minor_tr(top_minor, currency)} ile "
                        f"toplam nakit çıkışlarının {_format_pct_tr(top_share)} payını "
                        "oluşturmaktadır."
                    ),
                    interpretation_tr=(
                        "Bütçe önceliklendirmesinde en büyük paya sahip kategoriyi bilmek "
                        "sabit ve değişken gider ayrımını netleştirir."
                    ),
                    metric_refs=_valid_refs(
                        share_ref, total_ref, "total_outflow", "total_outflow_minor"
                    ),
                    category_slug=top_slug,
                )
            )

        # 3. Debt burden insight
        if total_debt > 0:
            insights.append(
                InsightItem(
                    insight_id="insight_debt_burden",
                    title_tr="Borç ve Kredi Ödeme Yükü",
                    observation_tr=(
                        f"Dönem içi borç/kredi ödemesi {format_minor_tr(total_debt, currency)} "
                        f"olup gelire oranı {_format_pct_tr(debt_burden)} seviyesindedir."
                    ),
                    interpretation_tr=(
                        "Borç yükünün gelire oranını düzenli takip etmek finansal esnekliği "
                        "korumaya yardımcı olur."
                    ),
                    metric_refs=_valid_refs(
                        "total_debt_payment", "total_debt_payment_minor", "debt_burden_ratio"
                    ),
                    category_slug="borc_kredi",
                )
            )

        # 4. Budget variance insight
        over_budgets = [
            bv for bv in budget_variances if int(bv.get("variance_minor", 0) or 0) < 0
        ]
        if over_budgets:
            first_over = over_budgets[0]
            b_slug = str(first_over.get("category_slug", "diger"))
            over_amt = abs(int(first_over.get("variance_minor", 0) or 0))
            insights.append(
                InsightItem(
                    insight_id="insight_budget_variance",
                    title_tr="Bütçe Hedefi Sapması",
                    observation_tr=(
                        f"'{b_slug}' kategorisinde belirlenen bütçe limiti "
                        f"{format_minor_tr(over_amt, currency)} tutarında aşılmıştır."
                    ),
                    interpretation_tr=(
                        "Bütçe üstü gerçekleşen kategorilerde haftalık harcama takibi yapmak "
                        "dönem sonu sapmasını sınırlayabilir."
                    ),
                    metric_refs=_valid_refs(
                        f"budget_util:{b_slug}",
                        f"budget_variance:{b_slug}",
                        "budget_utilization_ratio",
                    ),
                    category_slug=b_slug,
                )
            )

        # 5. Goal projection insight
        if goal_projections:
            gp = goal_projections[0]
            g_title = str(gp.get("name") or gp.get("title") or "Tasarruf hedefi")
            est_months = gp.get("estimated_months_to_goal")
            req_monthly = gp.get("required_monthly_minor") or gp.get("monthly_contribution_minor")
            if est_months is not None:
                obs_goal = (
                    f"'{g_title}' hedefi mevcut birikim kapasitesiyle yaklaşık "
                    f"{int(est_months)} ayda ulaşılabilir görünmektedir."
                )
            elif req_monthly is not None:
                obs_goal = (
                    f"'{g_title}' hedefi için aylık katkı kapasitesi "
                    f"{format_minor_tr(int(req_monthly), currency)} olarak hesaplanmıştır."
                )
            else:
                obs_goal = f"'{g_title}' hedefi için ek aylık birikim kapasitesi gerekmektedir."
            insights.append(
                InsightItem(
                    insight_id="insight_goal_gap",
                    title_tr=f"Hedef Değerlendirmesi: {g_title}",
                    observation_tr=obs_goal,
                    interpretation_tr=(
                        "Mevcut net nakit akışınızla hedef gereksinimini karşılaştırarak "
                        "gerçekçi aylık adımlar planlayabilirsiniz."
                    ),
                    metric_refs=_valid_refs(
                        "net_cashflow", "net_cashflow_minor", "savings_rate"
                    ),
                )
            )

        # Period comparison note (STRICT: never fabricate trend when has_previous_period == False)
        if has_prev and period_comparison:
            outflow_block = period_comparison.get("total_outflow")
            if isinstance(outflow_block, dict):
                delta_outflow = int(outflow_block.get("delta_minor", 0) or 0)
            else:
                delta_outflow = int(period_comparison.get("outflow_delta_minor", 0) or 0)
            direction = "artış" if delta_outflow > 0 else "azalış"
            period_note = (
                "Önceki dönem verisiyle karşılaştırıldığında toplam nakit çıkışında "
                f"{format_minor_tr(abs(delta_outflow), currency)} tutarında {direction} "
                "gözlenmiştir."
            )
            insights.append(
                InsightItem(
                    insight_id="insight_period_comparison",
                    title_tr="Dönemler Arası Karşılaştırma",
                    observation_tr=period_note,
                    interpretation_tr=(
                        "Önceki dönemle farkın ana nedenlerini kategori bazlı dağılımda "
                        "inceleyebilirsiniz."
                    ),
                    metric_refs=_valid_refs(
                        "total_outflow", "total_outflow_minor", "period_outflow_delta_minor"
                    ),
                )
            )
        else:
            period_note = (
                "Önceki dönem verisi bulunmadığı için dönemler arası eğilim karşılaştırması "
                "yapılmadı."
            )
            data_gaps.append("Önceki dönem verisi bulunmamaktadır.")

        approx_count = sum(1 for it in extracted_items if it.get("is_approximate"))
        if approx_count > 0:
            data_gaps.append(
                f"{approx_count} kalem yaklaşık/tahmini tutar içerdiği için sonuçlarda "
                "küçük sapma payı bulunabilir."
            )
        excluded_ids = list(metrics.get("excluded_item_ids") or [])
        if excluded_ids:
            data_gaps.append(
                f"Ana para birimi ({currency}) dışındaki {len(excluded_ids)} kalem "
                "dönüşüm kuru uygulanmadan toplam hesaplamasının dışında bırakıldı."
            )

        return AnalysisOutput(
            insights=insights,
            period_comparison_note_tr=period_note,
            data_gaps=data_gaps,
        )

    # ------------------------------------------------------------------
    # Agent 4: Risk & Anomaly (deterministic evidence-backed thresholds)
    # ------------------------------------------------------------------
    def _handle_risk(self, payload: dict[str, Any]) -> RiskOutput:
        metrics: dict[str, Any] = dict(payload.get("metrics") or {})
        metric_index: dict[str, Any] = dict(metrics.get("metric_index") or {})
        currency = str(metrics.get("currency", "TRY"))
        total_income = int(metrics.get("total_income_minor", 0) or 0)
        total_outflow = int(metrics.get("total_outflow_minor", 0) or 0)
        net_cashflow = int(metrics.get("net_cashflow_minor", 0) or 0)
        savings_rate = _to_decimal(metrics.get("savings_rate"))
        debt_burden = _to_decimal(metrics.get("debt_burden_ratio"))
        breakdowns: list[dict[str, Any]] = list(metrics.get("category_breakdowns") or [])
        budget_variances: list[dict[str, Any]] = list(metrics.get("budget_variances") or [])
        excluded_ids: list[str] = list(metrics.get("excluded_item_ids") or [])
        extracted_items: list[dict[str, Any]] = list(payload.get("extracted_items") or [])

        def _valid_refs(*refs: str) -> list[str]:
            return [r for r in refs if r in metric_index]

        risks: list[RiskFlag] = []

        # 1. Negative cashflow
        if net_cashflow < 0:
            risks.append(
                RiskFlag(
                    risk_id="risk_negative_cashflow",
                    code="NEGATIVE_CASHFLOW",
                    severity="high",
                    title_tr="Gelirden Fazla Gider (Negatif Nakit Akışı)",
                    reason_tr=(
                        "Dönem içi toplam gider ve borç ödemeleri toplam geliri aşmaktadır."
                    ),
                    evidence_tr=(
                        f"Net nakit akışı {format_minor_tr(net_cashflow, currency)} "
                        f"(Gelir: {format_minor_tr(total_income, currency)}, "
                        f"Çıkış: {format_minor_tr(total_outflow, currency)})."
                    ),
                    metric_refs=_valid_refs(
                        "net_cashflow",
                        "total_income",
                        "total_outflow",
                        "net_cashflow_minor",
                        "total_income_minor",
                        "total_outflow_minor",
                    ),
                )
            )

        # 2. High debt burden
        if debt_burden >= Decimal("0.30"):
            sev: RiskSeverity = "high" if debt_burden >= Decimal("0.35") else "medium"
            risks.append(
                RiskFlag(
                    risk_id="risk_high_debt_burden",
                    code="HIGH_DEBT_BURDEN",
                    severity=sev,
                    title_tr="Yüksek Borç Ödeme Yükü",
                    reason_tr=(
                        "Borç ve kredi taksitlerinin gelire oranı dikkat eşiği olan %30'un "
                        "üzerindedir."
                    ),
                    evidence_tr=f"Borç yükü oranı {_format_pct_tr(debt_burden)} olarak hesaplandı.",
                    metric_refs=_valid_refs(
                        "debt_burden_ratio", "total_debt_payment", "total_debt_payment_minor"
                    ),
                )
            )

        # 3. Low savings rate (only when income > 0 and cashflow >= 0)
        effective_savings_ratio = (
            savings_rate
            if savings_rate > Decimal("0")
            else (
                Decimal(net_cashflow) / Decimal(total_income)
                if total_income > 0 and net_cashflow > 0
                else Decimal("0")
            )
        )
        if total_income > 0 and Decimal("0") <= effective_savings_ratio < Decimal("0.10"):
            risks.append(
                RiskFlag(
                    risk_id="risk_low_savings_rate",
                    code="LOW_SAVINGS_RATE",
                    severity="medium",
                    title_tr="Düşük Tasarruf Oranı",
                    reason_tr=(
                        "Mevcut tasarruf oranı %10 eşiğinin altındadır; beklenmedik giderler "
                        "için nakit tamponu dar kalabilir."
                    ),
                    evidence_tr=(
                        f"Hesaplanan tasarruf oranı {_format_pct_tr(effective_savings_ratio)}."
                    ),
                    metric_refs=_valid_refs("savings_rate", "net_cashflow", "net_cashflow_minor"),
                )
            )

        # 4. High discretionary spending share
        discretionary_slugs = {"restoran_yemek", "eglence", "giyim_bakim"}
        disc_minor = 0
        disc_refs: list[str] = []
        for cat in breakdowns:
            slug = str(cat.get("category_slug", ""))
            if slug in discretionary_slugs:
                disc_minor += int(cat.get("amount_minor", cat.get("total_minor", 0)) or 0)
                disc_refs.append(f"cat_share:{slug}")
        if disc_minor > 0 and total_outflow > 0:
            disc_share = Decimal(disc_minor) / Decimal(total_outflow)
            if disc_share >= Decimal("0.22"):
                risks.append(
                    RiskFlag(
                        risk_id="risk_high_discretionary",
                        code="HIGH_DISCRETIONARY_SHARE",
                        severity="medium",
                        title_tr="İsteğe Bağlı Harcama Payı Yüksek",
                        reason_tr=(
                            "Dışarıda yemek, eğlence ve giyim kalemlerinin toplam çıkış içindeki "
                            "payı %22 eşiğini aşmaktadır."
                        ),
                        evidence_tr=(
                            "İsteğe bağlı harcamalar toplam "
                            f"{format_minor_tr(disc_minor, currency)} "
                            f"(toplam çıkışın {_format_pct_tr(disc_share)})."
                        ),
                        metric_refs=_valid_refs(*disc_refs, "total_outflow", "total_outflow_minor"),
                    )
                )

        # 4b. Recurring subscriptions review (informational, evidence-backed)
        sub_minor = 0
        for cat in breakdowns:
            if str(cat.get("category_slug", "")) == "abonelikler":
                sub_minor += int(cat.get("amount_minor", cat.get("total_minor", 0)) or 0)
        if sub_minor > 0:
            risks.append(
                RiskFlag(
                    risk_id="risk_subscription_review",
                    code="SUBSCRIPTION_REVIEW",
                    severity="info",
                    title_tr="Tekrarlayan Abonelik Gözden Geçirmesi",
                    reason_tr=(
                        "Düzenli abonelik ödemeleri zaman içinde fark edilmeden artabilir; "
                        "aktif kullanılmayan aboneliklerin periyodik kontrolü önerilir."
                    ),
                    evidence_tr=(
                        f"Dönem içi abonelik toplamı {format_minor_tr(sub_minor, currency)} "
                        "olarak kaydedilmiştir."
                    ),
                    metric_refs=_valid_refs(
                        "cat_total:abonelikler",
                        "cat_share:abonelikler",
                        "total_outflow",
                        "total_outflow_minor",
                    ),
                )
            )

        # 5. Budget overruns
        for idx, bv in enumerate(budget_variances, start=1):
            variance_minor = int(bv.get("variance_minor", 0) or 0)
            if variance_minor < 0:
                b_slug = str(bv.get("category_slug", "diger"))
                limit_minor = int(bv.get("limit_minor", 0) or 0)
                over_ratio = (
                    Decimal(abs(variance_minor)) / Decimal(limit_minor)
                    if limit_minor > 0
                    else Decimal("1")
                )
                b_sev: RiskSeverity = "high" if over_ratio >= Decimal("0.20") else "medium"
                risks.append(
                    RiskFlag(
                        risk_id=f"risk_budget_overrun_{idx}",
                        code="BUDGET_OVERRUN",
                        severity=b_sev,
                        title_tr=f"Bütçe Aşımı: {b_slug}",
                        reason_tr="Kategori harcaması tanımlı dönem bütçesini aşmıştır.",
                        evidence_tr=(
                            f"Limit: {format_minor_tr(limit_minor, currency)}, "
                            f"aşım tutarı: {format_minor_tr(abs(variance_minor), currency)}."
                        ),
                        metric_refs=_valid_refs(
                            f"budget_util:{b_slug}",
                            f"budget_variance:{b_slug}",
                            "budget_utilization_ratio",
                        ),
                    )
                )

        # 6. Duplicate candidates
        dup_items = [
            str(it.get("item_id"))
            for it in extracted_items
            if it.get("duplicate_candidate_of")
        ]
        if dup_items:
            risks.append(
                RiskFlag(
                    risk_id="risk_duplicate_candidates",
                    code="DUPLICATE_CANDIDATE",
                    severity="low",
                    title_tr="Olası Mükerrer İşlem Kaydı",
                    reason_tr=(
                        "Aynı tutar ve açıklamaya sahip birden fazla işlem kaydı tespit edildi."
                    ),
                    evidence_tr=(
                        f"{len(dup_items)} kalem mükerrer aday olarak işaretlendi; "
                        "onay öncesinde kontrol edilmesi önerilir."
                    ),
                    item_refs=dup_items,
                )
            )

        # 7. Approximate values uncertainty
        approx_items = [
            str(it.get("item_id")) for it in extracted_items if it.get("is_approximate")
        ]
        if approx_items:
            risks.append(
                RiskFlag(
                    risk_id="risk_approximate_values",
                    code="APPROXIMATE_DATA_UNCERTAINTY",
                    severity="info",
                    title_tr="Yaklaşık Tutar Belirsizliği",
                    reason_tr="Bazı kalemler tahmini/yaklaşık ifadelerle girilmiştir.",
                    evidence_tr=(
                        f"{len(approx_items)} işlem yaklaşık olarak işaretlendi; "
                        "kesin tutarlarla güncelleme doğruluğu artırır."
                    ),
                    item_refs=approx_items,
                )
            )

        # 8. Multi-currency excluded items
        if excluded_ids:
            risks.append(
                RiskFlag(
                    risk_id="risk_multi_currency",
                    code="MULTI_CURRENCY_DETECTED",
                    severity="info",
                    title_tr="Farklı Para Birimi Tespit Edildi",
                    reason_tr=(
                        f"Ana analiz para birimi ({currency}) dışındaki işlemler canlı kur "
                        "çevrimi olmadan toplama dahil edilmedi."
                    ),
                    evidence_tr=f"Hariç tutulan kalem sayısı: {len(excluded_ids)}.",
                    item_refs=excluded_ids,
                )
            )

        severity_rank: dict[RiskSeverity, int] = {"info": 0, "low": 1, "medium": 2, "high": 3}
        overall: RiskSeverity = "info"
        for r in risks:
            if severity_rank[r.severity] > severity_rank[overall]:
                overall = r.severity

        return RiskOutput(risks=risks, overall_risk_level=overall)

    # ------------------------------------------------------------------
    # Agent 5: Savings Coach (non-judgmental, essential-safe, bounded)
    # ------------------------------------------------------------------
    def _handle_savings(self, payload: dict[str, Any]) -> SavingsOutput:
        metrics: dict[str, Any] = dict(payload.get("metrics") or {})
        metric_index: dict[str, Any] = dict(metrics.get("metric_index") or {})
        currency = str(metrics.get("currency", "TRY"))
        net_cashflow = int(metrics.get("net_cashflow_minor", 0) or 0)
        breakdowns: list[dict[str, Any]] = list(metrics.get("category_breakdowns") or [])
        goals: list[dict[str, Any]] = list(payload.get("goals") or [])
        extracted_goals: list[dict[str, Any]] = list(payload.get("extracted_goals") or [])
        all_goals = [*extracted_goals, *goals]
        primary_goal = all_goals[0] if all_goals else None
        primary_goal_id = (
            str(primary_goal.get("goal_id") or primary_goal.get("id") or "")
            if primary_goal
            else None
        ) or None
        primary_goal_title = (
            str(primary_goal.get("title", "tasarruf hedefiniz")) if primary_goal else None
        )

        def _valid_refs(*refs: str) -> list[str]:
            return [r for r in refs if r in metric_index]

        # Only target safe, optimizable categories — NEVER essential categories!
        optimizable_plans: dict[str, tuple[str, str, Decimal, Decimal, str, str]] = {
            "restoran_yemek": (
                "Dışarıda Yemek Harcamasında Kademeli Planlama",
                "Haftada 1–2 öğünü evde hazırlayarak veya haftalık dışarıda yemek limiti "
                "belirleyerek bu kalemde sürdürülebilir tasarruf sağlayabilirsiniz.",
                Decimal("0.15"),
                Decimal("0.30"),
                "medium",
                "high",
            ),
            "abonelikler": (
                "Aktif Abonelikleri Gözden Geçirme",
                "Son 30 günde düzenli kullanılmayan abonelikleri duraklatmak veya ortak "
                "paketlere geçmek düzenli aylık nakit akışı yaratabilir.",
                Decimal("0.20"),
                Decimal("0.40"),
                "easy",
                "high",
            ),
            "eglence": (
                "Eğlence ve Sosyal Etkinlik Bütçesi Belirleme",
                "Sosyal aktiviteler için dönem başında aylık bir tavan belirlemek keyifli "
                "harcamaları korurken bütçe kontrolünü güçlendirir.",
                Decimal("0.15"),
                Decimal("0.30"),
                "easy",
                "medium",
            ),
            "giyim_bakim": (
                "Giyim Alışverişinde 48 Saat Bekleme Kuralı",
                "Plan dışı giyim ve bakım alımlarında kısa bir bekleme süresi uygulamak "
                "dürtüsel harcamaları azaltmaya yardımcı olabilir.",
                Decimal("0.15"),
                Decimal("0.25"),
                "easy",
                "medium",
            ),
            "market_gida": (
                "Haftalık Liste ile Market Planlaması",
                "Haftalık menü ve alışveriş listesi oluşturmak temel beslenmeden ödün "
                "vermeden gıda israfını ve plansız sepet artışlarını azaltabilir.",
                Decimal("0.05"),
                Decimal("0.12"),
                "medium",
                "medium",
            ),
            "ulasim": (
                "Ulaşım ve Abonman Seçeneklerini Optimize Etme",
                "Sık kullanılan güzergâhlarda aylık abonman veya toplu taşıma kombinasyonu "
                "değerlendirilerek ulaşım maliyeti dengelenebilir.",
                Decimal("0.10"),
                Decimal("0.20"),
                "medium",
                "low",
            ),
        }

        recommendations: list[SavingsRecommendation] = []
        sorted_cats = sorted(
            breakdowns,
            key=lambda c: int(c.get("amount_minor", c.get("total_minor", 0)) or 0),
            reverse=True,
        )

        for cat in sorted_cats:
            slug = str(cat.get("category_slug", ""))
            spend_minor = int(cat.get("amount_minor", cat.get("total_minor", 0)) or 0)
            if (
                slug in ESSENTIAL_CATEGORY_SLUGS
                or slug not in optimizable_plans
                or spend_minor <= 0
            ):
                continue

            title, action, min_pct, max_pct, diff, prio = optimizable_plans[slug]
            impact_min = max(1, int((Decimal(spend_minor) * min_pct).quantize(Decimal("1"))))
            impact_max = min(
                spend_minor,
                max(impact_min, int((Decimal(spend_minor) * max_pct).quantize(Decimal("1")))),
            )
            goal_clause = (
                f" Bu adım '{primary_goal_title}' hedefinize ulaşmanızı hızlandırabilir."
                if primary_goal_title
                else ""
            )
            rationale = (
                f"Bu kategoride {format_minor_tr(spend_minor, currency)} harcama gerçekleşmiştir."
                f"{goal_clause}"
            )

            recommendations.append(
                SavingsRecommendation(
                    recommendation_id=f"rec_{slug}",
                    title_tr=title,
                    rationale_tr=rationale,
                    action_tr=action,
                    category_slug=slug,
                    linked_goal_id=primary_goal_id,
                    estimated_monthly_impact_minor_min=impact_min,
                    estimated_monthly_impact_minor_max=impact_max,
                    currency=currency,
                    difficulty=diff,
                    priority=prio,
                    metric_refs=_valid_refs(f"cat_total:{slug}", f"cat_share:{slug}"),
                    user_approved=False,
                )
            )
            if len(recommendations) >= 4:
                break

        # If user has positive cashflow and a goal, add automated goal transfer habit
        if primary_goal is not None and net_cashflow > 0:
            target_minor = int(
                primary_goal.get("target_amount_minor", primary_goal.get("target_minor", 0)) or 0
            )
            tf_months = primary_goal.get("timeframe_months")
            if target_minor > 0:
                if tf_months and int(tf_months) > 0:
                    needed_monthly = int(
                        (Decimal(target_minor) / Decimal(int(tf_months))).quantize(
                            Decimal("1"), rounding=ROUND_HALF_UP
                        )
                    )
                    if net_cashflow >= needed_monthly:
                        feasibility_note = (
                            f"'{primary_goal_title}' hedefi için aylık yaklaşık "
                            f"{format_minor_tr(needed_monthly, currency)} birikim gerekiyor. "
                            f"Mevcut {format_minor_tr(net_cashflow, currency)} net nakit fazlanız "
                            "bu hedefi karşılayabilecek düzeydedir."
                        )
                    else:
                        gap = needed_monthly - net_cashflow
                        feasibility_note = (
                            f"'{primary_goal_title}' hedefi için aylık yaklaşık "
                            f"{format_minor_tr(needed_monthly, currency)} gerekiyor; mevcut net "
                            f"nakit akışına göre aylık {format_minor_tr(gap, currency)} ek "
                            "tasarruf veya vade uzatımı değerlendirilebilir."
                        )
                else:
                    feasibility_note = (
                        f"Mevcut {format_minor_tr(net_cashflow, currency)} aylık net nakit "
                        f"fazlasının bir bölümünü düzenli olarak '{primary_goal_title}' hedefine "
                        "ayırabilirsiniz."
                    )
            else:
                feasibility_note = None

            recommendations.append(
                SavingsRecommendation(
                    recommendation_id="rec_goal_allocation",
                    title_tr="Gelir Gününde Hedef Bazlı Birikim Ayırma",
                    rationale_tr=(
                        f"Mevcut pozitif net nakit akışınız "
                        f"({format_minor_tr(net_cashflow, currency)}) hedef odaklı düzenli "
                        "birikim alışkanlığı kurmak için uygun bir zemin sunmaktadır."
                    ),
                    action_tr=(
                        "Gelirinizin yattığı gün belirlediğiniz tutarı ayrı bir birikim "
                        "bölümüne ayırarak dönem içi harcama baskısından koruyabilirsiniz."
                    ),
                    category_slug=None,
                    linked_goal_id=primary_goal_id,
                    estimated_monthly_impact_minor_min=None,
                    estimated_monthly_impact_minor_max=None,
                    currency=currency,
                    difficulty="easy",
                    priority="high",
                    metric_refs=_valid_refs("net_cashflow", "net_cashflow_minor", "savings_rate"),
                    user_approved=False,
                )
            )
        else:
            feasibility_note = None
            if primary_goal is not None and net_cashflow <= 0:
                feasibility_note = (
                    "Mevcut net nakit akışı sıfır veya negatif olduğundan öncelikle "
                    "nakit dengesini pozitife çevirmek hedefinize sağlam temel oluşturacaktır."
                )

        if not recommendations:
            recommendations.append(
                SavingsRecommendation(
                    recommendation_id="rec_expense_tracking",
                    title_tr="Haftalık Kategori Bazlı Harcama Takibi",
                    rationale_tr=(
                        "Mevcut veride isteğe bağlı yüksek harcama kalemi sınırlıdır; "
                        "düzenli kayıt tutmak gelecek dönemlerde tasarruf fırsatlarını "
                        "görünür kılar."
                    ),
                    action_tr=(
                        "Haftada bir 5 dakika ayırarak harcamalarınızı kategorilere göre "
                        "gözden geçirebilir ve aylık bütçe limitleri tanımlayabilirsiniz."
                    ),
                    category_slug=None,
                    linked_goal_id=primary_goal_id,
                    estimated_monthly_impact_minor_min=None,
                    estimated_monthly_impact_minor_max=None,
                    currency=currency,
                    difficulty="easy",
                    priority="medium",
                    metric_refs=_valid_refs("total_outflow", "total_outflow_minor"),
                    user_approved=False,
                )
            )

        return SavingsOutput(
            recommendations=recommendations,
            goal_feasibility_note_tr=feasibility_note,
        )

    # ------------------------------------------------------------------
    # Agent 6: Critic (evaluates pre-critic findings + semantic audit)
    # ------------------------------------------------------------------
    def _handle_critic(self, payload: dict[str, Any]) -> CriticOutput:
        pre_issues_raw: list[dict[str, Any]] = list(payload.get("pre_critic_issues") or [])
        pre_targets: list[str] = list(payload.get("pre_critic_targets") or [])

        issues = [CriticIssue.model_validate(item) for item in pre_issues_raw]
        errors = [iss for iss in issues if iss.severity == "error"]
        warnings = [iss for iss in issues if iss.severity == "warning"]

        valid_targets = [
            t for t in pre_targets if t in {"analysis", "risk", "savings"}
        ]

        if errors:
            return CriticOutput(
                status="needs_revision",
                needs_user_review=True,
                issues=issues,
                revision_targets=valid_targets,
                summary_tr=(
                    f"{len(errors)} adet doğruluk veya politika uyuşmazlığı tespit edildi; "
                    "ilgili ajan çıktılarının revizyonu gerekiyor."
                ),
            )

        if warnings:
            return CriticOutput(
                status="approved",
                needs_user_review=True,
                issues=issues,
                revision_targets=[],
                summary_tr=(
                    f"Analiz onaylandı; ancak kullanıcı incelemesi önerilen {len(warnings)} "
                    "adet uyarı notu bulunmaktadır."
                ),
            )

        return CriticOutput(
            status="approved",
            needs_user_review=False,
            issues=[],
            revision_targets=[],
            summary_tr=(
                "Tüm çıktılar Finance Engine metrikleri, kategori kuralları ve "
                "güvenlik/tavsiye sınırlarıyla tutarlıdır."
            ),
        )

    # ------------------------------------------------------------------
    # Agent 7: Report Narrative
    # ------------------------------------------------------------------
    def _handle_report(self, payload: dict[str, Any]) -> ReportNarrative:
        metrics: dict[str, Any] = dict(payload.get("metrics") or {})
        currency = str(metrics.get("currency", "TRY"))
        total_income = int(metrics.get("total_income_minor", 0) or 0)
        total_outflow = int(metrics.get("total_outflow_minor", 0) or 0)
        net_cashflow = int(metrics.get("net_cashflow_minor", 0) or 0)
        savings_rate = _to_decimal(metrics.get("savings_rate"))
        debt_burden = _to_decimal(metrics.get("debt_burden_ratio"))
        has_prev = bool(metrics.get("has_previous_period", False))

        insights: list[dict[str, Any]] = list(payload.get("insights") or [])
        risks: list[dict[str, Any]] = list(payload.get("risks") or [])
        recommendations: list[dict[str, Any]] = list(payload.get("recommendations") or [])

        summary = (
            f"Bu dönemde toplam geliriniz {format_minor_tr(total_income, currency)}, "
            f"toplam nakit çıkışınız {format_minor_tr(total_outflow, currency)} ve "
            f"net nakit akışınız {format_minor_tr(net_cashflow, currency)} olarak hesaplanmıştır. "
            f"Tasarruf oranınız {_format_pct_tr(savings_rate)}, borç ödeme yükünüz "
            f"{_format_pct_tr(debt_burden)} düzeyindedir."
        )

        highlights: list[str] = []
        for ins in insights[:3]:
            obs = str(ins.get("observation_tr", "")).strip()
            if obs:
                highlights.append(obs)
        for rk in risks[:2]:
            title = str(rk.get("title_tr", "")).strip()
            ev = str(rk.get("evidence_tr", "")).strip()
            if title and ev:
                highlights.append(f"Dikkat ({title}): {ev}")

        if not highlights:
            highlights.append(
                "Gelir ve gider kayıtlarınız deterministik finans motoru ile doğrulandı."
            )

        next_steps: list[str] = []
        for rec in recommendations[:3]:
            title = str(rec.get("title_tr", "")).strip()
            action = str(rec.get("action_tr", "")).strip()
            if title and action:
                next_steps.append(f"{title}: {action}")
        if not next_steps:
            next_steps.append(
                "Dönem içi harcamalarınızı düzenli kaydederek bir sonraki dönem "
                "karşılaştırmasını etkinleştirin."
            )

        scope_parts: list[str] = []
        if not has_prev:
            scope_parts.append(
                "Önceki dönem verisi bulunmadığı için trend karşılaştırması yapılmamıştır."
            )
        excluded_ids = list(metrics.get("excluded_item_ids") or [])
        if excluded_ids:
            scope_parts.append(
                f"Farklı para birimindeki {len(excluded_ids)} kalem ana toplamlara "
                "dahil edilmemiştir."
            )

        return ReportNarrative(
            executive_summary=summary,
            highlights=highlights,
            next_steps=next_steps,
            data_scope_note_tr=" ".join(scope_parts),
            disclaimer=DISCLAIMER_TR,
        )

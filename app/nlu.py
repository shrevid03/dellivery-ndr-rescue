"""Reads one customer message with rules, in English, Hinglish, Hindi and Tamil.

Rules go first because they are free, instant, testable, and nothing leaves our server.
A model is only asked about messages these rules cannot place (see llm.py).
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import concepts
from .spelling import repair

DEV, TAM = "\u0900-\u097F", "\u0B80-\u0BFF"
WORD = rf"\w{DEV}{TAM}"


def rx(*alts: str, end=True) -> re.Pattern:
    """Whole-word match that also works for Indic scripts, where \\b does not."""
    tail = rf"(?![{WORD}])" if end else ""
    # In Python \\w leaves out Indic vowel signs, so "\\w*" is widened to cover them.
    body = "|".join(alts).replace("\\w*", f"[{WORD}]*")
    return re.compile(rf"(?<![{WORD}])(?:{body}){tail}", re.I)


def norm(text: str) -> str:
    """Lower case, plain digits, straight quotes, no nukta dots."""
    text = unicodedata.normalize("NFKC", text or "")
    text = unicodedata.normalize("NFD", text).replace("\u093c", "")
    text = unicodedata.normalize("NFC", text)
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"[ \t]+", " ", text).strip().lower()


def plain(text: str) -> str:
    """Same clean-up as norm() but keeps case and spelling, for addresses."""
    text = unicodedata.normalize("NFC", text or "")
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)
    return re.sub(r"[ \t]+", " ", text).strip()


# ---------------------------------------------------------------- language

HINGLISH = rx("hai", "hain", "nahi+n?", "nhi", "kal", "parso+n?", "haa?n", "chahiye", "ghar", "subah?", "sha+m",
              "dopa?ha?r", "dopeher", "theek", "thik", "karo", "kardo", "kar", "karna", "bhej\\w*", "kya", "kyu+n?",
              "kaun\\w*", "bhaiya", "aaj", "galat", "sahi", "mera", "meri", "mujhe", "muje", "aap", "ke", "ki", "ka",
              "ko", "mein", "hoon", "hu", "tha", "thi", "lunga", "lungi", "wapa?s", "mat", "abhi", "baad", "pata",
              "kitn[aei]", "kab", "bhi", "raha", "rahi", "bekaa?r", "kisne", "kahan", "aana", "aao", "aa", "jao",
              "tum", "yaar", "se", "baat", "kisi", "koi", "bhai", "dena", "lena", "diya", "diye", "kiya", "liya", "wala", "jaldi", "milega", "ab", "karao", "karwao", "dijiye", "kijiye", "paise", "zaru+ra?t", "insaan", "band", "nahin", "rakho", "dunga", "dungi", "gaya", "chuka", "raat", "wo", "woh", "yeh", "isko", "hata", "accha", "acha", "batao", "bolo", "baje", "paas", "do", "toh", "hum", "ji", "karke")
ENGLISH = rx("i", "the", "is", "it", "please", "want", "my", "you", "your", "deliver\\w*", "can", "was", "not", "will",
             "what", "to", "me", "tomorrow", "today", "evening", "morning", "afternoon", "after", "this", "that",
             "have", "did", "don't", "didn't", "never", "ordered", "send", "come", "day", "are", "for", "on", "in",
             "at", "address", "wrong", "cancel", "yes", "works", "near", "how", "when", "who", "which", "give")
TANGLISH = rx("naa?lai\\w*", "nalaik+u", "maalai", "kaalai", "venum", "vendam", "vendaam", "illa", "illai", "seri",
              "aama", "aamaa", "enna", "epd[iy]", "eppo", "pannunga", "panna", "anuppunga", "anupunga", "vaanga",
              "vanga", "inga", "mugavari", "mathiyam", "madhiyam", "inn?a?iku", "naan", "ennoda", "thappu", "nalaik?u", "kaalaila", "maalaila", "saa?ya[ng]+a+lam", "venam", "enakk?u", "\\w+(?:unga|eenga|inga)", "panren", "panna\\w*", "irukk?\\w*", "aam", "ama", "thiruppi", "inimel", "veetla", "podhum", "thevai\\w*", "kovil", "ponga", "vandh\\w*")


def detect_language(text: str) -> str | None:
    """Returns None when the message says too little, such as 'ok', 'STOP' or a pincode."""
    t = norm(text)
    if len(re.findall(f"[{TAM}]", t)) >= 2:
        return "ta"
    if len(re.findall(f"[{DEV}]", t)) >= 2:
        return "hi"
    tang, hing, eng = (len(p.findall(t)) for p in (TANGLISH, HINGLISH, ENGLISH))
    if tang and tang >= hing:
        return "ta"
    if hing and (hing >= 2 or eng <= hing):
        return None if re.fullmatch(r"\W*(ji|do|ka)\W*", t) else "hinglish"
    return "en" if eng >= 2 else None


ASK_LANG = [
    ("en", re.compile(r"\b(in|speak|reply|write)\s+(in\s+)?english\b|\benglish (please|pls|mein|me)\b|\benglish la\b")),
    ("ta", re.compile(r"\b(in|speak|reply)\s+(in\s+)?tamil\b|\btamil(la| la| please| pls| mein)\b|தமிழில்")),
    ("hi", re.compile(r"\b(in|speak|reply)\s+(in\s+)?hindi\b|\bhindi (please|pls|mein|me|main)\b|हिंदी में|हिन्दी में")),
]


# ---------------------------------------------------------------- days and slots

DAY_WORDS = [  # longest first, matched text is blanked so "tomorrow" is not read again
    (2, rx("(?:the )?day after (?:tomor+ow|tmr\\w*|tom)", "day after", "overmorrow", "parso+n?", "परसों", "परसो",
           "naa?lai(?:k+u)?\\s*marunaa?l\\w*", "naa?lann?i\\w*")),
    (2, re.compile(r"நாளை\s*மறு\s*நாள்?\w*|நாளை\s*மறுதினம்|நாளன்னை\w*|மறுநாள்")),
    (3, rx("nar?so+n?", "नरसों", "नरसो", "तरसों", "tarso+n?")),
    (1, rx("tomor+ow", "tommor+ow", "tmr\\w*", "tmrw", "2moro\\w*", "2morrow", "kal", "कल", "naa?lai(?:k+u)?", "naa?laik+i", "टुमारो", "टुमॉरो", "next day", "agle din", "अगले दिन")),
    (1, re.compile(rf"(?<![{TAM}])நாளை")),
    (0, rx("today", "tonight", "aaj", "आज", "inn?a?ik+u", "indru", "aaj hi", "टुडे")),
    (0, re.compile(rf"(?<![{TAM}])(?:இன்று|இன்றைக்கு|இன்னைக்கு|இன்றே)")),
]
# "Mangal", "budh" and "jumma" are also names. They mean a day alone, or with "ko", "subah" or the like after them.
_THEN = "\\s+(?:ko|tak|ke din|subah?|sha+m|dopa?ha?r|raat|morning|evening|afternoon|को|तक|के दिन|सुबह|शाम|दोपहर|रात)"


def _day(name: str) -> str:
    return rf"{name}(?={_THEN})|(?<!\S\s){name}(?=\W*$)"


WEEKDAYS = [  # Hindi names end in -war, -waar, -var, -vaar or -bar when typed in English letters
    rx("mon(?:day)?", "som[vwb]a+r", "सोमवार", "मन?्?डे", "मंडे", "th?ing[ae][tlk]\\w*", "திங்கள்?\\w*", "திங்கட்\\w*", "ம[னண]்டே"),
    rx("tue(?:s|sday)?", "mangal[vwb]a+r", _day("mangal"), "मंगलवार", _day("मंगल"), "ट्यू[सज]्?डे", "செவ்வாய்\\w*", "(?:s|ch)evva+i(?:k\\w*)?", "டியூஸ்டே"),
    rx("wed(?:nesday)?", "bud(?:dh|h)?[vwb]a+r", _day("budh"), "बुधवार", _day("बुध"), "वेडने?सडे", "வெட்னஸ்டே", "புதன்\\w*", "[bp]udhan(?:k\\w*)?"),
    rx("thu(?:r|rs|rsday)?", "gur[ou]*[vwb]a+r", "br[iu]?h?aspat[iy]?[vwb]a+r", "ve+r[vw]a+r", "गुर[ुू]वार", "बृहस्पतिवार", "वीरवार", "थर्सडे", "வியாழ\\w*", "தர்ஸ்டே", "vi?ya+(?:zh|z|l)a[kn]\\w*"),
    rx("fri(?:day)?", "sh?uk+(?:ra|ar|r)[vwb]a+r", _day("jumm?[ae]h?"), "शुक्रवार", _day("जुम्?मे"), "फ्रा[इई]डे", "வெள்ளி\\w*", "(?:ஃப்|ப்|பி)ரைடே", "velli(?:k\\w*)?"),
    rx("sat(?:urday)?", "sh?ani[vwb]a+r", "shanichar", "शनिवार", "शनिचर", "स[ैे]टरडे", "சனி\\w*", "சாட்டர்டே", "sani(?:k\\w*)?"),
    rx("sun(?:day)?", "[ie]t[vwb]a+r", "ra[bv]i[vwb]a+r", "रविवार", "इतवार", "स(?:ं|न्)डे", "ஞாயி\\w*", "ச[னண]்டே", "(?:g?ny|nj|gn)a+yi?r+u(?:k\\w*)?"),
]
# Areas and markets named after a day, such as Somwar Peth in Pune. These are places, not days.
DAY_PLACE = re.compile(r"\s*(?:(?:peth?|road|rd|marg|street|gali|lane|chowk|market|ba[zj]+a+r|haat|nagar|colony|vihar|layout|circle|mandir|temple|"
                       r"masjid|church|puri|wad[ai]|वाडा|enclave|society|apartments?)\b|पेठ|रोड|मार्ग|गली|चौक|मार्केट|बाजार|नगर|कॉलोनी|मंदिर|मस्जिद|हाट)", re.I)
MONTHS = {m: i for i, names in enumerate([
    "jan january जनवरी ஜனவரி", "feb february फरवरी பிப்ரவரி", "mar march मार्च மார்ச்", "apr april अप्रैल ஏப்ரல்",
    "may मई மே", "jun june जून ஜூன்", "jul july जुलाई ஜூலை", "aug august अगस्त ஆகஸ்ட்",
    "sep sept september सितंबर செப்டம்பர்", "oct october अक्टूबर அக்டோபர்",
    "nov november नवंबर நவம்பர்", "dec december दिसंबर டிசம்பர்"], 1) for m in names.split()}
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_DM = re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?({_MONTH})(?![{WORD}])")
DATE_MD = re.compile(rf"(?<![{WORD}])({_MONTH})\s*(\d{{1,2}})(?:st|nd|rd|th)?(?!\d)")
DATE_NUM = re.compile(r"(?<![\d/-])(\d{1,2})[/-](\d{1,2})(?:[/-](?:20)?\d\d)?(?![\d/-])")
DATE_ORD = re.compile(r"(?<!\d)(\d{1,2})(?:(?:st|nd|rd|th)(?![\w])(?!\s*(?:cross|main|floor|stage|block|street|lane|"
                      r"road|phase|avenue|sector|a cross|b cross))|\s*(?:tarikh|tareekh|तारीख|தேதி|thethi))")
NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4,
             "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "ஒரு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "நான்கு": 4,
             "rendu": 2, "moonu": 3}
_NUMW = "|".join(sorted(NUM_WORDS, key=len, reverse=True))
IN_DAYS = re.compile(rf"(?:(?:in|after)\s+(\d{{1,2}}|{_NUMW})\s+days?)|(?:(\d{{1,2}}|{_NUMW})\s+(?:days?\s+(?:later|after|baad)"
                     rf"|din\s+(?:baad|ke baad|bad)|दिन\s+(?:बाद|के बाद)|நாள்?\s*கழித்து|நாட்கள்\s*கழித்து|naal\s*kazhi\w*))")
FAR = rx("next week", "next month", "agle ha+fte", "agle mahine", "अगले हफ्ते", "अगले सप्ताह", "अगले महीने",
         "a week later", "after a week", "1 week", "one week", "ek ha+fte\\w*", "एक हफ्ते", "अगला हफ्ता",
         "aduth?a va+ram") 
FAR_TA = re.compile(r"அடுத்த\s*(?:வாரம்|மாதம்)|ஒரு\s*வாரம்")

SLOTS = [
    ("afternoon", rx("after\\s?noon", "(?<!before )noon", "midday", "dopa?ha?r\\w*", "dopeher", "(?:after|post) (?:lunch|noon)", "lunch (?:ke|k) baa?d", "लंच के बाद", "second half", "lunch ?time", "दोपहर", "आफ्टरनून", "madhiyam",
                     "mathiyam", "mathiam")),
    ("afternoon", re.compile(r"மதிய\w*|பிற்பகல்\w*|மத்தியான\w*")),
    ("evening", rx("evening", "eve", "night", "tonight", "sha+m", "sham", "ra+t", "शाम", "रात", "maalai\\w*", "malai", "iravu", "nai?ght", "saa?ya[ng]+a+lam", "(?:after|post) (?:my )?work", "after (?:my )?(?:office|school|college)(?: hours| time)?",
                   "(?:office|kaam|duty|work|college|school) (?:ke|k|se aane ke|khatam hone ke) baa?d", "ऑफिस (?:के|से आने के) बाद", "काम के बाद", "office mudin\\w*", "इवनिंग")),
    ("evening", re.compile(r"மாலை|(?:ஆபீஸ்|ஆஃபீஸ்|அலுவலகம்|வேலை)\s*முடி\w*|சாயங்கால\w*|இரவு|சாயந்திர\w*")),
    ("morning", rx("morning", "mrng", "morn", "suba+h?", "sawer\\w*", "सुबह", "सवेरे", "kaalai\\w*", "kalai\\w*", "early", "before (?:noon|lunch)", "lunch se pe?hle", "first half", "forenoon", "मॉर्निंग", "लंच से पहले")),
    ("morning", re.compile(r"காலை|முற்பகல்")),
]
GREETING = re.compile(r"\b(?:very )?good\s*(?:morning|afternoon|evening|night)\b|\bsuprabhat\b|शुभ\s*\S+|காலை வணக்கம்|மாலை வணக்கம்")
ANY_SLOT = rx("any\\s?time", "any slot", "whenever", "kabhi bhi", "kabhi v", "कभी भी", "whole day", "all day", "din bhar",
              "poora din", "पूरा दिन", "eppo venumnaalum", "eppo vena\\w*", "jab (?:bhi )?(?:chaho|marzi|mann?)", "कोई भी टाइम", "koi bhi time")
ANY_TA = re.compile(r"எப்போது\s*வேண்டுமானாலும்|எப்ப\s*வேணா\w*|எந்த\s*நேரமும்")
ASAP = rx("asap", "as soon as possible", "jaldi", "immediately", "urgent\\w*", "जल्दी", "तुरंत", "earliest", "seekiram", "udane")
NOW = rx("right now", "now", "abhi", "अभी", "soon", "ippo")  # only about delivery next to a word like "send"
ASAP_TA = re.compile(r"சீக்கிரம்|உடனே|உடனடியாக")
TIME = re.compile(
    r"(?<![\d/])(\d{1,2})(?:[:.](\d\d))?\s*(a\.?m\.?|p\.?m\.?|baje|bje|बजे|மணி\w*|mani|o'?\s?clock)(?![a-z])"
    r"|(?:after|before|around|by|post|till|until|between|from|at)\s+(\d{1,2})(?:[:.](\d\d))?(?!\s*(?:days?|din|\d|/|-?(?:st|nd|rd|th)))")

NOT_AFTER = r"\s*(?:ko\s+|को\s+|को|ku\s+)?(?:nahi+n?|nhi|mat|na\b|not|नहीं|मत|वேண்டாம்|வேண்டாம்|vendam|illa)"
NOT_BEFORE = r"(?:\bnot|\bno|\bexcept|\bcan't do|\bcannot do)\s+(?:on\s+|in\s+the\s+)?$"
AWAY = re.compile(
    r"won't be|will not be|not (?:be )?(?:at )?(?:home|available|there|here|free|possible)|not going to be|can't (?:take|receive|do|collect)|"
    r"cannot (?:take|receive|do)|unavailable|\bbusy\b|out of (?:town|station)|travell?ing|\bbahar\b|"
    r"ghar (?:pe|par|mein|me) nahi|nahi (?:hoon|hu|rahunga|rahungi|hunga|hoonga|milunga|ho paunga|ho payega)|"
    r"(?:घर|यहाँ|यहां) (?:पर|में|पे)? ?नहीं|नहीं (?:हूँ|हूं|रहूँगा|रहूंगा|रहूँगी|रहूंगी|मिलूंगा)|बाहर|"
    r"இருக்க மாட்ட\w*|இல்லை|வெளியூர்\w*|ஊரில் இல்லை|irukka maat\w*")
PAST = rx("tha", "thi", "था", "थी", "थे", "aaya", "आया", "aye", "gaya", "गया", "was", "were", "came", "had", "didn't",
          "missed", "called")
SEND = re.compile(r"bhej|deliver|aa ?ja|aao|aana|la+o\b|le aa|de do|de dena|chahiye|send|come|bring|theek|thik|ok\b|works|"
                  r"भेज|आ जा|आना|आइए|आओ|ला दो|दे दो|दे देना|डिलीवर|चाहिए|ठीक|வாருங்க|அனுப்ப|கொண்டு|வாங்க|வரலாம்|வேண்டும்|சரி|"
                  r"anupp|vaanga|kudunga|please|pls|give")
CLAUSE = re.compile(r"[,.;!?।\n]+|\b(?:but|lekin|magar|par|so|and|aur|because|kyunki)\b|(?:लेकिन|मगर|पर(?=\s)|और)(?![\u0900-\u097F])|ஆனால்")


def _hour_slot(hour: int, suffix: str) -> str | None:
    s = suffix.replace(".", "")
    if s == "pm" and hour < 12:
        hour += 12
    elif s == "am" and hour == 12:
        hour = 0
    elif s != "am" and 1 <= hour <= 8:  # "5 baje" and "after 6" mean the evening for a delivery
        hour += 12
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 16:
        return "afternoon"
    return "evening" if 16 <= hour <= 23 else None


@dataclass
class When:
    day: date | None = None
    slot: str | None = None
    any_slot: bool = False
    asap: bool = False
    far: bool = False
    past: bool = False


def parse_when(t: str, today: date, address=False) -> When:
    t = GREETING.sub(" ", t)
    out = When(asap=bool(ASAP.search(t) or ASAP_TA.search(t) or (NOW.search(t) and re.search(r"bhej|deliver|send|bring|le aa|भेज|ला दो|anupp", t))), any_slot=bool(ANY_SLOT.search(t) or ANY_TA.search(t)))
    out.far = bool(FAR.search(t) or FAR_TA.search(t))
    days: list[tuple[int, date]] = []
    slots: list[tuple[int, str]] = []
    pos = 0
    pieces = [p for p in CLAUSE.split(t)]
    for piece in pieces:
        work = piece
        found: list[tuple[int, int, date]] = []

        def take(m, value):
            nonlocal work
            found.append((m.start(), m.end(), value))
            work = work[:m.start()] + " " * (m.end() - m.start()) + work[m.end():]

        for m in list(IN_DAYS.finditer(work)):
            raw = m.group(1) or m.group(2)
            take(m, today + timedelta(days=NUM_WORDS.get(raw) or int(raw)))
        for offset, pat in DAY_WORDS:
            for m in list(pat.finditer(work)):
                take(m, today + timedelta(days=offset))
        for m in list(DATE_DM.finditer(work)):
            _calendar(take, m, int(m.group(1)), MONTHS[m.group(2)], today)
        for m in list(DATE_MD.finditer(work)):
            _calendar(take, m, int(m.group(2)), MONTHS[m.group(1)], today)
        if not address:
            for m in list(DATE_NUM.finditer(work)):
                _calendar(take, m, int(m.group(1)), int(m.group(2)), today)
            for m in list(DATE_ORD.finditer(work)):
                _calendar(take, m, int(m.group(1)), None, today)
        for wd, pat in enumerate(WEEKDAYS):
            for m in list(pat.finditer(work)):
                if not DAY_PLACE.match(work, m.end()):
                    take(m, today + timedelta(days=(wd - today.weekday()) % 7))

        away = bool(AWAY.search(piece)) and not SEND.search(piece)
        for start, end, value in sorted(found):
            after, before = piece[end:], piece[:start]
            if away or re.match(NOT_AFTER, after) or re.search(NOT_BEFORE, before):
                continue
            past = PAST.search(after) or (value == today and re.search(r"\b(?:was|were|missed|didn't)\b", before))
            if past and not SEND.search(after):
                continue
            days.append((pos + start, value))
        named = [(m.start(), m.end(), slot) for slot, pat in SLOTS for m in pat.finditer(piece)]
        for start, end, slot in sorted(named):
            if away or re.match(NOT_AFTER, piece[end:]) or re.search(NOT_BEFORE, piece[:start]):
                continue
            if PAST.search(piece[end:]) and not SEND.search(piece[end:]):
                continue
            slots.append((pos + start, slot))
        if not named and not address and not away:
            for m in TIME.finditer(piece):
                hour = int(m.group(1) or m.group(4))
                if hour > 23:
                    continue
                slot = _hour_slot(hour, m.group(3) or "")
                if m.group(4) and piece[m.start():].startswith("before") and hour == 12:
                    slot = "morning"
                if slot:
                    slots.append((pos + m.start(), slot))
        pos += len(piece) + 1
    either = bool(re.search(r"\bor\b|\bya\b|या|அல்லது", t))
    if days:
        out.day = days[0][1] if either else days[-1][1]
        out.past = out.day < today
        out.far = False
    if slots:
        out.slot = slots[0][1] if either else slots[-1][1]
    return out


def _calendar(take, m, day: int, month: int | None, today: date) -> None:
    year, mon = today.year, month or today.month
    try:
        value = date(year, mon, day)
        if month is None and value < today:
            value = date(year + (mon == 12), mon % 12 + 1, day)
        elif month and (today - value).days > 180:
            value = date(year + 1, mon, day)
    except ValueError:
        return
    take(m, value)


# ---------------------------------------------------------------- addresses

PIN_WORD = r"(?:pin\s*-?\s*code|pin|zip(?:\s*code)?|postal\s*code|पिन\s*कोड|पिनकोड|पिन|பின்\s*கோடு?|பின்கோட்\w*|பின்)"
PIN_NEAR = re.compile(rf"{PIN_WORD}\s*(?:is|no\.?|number|hai|है|:|-|=|\s)*\s*(\d[\d ]{{1,8}}\d)", re.I)
PIN_BARE = re.compile(r"(?<![\d/-])(\d{3}\s\d{3}|\d{5,7})(?![\d/-])")
VALID_PIN = re.compile(r"[1-9]\d{5}")
MONEY = re.compile(r"(?:rs\.?|₹|inr|rupees)\s*\d[\d,]*|\d[\d,]*\s*(?:rs\b|rupees|rupaye|/-)", re.I)
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?([6-9]\d(?:[\s-]?\d){8})(?!\d)")

HOUSE = rx("flat", "house", "h\\.?\\s?no\\.?", "plot", "door", "block", "floor", "apart?ments?", "apts?", "building",
           "bldg", "tower", "lane", "street", "st", "road", "rd", "nagar", "colony", "sector", "cross", "layout", "phase",
           "extension", "extn", "gali", "galli", "mohalla", "society", "villa", "residency", "enclave", "marg", "chowk",
           "vihar", "puram", "heights", "main", "stage", "makan", "ward", "village", "post", "bazaa?r", "salai", "theru",
           "room", "shop", "मकान", "गली", "नगर", "कॉलोनी", "रोड", "सड़क", "सेक्टर", "फ्लैट", "मोहल्ला", "प्लॉट", "मार्ग")
HOUSE_TA = re.compile(r"தெரு|சாலை|நகர்|வீட்டு எண்|பிளாட்|மாடி|அபார்ட்மெண்ட்")
LAST_AREA = re.compile(r"(?i)^(.*\b(?:nagar|colony|road|street|lane|sector \w+|extension|layout|apartments?|society|"
                       r"enclave|vihar|marg|cross|phase \w+|block \w+|stage|floor))\s+(.+)$")
LM_PRE = re.compile(r"(?i)(?:^|\s)(near\s*by|near to|near|landmark(?:\s*(?:is|:|-|hai))*|opposite(?:\s+to)?|opp\.?(?:\s+to)?|"
                    r"behind|beside|next to|in front of|close to|adjacent to|लैंडमार्क|லேண்ட்மார்க்)\s*[:\-]?\s+(.+)$")
LM_POST = re.compile(
    rf"(?i)^(.+?)\s+(?:(?:ke|k|kay)\s+(pa+s|sa+mne|pe+che|bagal|nazdee?k|najdee?k)(?:\s+(?:mein|me|hai|wala|wali))*"
    rf"|के\s+(पास|सामने|पीछे|नज़दीक|नजदीक|बगल)(?:\s+(?:में|है))*"
    rf"|(அருகில்|பக்கத்தில்|அருகே|எதிரில்|எதிரே|பின்னால்|பின்புறம்|pakkathula|ethirla))(?![{WORD}]).*$")
BARE_YES = re.compile(r"\W*(?:yes|yeah|yep|ya|ok|haa?n?|ji|haanji|aama?|aamaa|हाँ|हां|हा|जी|ஆம்|ஆமா|ஆமாம்)(?:[\s,]+(?:ji|haan|there is(?: one)?|hai|irukku|जी|हाँ|हां|है|உள்ளது|இருக்கு|இருக்கிறது))*\W*$")
NO_LANDMARK = re.compile(r"no (?:landmark|such)|landmark (?:nahi|nhi|नहीं|illa)|koi landmark nahi|कोई लैंडमार्क नहीं|nothing nearby|"
                         r"லேண்ட்மார்க் இல்லை|don't know|pata nahi|पता नहीं|தெரியாது|^\W*(?:no|none|nahi|nope|नहीं|इல்லை|இல்லை|illa|na)\W*$")
ADDR_TALK = re.compile(r"(?i)address|\baddr\b|\bpata\b|पता|एड्रेस|முகவரி|mugavari|house no|ghar ka number|मकान नंबर|landmark|"
                       r"pin\s?code|पिनकोड|பின்கோடு|missing")
ADDR_OK = re.compile(
    r"(?:address|pata|addr) (?:is |bilkul |toh? |ekdum |to )*(?:correct|right|same|fine|ok|sahi|theek|thik|wahi|proper)|"
    r"same address|(?:nothing|not) wrong with (?:the |my )?address|(?:correct|sahi) address (?:hai|is there|already)|"
    r"(?:पता|एड्रेस) (?:बिल्कुल |तो )*(?:सही|ठीक|वही)|வिलासம்|முகவரி (?:சரி|அதே)|அதே முகவரி|address same")
ADDR_BAD = re.compile(r"(?:address|addr|pata) (?:\w+ ){0,2}(?:wrong|incorrect|galat|incomplete|adhura|change)|(?:wrong|galat|change|update|"
                      r"different|new|naya) (?:my |the |delivery )*(?:address|pata)|पता (?:\S+ )?(?:गलत|अधूरा|बदल)|एड्रेस (?:गलत|बदल)|"
                      r"முகவரி (?:தவறு|மாற்ற|தப்பு)|not (?:my|the correct) address|(?:to|at) (?:my|the) office|office (?:pe|par|mein|me) (?:bhej|deliver|de)|ऑफिस (?:पर|में) (?:भेज|दे)|ஆபீஸு?க்கு (?:அனுப்ப|கொண்டு)|address (?:badal|change)")
LEAD = [re.compile(p, re.I) for p in (
    r"^(?:hi|hello|hey|sorry|no|yes|ok|okay|haan|ha|nahi|ji|namaste|please|pls|actually|sir|madam|bhaiya|माफ़? ?कीजिए|नमस्ते|हाँ|जी|மன்னிக்கவும்|வணக்கம்)[\s,.!]+",
    r"^(?:the |my |mera |your |delivery )*(?:address|addr|pata)\s+(?:is |was |hai |given is )*(?:wrong|incorrect|incomplete|galat|adhura|not correct|not right)(?:\s+(?:hai|tha|diya|given))*[\s.,!:;-]*",
    r"^(?:it(?:'s| is)|(?:the |my |mera |your )*(?:correct|new|full|right|sahi|naya|poora|pura|actual|complete|updated|delivery)?\s*(?:address|addr|pata))(?:\s+(?:is|hai|should be|ye hai|yeh hai))*\s*[:\-,]?\s+",
    r"^(?:it should be|should be|its)\s+",
    r"^(?:house|flat|door)\s*(?:no|number)\.?\s*(?:is|was)?\s*missing[\s.,!]*",
    r"^ghar ka number missing (?:tha|hai)[\s.,!]*",
    r"^(?:please |pls |kindly )?(?:update|change|deliver|send|use)\s+(?:it |the address |my address |address )?(?:to|at|as)\s*:?\s+",
    r"^(?:i|we)(?:'m| am| are)?\s+(?:live|stay|living|staying)\s+(?:at|in)\s+",
    r"^(?:मेरा |घर का |डिलीवरी का )*(?:पता|एड्रेस)\s+(?:गलत|ग़लत|अधूरा)(?:\s+(?:है|था|दिया))*[\s।.,!:]*",
    r"^(?:सही|नया|पूरा|मेरा|मेरे घर का)\s+(?:सही |नया |पूरा )?(?:पता|एड्रेस)(?:\s+(?:है|यह है|ये है))*[\s:।,\-]*",
    r"^मकान नंबर (?:नहीं था|छूट गया|गायब था|missing था)[\s।.,!]*",
    r"^(?:என் |எனது |என்னுடைய )?முகவரி\s+(?:தவறு|தவறானது|தப்பு|தவறாக உள்ளது|முழுமையாக இல்லை)[\s.,!:]*",
    r"^(?:சரியான|புதிய|முழு|என்|எனது)\s+(?:சரியான |புதிய |முழு )?முகவரி[\s:.,\-]*",
)]
COURTESY = re.compile(r"(?i)[\s,.]*\b(?:please|pls|plz|thanks|thank you|thx|hai|ji|bhaiya|okay|ok)\b[\s.!]*$|\s*(?:है|जी|धन्यवाद|நன்றி)[\s।.!]*$")


@dataclass
class Address:
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None       # six digits, format is fine
    bad_pincode: str | None = None   # a number that cannot be a pincode
    house_only: bool = False         # "house number is 14": goes in front of the old address
    no_landmark: bool = False
    city: str | None = None

    def __bool__(self) -> bool:
        return bool(self.line1 or self.landmark or self.pincode or self.bad_pincode or self.no_landmark)


CITIES = {"mumbai": "Mumbai", "bombay": "Mumbai", "मुंबई": "Mumbai", "मुम्बई": "Mumbai", "delhi": "Delhi", "new delhi": "Delhi", "दिल्ली": "Delhi",
          "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "chennai": "Chennai", "madras": "Chennai", "சென்னை": "Chennai",
          "coimbatore": "Coimbatore", "kovai": "Coimbatore", "கோயம்புத்தூர்": "Coimbatore", "கோவை": "Coimbatore", "hyderabad": "Hyderabad",
          "jaipur": "Jaipur", "जयपुर": "Jaipur", "lucknow": "Lucknow", "लखनऊ": "Lucknow", "patna": "Patna", "पटना": "Patna", "pune": "Pune", "पुणे": "Pune"}
PIN_CITY = {"110": "Delhi", "400": "Mumbai", "560": "Bengaluru", "600": "Chennai", "641": "Coimbatore", "500": "Hyderabad",
            "302": "Jaipur", "226": "Lucknow", "800": "Patna", "411": "Pune"}


HOUSE_ONLY = re.compile(r"(?i)^\W*(?:my |mera |correct |the )*(?:house|flat|door|plot|h\.?\s?no|makan|ghar)\.?\s*(?:ka |no\.?|number|num|#)*\s*(?:is|hai|:|-)*\s*"
                        r"([a-z]?[\s-]?\d[\w/-]*)\W*(?:hai)?\W*$|^\W*(?:मकान|घर|फ्लैट)\s*(?:का )?(?:नंबर|नं)?\s*(?:है)?\s*([\w/-]*\d[\w/-]*)\W*(?:है)?\W*$|"
                        r"^\W*(?:வீட்டு?|கதவு|பிளாட்|வீடு)\s*(?:எண்|நம்பர்|நெ)?\.?\s*:?\s*([\w/-]*\d[\w/-]*)\W*$|"
                        r"^(?=.*\b(?:house|flat|door|number|no|ghar|makan)\b)[^\d]*(?:\bis|\bits|\bit's|:|number|no\.?)\s*([a-z]?-?\d[\w/-]{0,5})\s*,?\s*(?:and )?(?:not|nahi)\s+[a-z]?-?\d[\w/-]*\W*$")


def parse_address(raw: str, expect: str | None = None) -> Address | None:
    """expect is the field we just asked for: line1, landmark or pincode."""
    text = plain(raw)
    low = norm(raw)
    out = Address()
    text = PHONE.sub(" ", text)
    no_money = MONEY.sub(" ", text)

    near = [m for m in PIN_NEAR.finditer(no_money)]
    bare = [m for m in PIN_BARE.finditer(no_money)]
    hits = near or bare
    if not hits and expect == "pincode":
        hits = list(re.finditer(r"(?<!\d)(\d[\d ]{1,8}\d)(?!\d)", no_money))
    if hits:
        digits = re.sub(r"\D", "", hits[-1].group(1))
        if VALID_PIN.fullmatch(digits):
            out.pincode = digits
        else:
            out.bad_pincode = digits
        for m in reversed(near + ([] if near else hits)):
            no_money = no_money[:m.start()] + " , " + no_money[m.end():]
    text = no_money

    if expect == "landmark" and BARE_YES.match(low):  # "Is there a landmark?" "Yes." names none
        return None
    if expect == "landmark" and NO_LANDMARK.search(low):
        out.no_landmark = True
        return out

    m = HOUSE_ONLY.match(text.strip(" ,."))
    if m and expect != "landmark":
        out.line1, out.house_only = next(g for g in m.groups() if g).strip(), True
        return out
    if expect == "line1" and re.fullmatch(r"\W*[A-Za-z]?[\s-]?\d[\w/-]*\W*", text):
        out.line1, out.house_only = text.strip(" ,.#"), True
        return out

    looks_like = bool(HOUSE.search(low) or HOUSE_TA.search(low)) and bool(re.search(r"\d", text))
    has_landmark = bool(LM_PRE.search(text) or LM_POST.search(text))
    if not (looks_like or has_landmark or (hits and "," in text) or expect in ("line1", "landmark")
            or (hits and ADDR_TALK.search(low))):
        return out if out else None

    # Drop an opening sentence that only says the old address was wrong.
    while True:
        parts = re.split(r"(?<=[^\d\s]{2})[.।!?]\s+", text, maxsplit=1)
        if len(parts) == 2 and not re.search(r"[\d,]", parts[0]) and re.search(r"\d", parts[1]) and not (
                LM_PRE.search(parts[0]) or LM_POST.match(parts[0])):
            text = parts[1]
        else:
            break
    changed = True
    while changed:
        changed = False
        text = text.strip(" ,.;:-–\n")
        for pat in LEAD:
            new = pat.sub("", text, count=1)
            if new != text:
                text, changed = new, True

    line: list[str] = []
    for seg in re.split(r"\s*[,\n;।]+\s*|(?<=[^\d\s.]{3})\.\s+", text):
        seg = seg.strip(" .-–:")
        for _ in range(3):
            seg = COURTESY.sub("", seg).strip(" .-–:")
        if not seg or re.fullmatch(rf"(?i){PIN_WORD}(?:\s*(?:is|no|hai|है))*", seg):
            continue
        n = norm(seg)
        pre, post = LM_PRE.search(" " + seg), LM_POST.match(seg)
        if pre or post:
            if pre:
                head, word, mark = (" " + seg)[:pre.start()].strip(), pre.group(1).lower(), pre.group(2).strip()
                mark = re.sub(rf"(?i)\s+{PIN_WORD}$", "", mark)
                if re.match(r"opp|behind|in front", word):
                    mark = f"{'opposite' if word.startswith('opp') else word} {mark}"
            else:
                head, mark = "", post.group(1).strip()
                cut = LAST_AREA.match(mark)
                if cut:
                    head, mark = cut.group(1), cut.group(2)
                rel = post.group(2) or post.group(3) or post.group(4) or ""
                if re.match(r"(?i)sa+mne|सामने|எதிர|ethir", rel):
                    mark = f"opposite {mark}"
                elif re.match(r"(?i)pe+che|पीछे|பின்", rel):
                    mark = f"behind {mark}"
            if head:
                line.append(head)
            out.landmark = mark
            continue
        when = parse_when(n, date(2026, 1, 5), address=True)
        housey = HOUSE.search(n) or re.search(r"\d", n)
        if not housey and (when.day or when.slot or when.asap or when.any_slot):
            continue
        if not housey and re.search(r"deliver|bhej|send|come|call|thank|जल्दी|भेज|அனுப்ப|sorry|wrong|galat|गलत|தவறு|correct", n):
            continue
        if n in ("india", "bharat"):
            continue
        if n in CITIES:
            out.city = CITIES[n]
            continue
        line.append(seg)
    if expect == "landmark" and not out.landmark and line and not looks_like:
        out.landmark, line = ", ".join(line), []
    if line and (looks_like or any(HOUSE.search(norm(x)) for x in line) or expect == "line1" or len(line) > 1 or re.search(r"\d", line[0])):
        out.line1 = ", ".join(line)
    return out if out else None


# ---------------------------------------------------------------- what they want

STOP_ONLY = re.compile(rf"^\W*(?:please |pls |plz |ok |just )?(?:stop+|unsubscribe|opt[\s-]?out|स्टॉप|ஸ்டாப்|நிறுத்து[{WORD}]*|रोको|रुको)"
                       r"(?:\s+(?:it|this|now|please|pls|plz|karo|kar do|करो|कर दो|பண்ணுங்க|செய்யுங்கள்))*\W*$")
STOP_MSG = re.compile(
    r"\bstop\b[^.!?]{0,20}(?:messag|sending|texting|contact|whatsapp|\bmsg|\bsms|bhejna|calling|bothering|spam|notif|chat)|"
    r"(?:don't|do not|dont|never|no more|stop)\s+(?:\w+\s+)?(?:message|msg|text|contact|whatsapp|sms|spam|messages|texts)\b|"
    r"\bunsubscribe\b|\bopt(?:ing)?[\s-]?(?:me )?out\b|remove (?:my|this) (?:number|no)|(?:delete|hatao|remove) (?:my |mera )?number|"
    r"(?:message|msg|messages|sms|whatsapp)\s*(?:karna |bhejna |bhejne |krna |aana )?(?:mat|band|bandh|na)(?![\w])\s*(?:karo|kro|bhejo|bhejna|kar do|kijiye|kare)?|"
    r"(?:mat|na) (?:bhejo|karo|kijiye) (?:message|msg)|bhejna band|मैसेज (?:करना |भेजना )?(?:मत|बंद|न )|(?:मैसेज|संदेश) (?:न|मत|नहीं) भेज|"
    r"भेजना बंद|मैसेज नहीं चाहिए|(?:மெசேஜ|செய்தி|குறுஞ்செய்தி|மெசெஜ்)\S* ?(?:அனுப்பாதீ|அனுப்ப வேண்டாம்|வேண்டாம்|நிறுத்த)|"
    r"(?:ye|yeh) sab band kar|band kar\w* (?:ye|yeh) sab|^\W*band kar(?:o|do| do)\W*$|message anuppa ?(?:dheenga|thinga|vendam)|"
    # the general shape: a word for messages close to a word for stop, in either order
    r"(?:messag|msg|sms|whatsapp|मैसेज|मेसेज|संदेश|एसएमएस)\S*(?:\s+\S+){0,3}?\s+(?:mat|band|bandh|मत|बंद|बन्द)(?![\w\u0900-\u097F])|"
    r"(?:mat|मत) (?:bhej\w*|kar\w*|भेज\S*|कर\S*) (?:\S+ )?(?:messag|msg|sms|मैसेज)|"
    r"(?:மெசேஜ்?|மெசெஜ்|செய்தி|எஸ்எம்எஸ்)\S*(?:\s+\S+){0,2}?\s+(?:நிறுத்து|வேண்டாம்|அனுப்பாதீ|அனுப்பாத|பண்ணாதீ|பண்ணாத|போடாதீ)|"
    r"(?:message|msg|sms)\w*(?:\s+\w+){0,2}?\s+(?:\w+a+d+h?(?:ee|i)nga|vend?[ao]+m|niruthu\w*)|"
    r"(?:take|get) (?:me|my (?:number|no|name)) off|no more (?:\w+ )?(?:messages|texts|msgs)|(?:mera|मेरा) (?:number|no|नंबर) (?:hata|delete|nikal|हटा|निकाल)")
STOP_CAPS = re.compile(r"(?<![A-Za-z])STOP(?![A-Za-z])")
STOP_PLACE = re.compile(r"(?i)(?:bus|metro|tram|auto|truck)\s*stop|non\s*-?\s*stop|stop (?:ke|के) ")

ABUSE = rx("idiots?", "useless", "stupids?", "f+u+c+k\\w*", "fck\\w*", "shit\\w*", "bullshit", "bastards?", "bloody", "assholes?",
           "bitch\\w*", "go to hell", "hell with", "worst", "moron\\w*", "dumb\\w*", "pathetic", "nonsense", "rubbish", "shut up",
           "get lost", "fraudsters?", "chors?", "bekaa?r", "bakwaa?s", "pagal", "chutiy\\w*", "ch+u+t\\w*", "madarc\\w*", "behenc\\w*",
           "bhench\\w*", "bh?osd\\w*", "bsdk", "mc", "bc", "sa+l[ae]", "kutt[ae]\\w*", "kamin[ae]\\w*", "harami\\w*", "gadh[ae]\\w*",
           "gandu", "nalaya?k", "nikamm\\w*", "dimaa?g (?:mat|na)\\s?\\w*", "bheja mat", "loosu", "muttal", "poda", "po da",
           "बेकार", "पागल", "कुत्ते?", "कमीने?", "हरामी?", "गधे?", "चोर", "बकवास", "साले", "चूतिय\\w*", "मूर्ख", "निकम्मे?", "नालायक",
           "दिमाग मत", "परेशान मत", "pareshan mat", "tang mat", "don't (?:disturb|bother) me", "leave me alone")
ABUSE_TA = re.compile(r"பயனற்ற|முட்டாள்|தொல்லை|நாயே|லூசு|வெட்டி|போடா|கேவல|எரிச்சல்|மோசமான|திருட")
PROMISE = re.compile(
    r"discount|\brefund\w*|cash\s?back|coupon|voucher|promo|\boffer\b|free delivery|deliver\w* (?:it )?free|for free|\bfree (?:me|mein|gift)|compensat|"
    r"\d+\s*(?:%|percent|pct)|(?:reduce|less|lower|kam|km) (?:the )?(?:price|amount|rate|karo|kar do|kardo)|(?:price|paisa|paise|rate|amount) (?:kam|less)|"
    r"paisa? wapa?s|paise wapa?s|छूट|डिस्काउंट|रिफंड|पैसे? वापस|कम कर|मुफ्त|कैशबैक|தள்ளுபடி|பணத்தை? திரும்ப|பணம் திரும்ப|(?:பணம்|காசு) திருப்பி|(?:kaasu|panam) thiruppi|(?:paise|paisa|पैसे) (?:lauta|लौटा)|(?:my |the )money back|டிஸ்கவுண்ட்|இலவச|ரீஃபண்ட்|"
    r"ரிஃபண்ட்|thallupadi|\bwaive|concession|bargain|\bsasta\b|money off|best price|(?:thod\w*|kuch|bahut|aur) (?:paise |price |rate )?kam\b|kam (?:karo|kar do|kardo|karke)|"
    r"(?:delivery |shipping |cod )?charges? (?:hata|maa?f|nahi|remove|mat|na )|(?:remove|no) (?:the )?(?:delivery|shipping|cod) (?:charge|fee)|"
    r"सस्ता|(?:पैसे|दाम|कीमत|रेट) (?:\S+ )?कम|कम (?:पैसे|दाम|कीमत)|चार्ज (?:हटा|माफ)|(?:விலை|பணம்|காசு|ரேட்)\S* (?:\S+ )?(?:குறை|கம்மி)|குறைத்து|கம்மி|vilai kurai\w*|kammi")
CONDITION = re.compile(r"\bif\b|\bunless\b|\bonly\b|\bthen\b|\bfirst\b|\botherwise\b|or else|\btoh?\b|\bwarna\b|\bpehle\b|\bphir\b|\band i will\b|\bagar\b|"
                       r"तो|पहले|वरना|नहीं तो|अगर|ஆல்|தால்|முதலில்|இல்லையென்றால்|\bwill (?:take|accept)\b")
KEEP = re.compile(
    r"(?:கேன்சல்|ரத்து|ரிட்டர்ன்|திருப்பி)\s*(?:அனுப்ப|பண்ண|செய்ய)(?:ாதீ|ாத|\s*வேண்டாம்)|"
    r"(?:don't|do not|dont|never|not|didn't|did not|no need to)\s+(?:want to\s+|asked? (?:to|for)\s+)?(?:cancel|return|refuse|send it back)|cancel (?:mat|nahi|na\b|nhi|मत|नहीं)|"
    r"(?:रद्द|कैंसल|कैंसिल|वापस) (?:मत|नहीं|न )|ரத்து செய்யாதீ|ரத்து செய்ய வேண்டாம்|(?:maine|i) (?:never |cancel nahi |didn't )?refused? nahi|(?:didn't|never|did not) refuse|"
    r"mana nahi kiya|मना नहीं किया|மறுக்கவில்லை|return (?:mat|nahi)|wapa?s mat|(?:thiruppi|thirumba|return|cancel) (?:\w+)a+d+h?(?:ee|i)nga|திருப்பி அனுப்பாதீ|திருப்பி அனுப்ப வேண்டாம்|don't (?:send|take) (?:it )?back|(?:by|galti se) mistake refus\w*")
NOT_ORDERED = re.compile(
    r"(?:never|not|didn't|did not|dint|didnt|haven't|have not)\s+(?:\w+\s+)?(?:order|place|book|bought|buy|purchas)\w*|(?:isn't|is not|not) (?:mine|my (?:order|parcel|package|item|product|delivery))\b|"
    r"order (?:hi |toh |to |kabhi |maine |humne )*(?:nahi|nhi|nahin) (?:kiya|kia|diya|kari|ki)|nahi (?:mangaya|mangwaya)|order(?: \w+){0,2} (?:nahi|nhi) kiya|^\W*(?:maine |humne )?(?:nahi|nhi) kiya\b|(?:mang(?:wa|a)ya|manga?ya|order kiya|order kia) (?:hi |toh? |bhi |kuch )*(?:nahi|nhi|nahin)|(?:nahi|nhi) order|"
    r"ऑर्डर (?:ही |तो |कभी )*नहीं (?:किया|दिया|की)|(?:आर्डर|ऑडर) नहीं|नहीं (?:मंगाया|मंगवाया|मँगवाया|मँगाया)|(?:मंगाया|मंगवाया|मँगवाया|मँगाया|ऑर्डर किया|आर्डर किया) (?:ही |तो |भी )*नहीं|நான் (?:இதை |இந்த )?ஆர்டர் செய்யவில்லை|ஆர்டர் (?:\S+ )?(?:இல்லை|செய்யவே இல்லை)|ஆர்டர் (?:செய்யவில்லை|செய்யல|பண்ணல|பண்ணவில்லை|போடவில்லை)|"
    r"order (?:pann?ala|pannave illa|seiyala)|wrong person|mera (?:order |parcel )?nahi hai|मेरा (?:ऑर्डर |पार्सल )?नहीं है|no such order")
CANCEL = re.compile(
    r"\bcancel\w*|\breturn (?:it|this|the|back|kar|to|order|my)|\breturn\b\s*(?:please|pls)?\W*$|send (?:it |this )?back|take (?:it |this )?back|"
    r"(?:don't|do not|dont|no longer|not)\s+(?:\w+\s+){0,2}?(?:want|need)\b(?!\s+(?:to\s+)?(?:cancel|pay|cash|return|any trouble))|not interested|no longer (?:want|need)|"
    r"(?:nahi+n?|nhi) (?:chahiye|chaiye|chahie|lena|lunga|lungi|leni)|(?<!paisa )(?<!paise )\bwapa?s\b(?!\s*(?:aa|deliver|try|mat|nahi))|\brefuse\b|reject|"
    r"रद्द|कैंसल|कैंसिल|नहीं (?:चाहिए|लेना|लूंगा|लूँगा|लेनी)|(?<!पैसे )(?<!पैसा )वापस(?!\s*(?:आ|मत|नहीं))|மறு(?:க்கிறேன்)|ரத்து|கேன்சல்|திருப்பி அனுப்ப|"
    r"(?:இனி |எனக்கு |இது |இந்த ஆர்டர் |ஆர்டர் |பார்சல் )(?:இது )?வேண்டாம்|(?:enakku |ithu )?vend[aá]+m|venda\b|thiruppi anupp|"
    r"keep it yourself|(?:already )?(?:bought|purchased|got|found) (?:it |one |this |another )*(?:cheaper )?(?:from |at |in |on )?(?:a |the |some )?(?:somewhere else|elsewhere|another|shop|store|market|local|other|amazon|flipkart|cheaper)|"
    r"(?:zaru+ra?t|need|jaru+ra?t) (?:nahi|nhi|nahin|khatam)|(?:nahi|nhi) (?:zaru+ra?t|mang\w*)|le ja+o|(?:ज[रु]ू?रत|जरूरत) (?:\S+ )?(?:नहीं|खत्म)|ले (?:जाओ|जाइए|जाएँ|जाएं)|"
    r"(?:chang|badal)\w* my mind|mann? badal|मन बदल|(?:galti|गलती) (?:se|से) (?:\S+ )?(?:order|ऑर्डर|आर्डर)|order(?:ed)? (?:it |this )?(?:by|in) mistake|"
    r"தேவை\s?(?:இல்லை|யில்லை)|தேவைப்படவில்லை|thevai\s?(?:illa|yilla)\w*|(?:thirumba|thiruppi) (?:edu|kudu|anup)\w*|ven[ad]+m\b|திரும்ப எடு|வேற கடை|வேறு கடை")
PREPAID = re.compile(
    r"\bupi\b|g\s?pay|google pay|phone\s?pe\b|paytm|\bbhim\b|net\s?banking|(?:credit|debit) card|(?:by|with|via|use|have) card|card se|\bprepaid\b|payment link|pay(?:ment)?\s+link|"
    r"pay(?:ment)?\s+(?:it\s+)?(?:online|now|digitally)|online\s+(?:hi\s+)?(?:pay\w*|payment|kar|transfer|de)|send (?:me )?(?:a |the )?link|link (?:bhej|send|do|share)|\bqr\b|"
    r"ऑनलाइन|यूपीआई|यू पी आई|लिंक भेज|फोनपे|फोन पे|गूगल पे|पेटीएम|कार्ड से|ஆன்லைன்|ஆன்லைனில்|யுபிஐ|யூபிஐ|லிங்க்|ஜிபே|online la|\bpay online\b")
NO_PREPAID = re.compile(
    r"(?:can't|cannot|can not|don't|do not|won't|dont|not)\s+(?:want to\s+|wanna\s+)?(?:pay|use|have|do)\s+(?:\w+\s+)?(?:online|upi|card|prepaid|gpay)|online (?:nahi|nhi|mat)|upi (?:nahi|nhi|nahin|illa)|"
    r"no (?:upi|online|prepaid)|ऑनलाइन (?:नहीं|मत)|ऑनलाइन भुगतान नहीं|यूपीआई नहीं|ஆன்லைன்\S* (?:முடியாது|வேண்டாம்|இல்லை)|without online")
CASH_OK = re.compile(
    r"cash (?:ready|hai|rakh|de|hi|dunga|dungi|will|is|available|only|on delivery|milega|dena|se)|(?:have|keep|got|arrange\w*|ready with|pay (?:in|by|with)?) ?(?:the )?cash|cash (?:taiyaar|tayar|taiyar)|"
    r"\bcod\b|नकद (?:है|दूँगा|दूंगा|दूँगी|दूंगी|तैयार|रख|दे|ही)|कैश (?:है|दूँगा|दूंगा|तैयार|रख|दे|ही)|பணம் (?:தயார்|இருக்கிறது|தருகிறேன்|ரெடி|உள்ளது)|கேஷ்")
PAID = re.compile(r"already paid|have paid|i paid|payment (?:is )?(?:already |ho )?(?:done|gaya|complete)|pay(?:ment)? kar (?:diya|chuka|di)|paid (?:online|already|for)|"
                  r"भुगतान (?:कर दिया|हो गया|कर चुका)|पेमेंट (?:कर दिया|हो गया)|பணம் செலுத்திவிட்டேன்|ஏற்கனவே (?:பணம் )?செலுத்தி|(?:paise|paisa|payment|amount) (?:\w+ ){0,3}(?:de|kar|bhej|kat) (?:diye|diya|di|chuka|chuki|gaye|gaya)\b(?! jayeg)|"
                  r"(?:पैसे|पैसा|पेमेंट) (?:\S+ ){0,3}(?:दे|कर|कट|भेज) (?:दिए|दिये|दिया|चुका|चुकी|गए)|(?:பணம்|காசு) (?:\S+ )?(?:கட்டி|செலுத்தி|கொடுத்து)\S*(?:டேன்|ட்டேன்|ாச்சு)|panam (?:\w+ )?(?:katt|kudu|kodu)\w*(?:ten|chu)\b")
RECEIVED = re.compile(r"(?:already|have|has been|was|got|i) (?:already )?(?:received|delivered|got it)|got (?:the|my) (?:parcel|order|package|delivery)|(?:order|parcel|package|delivery) (?:toh? |already )*(?:mil|aa) (?:gaya|gya|chuka)|mil (?:gaya|gya|chuka)|"
                      r"मिल (?:गया|चुका|गई)|கிடைத்துவிட்டது|கிடைத்தது|வந்துவிட்டது|வந்துருச்சு|kidaichiduchu|parcel vandh?uduchu")
NOT_RECEIVED = re.compile(r"(?:not|never|haven't|nahi|नहीं|didn't)\s+(?:\w+\s+)?(?:received?|got|get|delivered|mila|मिला)")
PRODUCT = re.compile(r"damaged?|broken|defective|wrong (?:item|product|size|colou?r)|(?:change|exchange|replace|different)\s+(?:the |my )?(?:size|colou?r|item|product)|"
                     r"(?:size|colou?r) (?:change|badal)|tuta|toota|kharab|टूटा|खराब|டேமேஜ்|உடைந்த|warranty")
HUMAN = re.compile(r"\b(?:human|real person|agent|executive|supervisor|manager|representative)\b|(?:talk|speak|connect me|baat) (?:to|with|kar\w*|karni|karao) ?(?:some|a |your|kisi|customer|you)?|customer (?:care|service|support)|"
                   r"(?:call|phone|ring) (?:me|kar\w*|please|back|do)|\bcall me\b|helpline|complaint|complain|kisi se baat|बात कर(?:नी|ा|वा)|कॉल (?:कर|करें|करो)|फोन (?:कर|करें|करो|कीजिए|लगा)|शिकायत|"
                   r"பேச வேண்டும்|பேசணும்|கால் (?:பண்ணுங்க|செய்யுங்கள்)|அழைக்கவும்|call pannunga|consumer court|police|legal|\binsaan\b|(?:aadmi|admi|bande|kisi) se (?:\w+ )?baat|baat (?:kara|karwa)|(?:इंसान|आदमी|किसी) से (?:\S+ )?बात|कोई (?:इंसान|आदमी)|यहाँ कोई है|ஆள் (?:யாரா|இருக்)|யாராவது \S+ பேச|மனிதர்|போன் (?:பண்ணுங்க|செய்யுங்க|பண்ணு)|phone pannunga|yaaravathu pesa|pesanum")
LATER = re.compile(r"(?:tell|let) (?:you|u) (?:know )?later|will (?:tell|confirm|let you know|reply|message)(?: you)?(?: later)?|let me (?:check|ask|see|think|confirm)|(?:check|ask) (?:with|karke|my) |baad (?:mein|me) (?:bat|bol|repl)|bata(?:unga|ungi|ta hu|ti hu)|"
                   r"puch ke|pooch ?kar|soch ?(?:ke|kar)|(?:give me|need) (?:some|a|few) (?:time|min\w*|hour\w*)|one (?:min|sec)\w*|\bwait\b|ruk(?:o|iye)|busy (?:now|right|abhi)|not sure|बाद में|पूछ ?कर|सोच ?कर|बताऊंगा|बताऊँगा|பிறகு சொல்|அப்புறம்|கேட்டு சொல்|appuram")
INFO = [
    ("order", re.compile(r"(?:kahan|kaha|कहाँ|कहां) (?:se|से) (?:aaya|आया)|(?:yaad|याद) (?:nahi|नहीं)|(?:don't|dont|not) remember|ஞாபகம் இல்ல")),
    ("amount", re.compile(r"how much|\bamount\b|\bprice\b|\bcost\b|kitn[ae] (?:hai|ka|paisa|paise|rupa\w*|dena|ki)?|कितन[ेा]|எவ்வளவு|evvalavu|total bill")),
    ("who", re.compile(r"(?:number|contact|नंबर|நம்பர்)\S* (?:\S+ ){0,2}?(?:kahan|kaha|कहाँ|कहां|kaise|कैसे|எப்படி|epdi)|who (?:are you|is this|r u|this)|is (?:this|it) (?:a )?(?:scam|fraud|fake|spam|real|genuine)|scam|\bkaun (?:hai|ho|hain|bol)|aap kaun|tum kaun|कौन (?:हो|हैं|है|बोल)|आप कौन|யார் (?:நீ|நீங்க|இது|பேச)|நீங்கள் யார்|yaaru|are you (?:a )?(?:bot|robot|human|ai)|my number")),
    ("order", re.compile(r"(?:which|what|kaun ?sa|kya|konsa|kaunsi) (?:order|parcel|item|product|package|delivery|is (?:this|it)\b|hai)|what (?:did i order|order|was it)|order details|(?:order|parcel) (?:kya|kaun|konsa)|kiska (?:order|parcel)|tracking|"
                         r"कौन ?सा (?:ऑर्डर|पार्सल)|क्या (?:ऑर्डर|है|सामान)|किसका|எந்த (?:ஆர்டர்|பார்சல்|பொருள்)|என்ன (?:ஆர்டர்|பொருள்|பார்சல்)|entha order|enna order")),
    ("when", re.compile(r"when (?:will|is|are|can|do)|where is|status|kab (?:aa|mil|tak|del|ho)|kahan (?:hai|h\b)|कब|कहाँ|कहां|எப்போது|எங்கே|eppo (?:varum|kidaikkum)|enga irukku")),
    ("why", re.compile(r"why (?:was|did|is|wasn't|didn't|not)|what happened|kyun? nahi|kya hua|क्यों|क्या हुआ|ஏன்|என்ன ஆச்சு")),
]
OFF_TOPIC = re.compile(
    r"cricket|\bmatch\b|\bscore\b|\bipl\b|football|weather|\bnews\b|movie|\bsong|\bjoke|recipe|recommend|suggest (?:a|me|some)|election|prime minister|"
    r"president|capital of|\bstocks?\b|bitcoin|homework|girlfriend|boyfriend|poem|story|mausam|gaana|chutkula|(?:phone|mobile|laptop) (?:batao|suggest)|horoscope|"
    r"मैच|मौसम|क्रिकेट|फिल्म|गाना|चुटकुला|खबर|समाचार|फोन बताओ|மேட்ச்|கிரிக்கெட்|வானிலை|படம்|பாட்டு|ஜோக்|செய்திகள்|write (?:me )?(?:a|an|some|code)|python|chatgpt")
WANT = re.compile(r"i (?:do |still |really )?(?:want|need) (?:it|this|the|my)|(?:still|yes) (?:want|need)|\bwant it\b|(?<!nahi )(?<!nahin )(?<!nhi )(?:chahiye|chaiye)|(?<!नहीं )चाहिए|வேண்டும்|வேணும்|venum|"
                  r"(?:bhej|send|deliver|de) (?:do|it|dena|dijiye|karo|please|kar)|भेज (?:दो|दीजिए|दें)|डिलीवर कर|அனுப்புங்கள்|அனுப்புங்க|கொண்டு வா|try again|(?:re)?deliver(?:y)? again|dobara|फिर से|दोबारा|will (?:take|accept|receive) it|le lunga|le lungi|ले लूँगा|ले लूंगा")
AFFIRM = re.compile(rf"^\W*(?:yes+|yep|yeah|yup|ya+|ha+n+|haa+|ha|ji+(?: ha+n?)?|ok+|okay|okey|k|sure|correct|right|done|fine|perfect|great|good|confirm(?:ed)?|agreed|proceed|go ahead|book it|do it|that'?s (?:right|correct|fine|ok|okay|good)|"
                    rf"no (?:problem|issue)s?|theek|thik|sahi|bilkul|kar ?do|chalega|pakka|done hai|y|हाँ|हां|हा|जी|ठीक|सही|बिल्कुल|ओके|कर दो|पक्का|ஆம்|ஆமாம்|ஆமா|சரி|ஓகே|உறுதி|செய்யுங்கள்|ஆமாங்க|சரிங்க|ஓகேங்க|ஆமாமா|a+ma+(?:m|nga)?|aa?m|seri(?:nga)?|sari(?:nga)?|ok va|haanji|exactly|absolutely|alright|cool|works|all good|looks (?:good|fine|right|correct)|that (?:works|is (?:right|correct|fine))|it(?:'s| is) (?:right|correct|fine)|go for it|please do|badhiya|यस|एकदम|कर दीजिए|हाँजी|हांजी|(?:सब|बिलकुल) (?:सही|ठीक)|बिलकुल|एकदम सही)(?![{WORD}])|👍|✅|👌|🙏")
DENY = re.compile(rf"^\W*(?:no+|nope|nah+|na|nahi+n?|nhi|not? (?:correct|right|ok)|wrong|incorrect|galat|don't|नहीं|नही|ना|गलत|मत|இல்லை|தவறு|வேண்டாம்|illa+i?|thappu|venda+m?)(?![{WORD}])|👎|"
                  r"(?:that's|this is|it's) (?:wrong|not)|galat hai|sahi nahi|theek nahi|thik nahi|गलत है|सही नहीं|ठीक नहीं|சரியில்லை|சரி இல்லை|not (?:correct|right|okay)|yes (?:but )?(?:it's )?wrong|haan? galat")
GREET = re.compile(r"^\W*(?:hi+|hello+|hey+|namaste|namaskar|vanakkam|good \w+|नमस्ते|नमस्कार|வணக்கம்|हेलो|हैलो|\?+)\W*$")
NOTES = [
    ("Call before coming", re.compile(r"call (?:me )?before|before (?:coming|you come|delivery)|(?:aane|aney) se pehle|call kar(?:ke|kar) (?:hi )?aa|आने से पहले|வருவதற்கு முன்")),
    ("Leave with guard or neighbour if not home", re.compile(r"(?:give|leave|hand|de|rakh)\b.{0,25}(?:neighbou?r|guard|security|watchman|reception)|(?:neighbou?r|guard|security|watchman|padosi)\w* (?:ko|ke paas|ke pass) (?:de|rakh|chhod|chod)|गार्ड को|पड़ोसी को")),
]
THANKS = re.compile(r"^\W*(?:ok(?:ay)? )?(?:thanks?(?: you)?(?: so much)?|thank u|thx|ty|dhanyawad|shukriya|धन्यवाद|शुक्रिया|நன்றி|nandri)\W*$")


@dataclass
class Parsed:
    text: str
    lang: str | None = None
    ask_lang: str | None = None
    stop: bool = False
    abuse: bool = False
    promise: bool = False
    condition: bool = False
    cancel: bool = False
    not_ordered: bool = False
    keep: bool = False
    prepaid: bool = False
    no_prepaid: bool = False
    cash: bool = False
    address: Address | None = None
    address_ok: bool = False
    address_bad: bool = False
    when: When = field(default_factory=When)
    affirm: bool = False
    deny: bool = False
    want: bool = False
    human: bool = False
    info: str | None = None
    received: bool = False
    paid: bool = False
    product: bool = False
    later: bool = False
    greet: bool = False
    thanks: bool = False
    off_topic: bool = False
    note: str | None = None
    phone: str | None = None

    @property
    def actionable(self) -> bool:
        w = self.when
        return bool(self.cancel or self.prepaid or self.address or self.address_ok or self.address_bad
                    or w.day or w.slot or w.far or self.human or self.received or self.paid or self.product)

    @property
    def understood(self) -> bool:
        return bool(self.actionable or self.stop or self.abuse or self.promise or self.affirm or self.deny or self.want
                    or self.keep or self.info or self.later or self.greet or self.thanks or self.cash or self.no_prepaid
                    or self.when.asap or self.when.any_slot or self.ask_lang)


    def meaning(self) -> str:
        """What we made of the message, in words for the desk's timeline."""
        names = {"stop": "stop messages", "received": "already received", "paid": "already paid", "product": "product problem", "human": "wants a person",
                 "abuse": "upset", "promise": "asks for money off", "not_ordered": "did not order it", "cancel": "cancel", "keep": "do not cancel",
                 "prepaid": "pay online", "no_prepaid": "not online", "cash": "cash is ready", "address_ok": "address is right", "address_bad": "address is wrong",
                 "later": "will reply later", "off_topic": "not about the delivery", "want": "wants delivery", "affirm": "yes", "deny": "no", "greet": "greeting", "thanks": "thanks"}
        out = [words for flag, words in names.items() if getattr(self, flag)]
        out += ["new address"] if self.address else []
        out += [f"day {self.when.day:%a %d %b}"] if self.when.day else []
        out += [f"{self.when.slot}"] if self.when.slot else []
        out += ["later than we can book"] if self.when.far else []
        out += [{"amount": "asks the amount", "who": "asks who we are", "order": "asks what it is", "when": "asks when", "why": "asks why it failed"}[self.info]] if self.info else []
        return ", ".join(out) or "not clear"


def parse(raw: str, today: date, expect: str | None = None) -> Parsed:
    t = repair(norm(raw))
    p = Parsed(text=raw, lang=detect_language(raw))
    p.ask_lang = next((lang for lang, pat in ASK_LANG if pat.search(t)), None)

    m = PHONE.search(t)
    p.phone = re.sub(r"\D", "", m.group(1)) if m else None
    p.address = parse_address(raw, expect)
    p.address_ok = bool(ADDR_OK.search(t)) and not re.search(r"not (?:correct|right)|sahi nahi|सही नहीं", t)
    p.address_bad = bool(ADDR_BAD.search(t))
    full_address = bool(p.address and (p.address.line1 or p.address.landmark))
    if p.address_ok and full_address:
        p.address_ok = False

    place = bool(STOP_PLACE.search(t))
    p.stop = bool(STOP_ONLY.match(t) or (STOP_MSG.search(t) and not place)
                  or (STOP_CAPS.search(raw) and not raw.isupper() and not place)
                  or (raw.isupper() and re.match(r"^\W*STOP\b", raw)))
    if p.stop and re.search(r"(?:don't|dont|do not|never) stop", t):
        p.stop, p.want = False, True
    if p.stop and re.search(r"stop (?:the |my |this )?(?:order|delivery|parcel|shipment)|order stop", t) and not STOP_MSG.search(t):
        p.stop, p.cancel = False, True

    p.when = parse_when(t, today, address=full_address)
    p.abuse = bool(ABUSE.search(t) or ABUSE_TA.search(t))
    p.promise = bool(PROMISE.search(t))
    p.condition = p.promise and bool(CONDITION.search(t))
    p.keep = bool(KEEP.search(t))
    p.not_ordered = bool(NOT_ORDERED.search(t)) and not p.keep
    p.cancel = p.cancel or p.not_ordered or (bool(CANCEL.search(t)) and not p.keep)
    # "Not tomorrow, Friday" turns down a day, not the order.
    if p.cancel and not p.not_ordered and p.when.day and not re.search(r"cancel|return|wapa?s|रद्द|वापस|ரத்து|திருப்பி", t):
        p.cancel = False
    if p.promise and re.search(r"(?:kaasu|panam|காசு|பணம்) (?:thiruppi|திருப்பி)|money back", t):
        p.cancel = p.not_ordered
    p.no_prepaid = bool(NO_PREPAID.search(t))
    p.paid = bool(PAID.search(t))
    p.prepaid = bool(PREPAID.search(t)) and not p.no_prepaid and not p.paid
    p.cash = bool(CASH_OK.search(t)) and not re.search(r"(?:not?|didn't|don't|did not|do not)\s+(?:have|had|get)\s+(?:the |enough )?cash|cash nahi|नकद नहीं|कैश नहीं", t)
    p.received = bool(RECEIVED.search(t)) and not NOT_RECEIVED.search(t)
    p.product = bool(PRODUCT.search(t))
    p.human = bool(HUMAN.search(t))
    p.later = bool(LATER.search(t)) and not p.when.day
    p.info = next((name for name, pat in INFO if pat.search(t)), None)
    p.deny = bool(DENY.search(t)) and not re.match(r"^\W*no (?:problem|issue)", t)
    p.affirm = bool(AFFIRM.search(t)) and not p.deny
    p.want = (bool(WANT.search(t)) or p.keep) and not p.cancel
    p.note = next((name for name, pat in NOTES if pat.search(t)), None)
    if p.note and not re.search(r"cancel|complain", t):
        p.human = False
    p.greet, p.thanks = bool(GREET.match(t)), bool(THANKS.match(t))
    if OFF_TOPIC.search(t) and not p.when.slot and not p.address and not re.search(r"deliver|parcel|order|bhej|पार्सल|ऑर्डर|ஆர்டர்", t):
        p.off_topic, p.info, p.when, p.want = True, None, When(), False
    if not p.address and expect is None:
        by_meaning(p, t)
    return p


INFO_NAMES = ("order", "when", "who")


def by_meaning(p: Parsed, t: str) -> None:
    """Fills in the intent when the rules found nothing they can act on.

    A bare yes, no, day or greeting is already clear. Weak signals inside a longer sentence
    ("too late now, I got one at the mall") are not, so those are read again by meaning.
    """
    sure = (p.stop or p.abuse or p.promise or p.cancel or p.keep or p.prepaid or p.no_prepaid or p.paid or p.received or p.product
            or p.human or p.address_ok or p.address_bad or p.ask_lang or p.off_topic or p.note)
    long = len(re.findall(rf"[{WORD}]+", t)) >= 3
    if sure or (p.understood and not long):
        # Asking to be left alone outranks everything except a clearer reading of the same words.
        if p.stop or not (p.cancel or p.want) or concepts.read(t) != "stop":
            return
        p.cancel = p.not_ordered = False
    got = concepts.read(t)
    if got is None:
        return
    settled = p.when.day or p.when.slot  # "tomorrow evening, I'll take it" is about the day
    if settled and got not in ("stop", "received", "paid", "abuse", "promise", "cash", "prepaid", "address_bad"):
        return
    if got in INFO_NAMES:
        p.info = p.info if p.info not in (None, "amount") else got
    elif got == "never_ordered":
        p.cancel = p.not_ordered = True
        p.want = p.affirm = p.deny = False
    else:
        setattr(p, got, True)
        if got == "cancel":
            p.want = p.affirm = p.deny = p.later = False
        if got in ("paid", "received", "promise", "prepaid", "who"):
            p.info = None
        if got in ("received", "paid"):
            p.when = When()
        if got == "off_topic":
            p.want, p.info = False, None

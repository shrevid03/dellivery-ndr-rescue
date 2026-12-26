"""Repairs the short forms and typos people use on a phone, before the rules read a message.

Only the reading of a message uses this. An address is always taken from what was typed.
"""
import re

SHORT = {"kl": "kal", "hn": "haan", "hnji": "haan ji", "prso": "parso", "prson": "parson", "shm": "sham", "sbh": "subah", "sbha": "subah",
         "dophr": "dopahar", "evng": "evening", "eveng": "evening", "evg": "evening", "aftn": "afternoon", "mrning": "morning", "mng": "morning",
         "chaie": "chahiye", "chaiye": "chahiye", "chahie": "chahiye", "chiye": "chahiye", "chaheye": "chahiye", "nai": "nahi", "ni": "nahi",
         "bhjo": "bhejo", "bhj": "bhej", "krdo": "kar do", "krna": "karna", "krdijiye": "kar dijiye", "kr": "kar", "plss": "please",
         "cncl": "cancel", "cancle": "cancel", "canel": "cancel", "addrs": "address", "adress": "address", "msgs": "messages", "mesage": "message",
         "delvry": "delivery", "dlvry": "delivery", "pymt": "payment", "paymnt": "payment", "2mrw": "tomorrow", "tmw": "tomorrow",
         "tomm": "tomorrow", "tom": "tomorrow", "thik": "theek", "thk": "theek", "abi": "abhi", "dnt": "don't", "wnt": "want", "wat": "what",
         "mondy": "monday", "munday": "monday", "mandey": "monday", "mnday": "monday", "monady": "monday", "firday": "friday", "fridy": "friday", "frday": "friday",
         "wensday": "wednesday", "wensdy": "wednesday", "sundy": "sunday", "sunady": "sunday"}
# Long words where one slip of the thumb cannot turn them into another common word.
KEY = ["tomorrow", "evening", "morning", "afternoon", "tuesday", "wednesday", "thursday", "saturday", "cancel", "address", "pincode",
       "landmark", "payment", "online", "discount", "refund", "message", "messages", "deliver", "delivery", "delivered", "received",
       "chahiye", "dopahar", "unsubscribe", "mangalwar", "budhwar", "guruwar", "shukrawar", "damaged", "manager", "ordered"]
COMMON = {"evenings", "mornings", "payments", "addresses", "refunds", "discounts", "cancels", "delivers", "outline", "massage", "massages",
          "refined", "managed", "manages", "border", "bordered", "offline", "canal", "cancer"}
_KEYSET = set(KEY) | COMMON


def one_slip(a: str, b: str) -> bool:
    """True when a and b differ by one added, missing, changed or swapped letter."""
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    rest_a, rest_b = a[i:], b[i:]
    return (rest_a[1:] == rest_b[1:] or rest_a[1:] == rest_b or rest_a == rest_b[1:]
            or (rest_a[:2] == rest_b[:2][::-1] and rest_a[2:] == rest_b[2:]))


def _fix(m: re.Match) -> str:
    w = m.group(0)
    if w in SHORT:
        return SHORT[w]
    if len(w) < 6 or w in _KEYSET:
        return w
    return next((k for k in KEY if k[0] == w[0] and one_slip(w, k)), w)


def repair(t: str) -> str:
    """Takes and returns text that norm() has already cleaned."""
    return re.sub(r"(?<![\w'])[a-z0-9]*[a-z](?![\w'])", _fix, t)

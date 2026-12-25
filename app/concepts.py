"""Reads a message by meaning when no exact rule fits it.

Each concept is a set of word beginnings in four languages. An intent is a combination of
concepts, so "quit sending me alerts", "ye message bhejna rok do" and "தகவல் வேண்டாம்" all
come out as END or NOT next to MESSAGE. One new word teaches every sentence that uses it.

This only fills gaps: nlu.parse() calls it when the rules found nothing to act on, and any
write still needs the customer to read the plan back and say yes.
"""
import re

DEV, TAM = "\u0900-\u097F", "\u0B80-\u0BFF"

# A trailing "." means the whole word, otherwise it is how the word begins.
WORDS = {
    "NOT": """not. no. dont. don't. won't. wont. can't. cant. cannot. never. nobody. none. didn't. didnt. doesn't. doesnt. isn't. haven't. nothing.
        without. nahi nhi. nahin. mat. na. नहीं नही मत. न. ना. இல்ல வேண்டா வேணா மாட்ட முடியாது யாரும். illa. illai. illaa. vendam venam venda. vena. maaten matten maten yaarum.
        தேவையில்ல தேவைப்பட""",
    "END": """stop quit. quitting cease end. ending block enough. rid. delete remove erase discontinue halt band. bandh. bas. rok. roko. rokiye hata hatao nikal nikaal
        बंद बन्द बस. रोक हटा निकाल நிறுத்த நீக்க எடுத்துட niruth neeku eduthud eduthuru""",
    "MESSAGE": """messag msg texts. texting notif alert sms communicat contact spam sampark sandesh whatsapp मैसेज मेसेज संदेश संपर्क सूचना नोटिफ
        மெசேஜ மெசெஜ செய்தி தகவல் தொடர்பு நோட்டிஃ""",
    "NUMBER": "number num. no. नंबर நம்பர் நம்பரு எண்",
    "LIST": "list system database record records. contacts. लिस्ट सूची லிஸ்ட் பட்டியல்",
    "THING": """parcel order. package item. product. saman. samaan. saaman. delivery it. this. one. thing. isko. iska. iski. ise. yeh. ye. पार्सल सामान ऑर्डर आर्डर इसे. इसको. इसका. इसकी. यह. ये.
        பார்சல் ஆர்டர் பொருள் இது இதில் இதை idhu. ithu. idha.""",
    "NEED": """need want requir use. interest wish zarur jarur zaroor kaam. mann. man. aavashyak chahiye. चाहिए. ज़रूर जरूर आवश्यक काम. मन. इच्छा தேவை விருப்ப வேணும் வேண்டும் theva venum. viruppam purpose""",
    "TAKE": """take. taking accept keep. receive. collect lena. lenge. lunga. lungi. loonga. rakh. rakhna. rakhunga लेना. लेने. लेंगे. लूँगा. लूंगा. लूँगी. लूंगी. रख. रखना.
        வாங்கிக்க வாங்கிக்கி எடுத்துக்க எடுத்துக்கொ vaangik vangik eduthuk""",
    "WILLING": "willing ready. happy agree theek. thik. ठीक. சரி sari. seri.",
    "BUY": """buy. bought purchas picked. kharid khareed mangay mangaay mangwa mangva ordered. खरीद ख़रीद मंगा मँगा मंगवा मँगवा வாங்கிட்ட வாங்கிவி வாங்கிவிட்ட வாங்கின வாங்கவி vaangit vangit vaangin""",
    "ELSEWHERE": """another. else. elsewhere mall. shop. store. market. bazar. bazaar. dukaan dukan. dusra. doosra. amazon. flipkart दूसरा. दुकान बाज़ार बाजार मार्केट வேற. வேறு. கடை மார்க்கெட்
        vera. kadai market same.""",
    "GIVEBACK": """return back. lauta lota. laut wapas. vapas. seller. sender. away. undelivered लौटा वापस. विक्रेता அனுப்பியவ திருப்பி திரும்ப. thiruppi thirumba. seller-ku eduthutu எடுத்துட்டு. கொடுத்துவிடு""",
    "SENDER": "seller. sender. bheja. bhejne. company. विक्रेता भेजा. भेजने. அனுப்பியவ அனுப்பின shipper",
    "ANYONE_ELSE": """nobody. somebody. else's. kisi. kisne. aur. किसी. किसने. और. யாரும். யாரோ யாருடை வேறு. yaaro yaarum neighbour's belong idea. knowledge.""",
    "MINE": "mine. me. my. us. mera. meri. mere. hamara. मेरा. मेरी. मेरे. हमारा. என்னுடை எங்கள். என். en. enn. ennod enga.",
    "MONEY": """money. cash. paise. paisa. rupay rupees. notes. note. change. amount. bill. payment. पैसे. पैसा. रुपये. रुपए. नकद. कैश. पेमेंट பணம் பணத்த காசு கேஷ் kaasu kasu. panam.""",
    "HOLD": """ready. have. got. withdrew rakh. rakhe. rakha. nikal nikaal taiyar tayar hand. arranged रखे. रखा. निकाल तैयार தயார் ரெடி இருக்கு இருக்க வச்சிரு எடுத்து irukk iruku. iruk vechiru""",
    "GAVE": "dunga. dungi. dega. de. dena. दूँगा. दूंगा. दूँगी. दे. தரேன் தருகி கொடுக்க tharen",
    "TAKEN": """deducted. charged. debited. debit cleared. gone. settled. kat. cut. chuke. chuka. कट. चुके. चुका. போயிடு எடுத்துட்டா எடுத்தா பிடிச்சு pochu poiduch poidich""",
    "ACCOUNT": "account. bank. wallet. khate. khata. app. खाते. खाता. अकाउंट அக்கவுண்ட் கணக்கு वॉलेट",
    "DIGITAL": """app. qr. scan scanner. transfer. online. digital mobile. bank. prepaid. netbanking electronically tarika तरीका ऐप. क्यूआर स्कैन ट्रांसफर मोबाइल बैंक ஆன்லை ஸ்கேன் க்யூஆர் மொபைல டிரான்ஸ் பேங்க்
        vazhi. வழி""",
    "PAYVERB": "pay. paying. settle. send. let. do. kar. karu. du. dun. de. dunga. bhej bhejiye. share. दे. दूँ. कर. भेज हो. switch. option. can. அனுப்ப பண்ண தரேன் panna pannalama pannuren anup.",
    "PLACE": """address location place. house. home. homes. flat. residence jagah. ghar. pata. makan makaan office. पता. पते. जगह. घर. मकान ऑफिस முகவரி வீடு வீட்ட இட ஆபீஸ் veed vidu. idam. idath mugavari office""",
    "MOVED": """moved. shifted shift. old. wrong. different. another. new. relocated galat. purana. purane. badal dusri. dusre. dusra. naya. instead. right-place बदल पुराना. पुराने. दूसरी. दूसरे. गलत. नया. मारि
        மாறி மாற்ற பழைய. வேறு. வேற. தவறு புது maari maaritt pazhaya. vera. pudhu""",
    "SAME": "same. right. correct. fine. easy. wahi. wohi. sahi. badalna. change. वही. सही. बदलना. அதே. சரி மாத்த adhe. sari. maatha",
    "PRICE": """price. cost. costs. costly expensive rate. fee. fees. charge. charges. deal. extra. mehnga mehenga daam. dam. zyada. jyada. महंगा महँगा दाम. कीमत. ज़्यादा. ज्यादा. एक्स्ट्रा சலுகை விலை அதிகம் ஜாஸ்தி
        vilai. adhigam. jaasthi. jasthi. rate.""",
    "LOWER": """less. lower. reduce reduc bring. down. drop. kam. adjust ghata कम. एडजस्ट घटा குறை கம்மி kurai korach koranj milega. मिलेगा. give. get. too. bahut. बहुत. ரொம்ப. romba. any. ஏதாவது iruk இருக்""",
    "GIVEMONEY": "back. lautao. lauta wapas. लौटा वापस. திருப்பி திரும்ப thiruppi thirumba",
    "PERSON": """someone. somebody. anyone. person. employee. staff. team. senior. boss. banda. bande. aadmi. admi. bade. insaan. log. आदमी. इंसान. बड़े. बंदा. टीम மேனேஜர் ஆள். நபர டீம் aal. manager. nabar""",
    "REAL": "real. actual. asli. असली. உண்மை unmai",
    "TALK": "talk. speak chat. line. through. baat. phone. call. reach. there. बात. फोन. பேச pesa pesan இருக்கீங் irukeeng",
    "YOUR": "your. apna. apni. aapka. unga. ungal. अपना. अपनी. आपका. உங்க",
    "GIVE": "give. share. do. de. dijiye. दो. दीजिए. குடு கொடு kudu kodu",
    "ARRIVED": """reached. came. arrived. handed. aaya. aagaya. வந்தாச்சு வந்திடுச்சு வந்துடுச்சு vandhach vanthach vandhuduch vandhiduch vandhidich குடுத்துட்டா கொடுத்துட்டா kuduthut""",
    "GOTBY": """took. collected. received. have. le. liya. aa. gaya. chuka. ले. लिया. आ. गया. चुका. வாங்கிக்கொ வாங்கிட்டா vaangitt""",
    "FAMILY": "wife. husband. father. mother. brother. sister. papa. mummy. bhai. biwi. pati. didi. son. daughter. hands. courier guard. neighbour पापा. मम्मी. भाई. पत्नी. घर. वालों. कूरियर அப்பா அம்மா அண்ண கூரியர appa. amma. courier",
    "PASTDAY": "yesterday. morning. kal. already. pehle. कल. पहले. நேற்று நேத்த ஏற்கனவே nethu nethe",
    "BROKEN": """torn. empty. open. opened. leaking quality. chose. phata. fata. khula. khuli. gharab. khali. फटा. फटी. खुला. खाली. रंग. கிழி திறந்து ஓபன் kizhi""",
    "BUSY": """meeting. busy. driving. decide. calendar. soon. later. tonight. puch puchna pooch pooch. sochna. der. batata. batati. bataunga. मीटिंग. देर. पूछ बताऊ बताता. बताती. மீட்டிங கழிச்சு கேட்டு
        சொல்றேன் சொல்கிறேன் solren solre kazhich kettu""",
    "GETBACK": "get. back. check. ask.",
    "AGAIN": """again. more. another-try attempt retry. waiting. wait. intezaar intezar aur. baar. dobara. phir. इंतज़ार इंतजार एक. बार. और. फिर. இன்னொரு மீண்டும் மறுபடி காத்திரு innoru marubadi kaathu""",
    "COME": """come. bring. get. aa. aao. aaiye. aaiyega. jaiye. jao. make. it. आ. आइए. जाइए. आओ. வாங்க. வாருங்க வந்து vaanga. vanga. panren""",
    "INSULT": """disgust horribl terribl awful shame. shameless cheat cheater ghatiya. sharam. loot fraud. liar scoundrel घटिया. शर्म. लुटेर धोखे கேவல ஏமாத்து ஏமாற்று வெட்க மோசம் emathu mosam. kevalam""",
    "INSIDE": "inside. content website. site. contains. andar. isme. kahan. kahaan. yaad. remember. इसमें. अंदर. याद. कहाँ. வெப்சைட் இதுல உள்ள idhula ulla.",
    "WHERE": "long. date. expected. hub. left. kidhar. samay. time. किधर. समय. நேரம் neram. எங்க enga.",
    "SOURCE": "genuine. machine. asli. how. epdi. kahan. mila. असली. மशीन कहाँ. मिला. எப்படி கிடைச்ச kedach kidaich",
    "CHITCHAT": """ticket. maths. math. funny. cook. dinner. film. movie. padam. kadhai. petrol. won. टिकट. फिल्म. டிக்கெட் படம். கதை cricket""",
}


def _compile(words: str) -> re.Pattern:
    alts = [re.escape(w[:-1]) + rf"(?![\w{DEV}{TAM}])" if w.endswith(".") else re.escape(w) for w in sorted(set(words.split()), key=len, reverse=True)]
    return re.compile(rf"(?<![\w{DEV}{TAM}'])(?:{'|'.join(alts)})")


PARCEL = r"\b(?:parcel|order|package|item|this|saa?maa?n|idhu|yeh|ye)\b|पार्सल|ऑर्डर|सामान|பார்சல்|ஆர்டர்|பொருள்|இது"
PATTERNS = {name: _compile(words) for name, words in WORDS.items()}
# Tamil puts "don't" on the end of the verb: அனுப்பாதீங்க, pannadheenga.
DONT_TA = re.compile(rf"[{TAM}]+ாதீ(?:ங்க|ர்கள்)|\w+a+d+h?(?:ee|i)nga\b|\w+a+th(?:ee|i)nga\b")


# "पहुँच" is also in "I reach home at 8", "when will it reach" and "deliver it tomorrow",
# so only the finished form counts as arrived.
REACHED_HI = re.compile(r"(?:पहु(?:ँ|ं)?च|pahu?n?ch)\s*(?:hi |ही )?(?:गया|गयी|गई|चुका|चुकी|gaya|gayi|gya|chuka|chuki)")
# The customer reached somewhere, not the parcel.
I_REACHED = re.compile(r"\b(?:i|i've|we)\b(?: \w+){0,2} (?:reached|came|arrived)|(?:reached|came|arrived) (?:back )?home|"
                       r"(?:ghar|घर|office|ऑफिस)\s.{0,12}(?:pahu?n?ch|पहु(?:ँ|ं)?च)\s*(?:gaya|gayi|gya|गया|गयी|गई)\s*(?:hu|hoo|हूँ|हूं)")


def concepts(t: str) -> set[str]:
    found = {name for name, pat in PATTERNS.items() if pat.search(t)}
    if DONT_TA.search(t):
        found |= {"NOT", "DONT"}
    if re.search(r"(?<![\w])(?:don't|dont|mat|no more|no further)(?![\w])|(?<![\u0900-\u097F])मत(?![\u0900-\u097F])|வேண்டாம்|vendam", t):
        found.add("DONT")
    return found


def near(t: str, a: str, b: str, words: int = 4) -> bool:
    """Both concepts in one clause, a few words apart. "I need it, don't delay" is not "don't need"."""
    for clause in re.split(r"[,.;!?।\n]+|\b(?:but|so|because|lekin|par)\b", t):
        for m in PATTERNS[a].finditer(clause):
            for n in PATTERNS[b].finditer(clause):
                between = clause[min(m.end(), n.end()):max(m.start(), n.start())]
                if len(between.split()) <= words:
                    return True
    return False


def read(t: str) -> str | None:
    """The intent, or None. `t` is text cleaned by nlu.norm() and spelling.repair()."""
    c = concepts(t)
    has = lambda *names: all(n in c for n in names)  # noqa: E731
    any_ = lambda *names: any(n in c for n in names)  # noqa: E731

    # Staying silent when asked comes first. A missing message ("no message came") is not a request to stop.
    if has("MESSAGE") and (has("END") or has("DONT") or has("NOT", "NEED")):
        return "stop"
    if has("NUMBER") and ((has("END") and any_("LIST", "MINE", "YOUR")) or (has("DONT") and re.search(r"bhej|send|भेज|அனுப்ப|anup", t))):
        return "stop"
    if re.search(r"\bhear (?:any\w* )?(?:more )?from\b", t) and has("NOT") or re.search(r"\bremove me\b", t):
        return "stop"
    if re.search(r"any ?more of (?:these|this|them)|அனுப்ப(?:ுறத|ுவத)\S*.*நிறுத்|anupp?(?:ra|u)\w*.*niruth", t):
        return "stop"

    if re.search(r"decided against|(?:ship|send|give|take) (?:it|this|the \w+) back", t):
        return "cancel"
    if has("PLACE") and has("NOT") and re.search(r"kuch nahi|कुछ नहीं|edhuvum|எதுவும்|nothing", t):
        return "address_ok"
    if has("PLACE", "NOT") and re.search(r"not (?:right|correct)|(?:sahi|theek) nahi|(?:सही|ठीक) नहीं|சரியில்ல|சரி இல்ல", t):
        return "address_bad"

    if has("INSULT"):
        return "abuse"
    if has("CHITCHAT") and not any_("THING"):
        return "off_topic"

    # Money that has already moved, before money still to come.
    if has("TAKEN") and any_("MONEY", "ACCOUNT") and any_("ACCOUNT", "PASTDAY", "MONEY") and not has("NOT"):
        return "paid"
    if has("GIVEMONEY", "MONEY"):
        return "promise"
    if has("PRICE", "LOWER") or (has("LOWER") and re.search(r"\breduce|\bless\b|குறைங்க|korach", t)) or re.search(r"what (?:do|will) i get if", t):
        return "promise"

    if has("BROKEN") and not has("PLACE") and (not re.search(r"\bopen", t) or re.search(r"box|packet|parcel|seal|dabba|cover", t)):
        return "product"
    if (any_("ARRIVED") or REACHED_HI.search(t)) and not I_REACHED.search(t) and not any_("NOT", "MOVED") and not re.search(r"\b(?:you|agent|boy|guy|nobody) (?:came|arrived|reached)|(?:boy|courier|agent|guy|wala|bhaiya)\b.{0,12}(?:aaya|came|reached)|(?:वाला|बॉय|कूरियर)\s.{0,8}आया|கூரியர்\S* வந்த", t):
        return "received"
    if has("FAMILY", "GOTBY") and any_("PASTDAY", "THING", "GOTBY") and not has("NOT") and re.search(r"took|collected|received|handed|\ble li|\baa (?:gaya|chuka)|आ (?:गया|चुका)|ले लि|வாங்கி", t):
        return "received"
    if re.search(r"(?:have|got) it\b.*\bhands?\b", t):
        return "received"

    if has("PERSON") and any_("REAL", "TALK") or has("YOUR", "NUMBER", "GIVE") or re.search(r"கோ?ई है क्या|koi hai kya", t):
        return "human"
    if has("SOURCE") and (has("NUMBER") or any_("MESSAGE") or re.search(r"machine|genuine|असली|contact", t)):
        return "who"

    if re.search(r"some other way|where to pay|how (?:do|can) i pay|(?:dusra|दूसरा|doosra|koi aur) (?:tarika|तरीका)", t):
        return "prepaid"
    if has("DIGITAL") and any_("PAYVERB", "MONEY") and not re.search(r"only notes|no apps?\b", t):
        return "prepaid"
    if has("BUSY") or re.search(r"get back\b|can't talk|cant talk", t):
        return "later"

    # Not mine, not wanted, bought elsewhere, give it back.
    said_no = has("NOT")
    if near(t, "NOT", "BUY") or (near(t, "NOT", "MINE") and not any_("NEED", "TAKE", "PLACE", "NUMBER", "MONEY") and re.search(PARCEL, t)) or \
            (has("ANYONE_ELSE") and any_("THING", "BUY") and (said_no or re.search(r"होगा|hoga|used my|who ordered|யாருடை|பொட்டிரு", t))) or \
            re.search(r"no idea about|(?:किसी|kisi) (?:और|aur) (?:का|ka)|யாருடைய|yaaro thappa", t):
        return "never_ordered"
    if has("BUY", "ELSEWHERE") or (has("ELSEWHERE") and re.search(r"\bgot (?:one|it|another)|le liya|ले लिया|வாங்கி|vaangi", t)):
        return "cancel"
    if near(t, "NOT", "NEED") and not any_("MONEY", "PLACE", "MESSAGE"):
        return "cancel"
    if near(t, "NOT", "TAKE") and not any_("MONEY", "PLACE"):
        return "cancel"
    if has("GIVEBACK") and any_("THING", "SENDER") and not said_no and not re.search(r"\baa ?ja|आ जा|aao|come back", t):
        return "cancel"
    if re.search(r"rehne d|रहने द|\bdon'?t come|\bchhod do|छोड़ दो|decided against|not required|விட்டுடுங்க|vittudunga|order (?:hata|dropped)|forget it|over,? keep it", t):
        return "cancel"

    if has("PLACE", "SAME") and (said_no or re.search(r"same|right|correct|वही|सही|wahi|sahi|அதே|adhe|easy", t)) and not has("MOVED"):
        return "address_ok"
    if has("PLACE", "MOVED") and not re.search(r"\b(?:morning|evening|tomorrow|kal)\b", t):
        return "address_bad"
    if has("PLACE") and re.search(r"\binstead\b|(?:send|deliver|bring) (?:it |this )?(?:to|at) (?:my|the)|office (?:mein|me|pe|par)\b(?! (?:rah|hu|ho|tha|thi))|ऑफिस (?:पर|में)(?! (?:रह|हू|हो|था|थी))|ஆபீஸுக்கு", t):
        return "address_bad"
    if re.search(r"details? .*(?:right|correct|sahi)|जानकारी सही|விவரம\S* சரி", t):
        return "address_ok"

    if has("MONEY") and any_("HOLD", "GAVE") and not said_no:
        return "cash"
    if has("MONEY") and re.search(r"only notes|note", t):
        return "cash"
    if has("INSIDE") and not any_("PLACE"):
        return "order"
    if has("WHERE") and not any_("MONEY", "NOT"):
        return "when"
    if has("TAKE") and not said_no or has("WILLING", "TAKE") or has("AGAIN", "COME") or \
            re.search(r"waiting for|intez|इंतज|காத்திரு|\bwait pan|like to have it|get it to me|பார்சல் வேணும்", t):
        return "want"
    return None

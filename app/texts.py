"""Every sentence a customer can receive. Nothing here is generated.

Rules for this file: no refund, discount or free delivery is ever offered, and nothing is
called booked, updated or cancelled until the TMS has accepted it.
"""
from datetime import date

EN, HG, HI, TA = "en", "hinglish", "hi", "ta"

T: dict[str, dict[str, str]] = {
    # ---- openers
    "greet_warm": {
        EN: "Hi {name}, this is Dellivery with your {brand} order ({item}, {amount}).",
        HG: "Hi {name}, main Dellivery se hoon, aapke {brand} order ({item}, {amount}) ke baare mein.",
        HI: "नमस्ते {name}, मैं Dellivery से हूँ, आपके {brand} ऑर्डर ({item}, {amount}) के बारे में।",
        TA: "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் ({item}, {amount}) பற்றி Dellivery-இல் இருந்து பேசுகிறோம்."},
    "greet_casual": {
        EN: "Hey {name}! Dellivery here with your {brand} order ({item}, {amount}).",
        HG: "Hey {name}! Dellivery se, aapke {brand} order ({item}, {amount}) ke liye.",
        HI: "हेलो {name}! Dellivery से, आपके {brand} ऑर्डर ({item}, {amount}) के लिए।",
        TA: "ஹாய் {name}! உங்கள் {brand} ஆர்டர் ({item}, {amount}) பற்றி Dellivery."},
    "greet_formal": {
        EN: "Dear {name}, this is Dellivery regarding your {brand} order ({item}, {amount}).",
        HG: "Namaste {name} ji, Dellivery ki taraf se, aapke {brand} order ({item}, {amount}) ke baare mein.",
        HI: "नमस्कार {name} जी, Dellivery की ओर से, आपके {brand} ऑर्डर ({item}, {amount}) के संबंध में।",
        TA: "வணக்கம் {name} அவர்களே, உங்கள் {brand} ஆர்டர் ({item}, {amount}) தொடர்பாக Dellivery."},
    "open_unreachable": {
        EN: "We came to deliver it but could not reach you. Which day and time should we come again? For example, \"tomorrow evening\".",
        HG: "Hum deliver karne aaye the par aapse baat nahi ho payi. Dobara kis din aur kis time aayein? Jaise \"kal shaam\".",
        HI: "हम डिलीवरी के लिए आए थे, पर आपसे संपर्क नहीं हो पाया। दोबारा किस दिन और किस समय आएँ? जैसे \"कल शाम\"।",
        TA: "டெலிவரிக்கு வந்தோம், ஆனால் உங்களைத் தொடர்பு கொள்ள முடியவில்லை. மீண்டும் எந்த நாள், எந்த நேரம் வரலாம்? உதாரணம்: \"நாளை மாலை\"."},
    "open_future": {
        EN: "You asked us to come later. Which day and time suits you? For example, \"tomorrow evening\".",
        HG: "Aapne baad mein aane ko kaha tha. Kaunsa din aur time theek rahega? Jaise \"kal shaam\".",
        HI: "आपने बाद में आने को कहा था। कौन सा दिन और समय ठीक रहेगा? जैसे \"कल शाम\"।",
        TA: "பிறகு வரச் சொன்னீர்கள். எந்த நாள், எந்த நேரம் வசதியாக இருக்கும்? உதாரணம்: \"நாளை மாலை\"."},
    "open_address_house": {
        EN: "We could not deliver because the house number is missing. Please send your full address with house number, a landmark and the pincode.",
        HG: "Address mein ghar ka number nahi tha, isliye deliver nahi ho paya. Ghar ke number, landmark aur pincode ke saath poora address bhej dijiye.",
        HI: "पते में मकान नंबर नहीं था, इसलिए डिलीवरी नहीं हो पाई। कृपया मकान नंबर, लैंडमार्क और पिनकोड के साथ पूरा पता भेजें।",
        TA: "முகவரியில் வீட்டு எண் இல்லாததால் டெலிவரி செய்ய முடியவில்லை. வீட்டு எண், அருகிலுள்ள அடையாளம், பின்கோடு உடன் முழு முகவரியை அனுப்புங்கள்."},
    "open_address_pin": {
        EN: "We could not deliver because the pincode does not match the address. Please send your full address with house number, a landmark and the right pincode.",
        HG: "Pincode address se match nahi ho raha, isliye deliver nahi ho paya. Ghar ke number, landmark aur sahi pincode ke saath poora address bhej dijiye.",
        HI: "पिनकोड पते से मेल नहीं खा रहा, इसलिए डिलीवरी नहीं हो पाई। कृपया मकान नंबर, लैंडमार्क और सही पिनकोड के साथ पूरा पता भेजें।",
        TA: "பின்கோடு முகவரியுடன் பொருந்தவில்லை, அதனால் டெலிவரி செய்ய முடியவில்லை. வீட்டு எண், அருகிலுள்ள அடையாளம், சரியான பின்கோடு உடன் முழு முகவரியை அனுப்புங்கள்."},
    "open_address_landmark": {
        EN: "Our courier could not find your address. Please send a nearby landmark, or your full address with house number, landmark and pincode.",
        HG: "Courier ko aapka address nahi mila. Paas ka koi landmark bhej dijiye, ya ghar ke number, landmark aur pincode ke saath poora address.",
        HI: "कूरियर को आपका पता नहीं मिला। कृपया पास का कोई लैंडमार्क भेजें, या मकान नंबर, लैंडमार्क और पिनकोड के साथ पूरा पता।",
        TA: "கூரியரால் உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. அருகிலுள்ள அடையாளத்தை அனுப்புங்கள், அல்லது வீட்டு எண், அடையாளம், பின்கோடு உடன் முழு முகவரியை அனுப்புங்கள்."},
    "open_refused": {
        EN: "It was marked as refused at the door. Would you like us to deliver it again, or send it back to the brand?",
        HG: "Yeh darwaze par refuse mark hua hai. Kya hum dobara deliver karein, ya brand ko wapas bhej dein?",
        HI: "इसे दरवाज़े पर लेने से मना किया गया, ऐसा दर्ज है। क्या हम दोबारा डिलीवर करें, या ब्रांड को वापस भेज दें?",
        TA: "வாசலில் மறுக்கப்பட்டதாகப் பதிவாகியுள்ளது. மீண்டும் டெலிவரி செய்யவா, அல்லது பிராண்டுக்குத் திருப்பி அனுப்பவா?"},
    "open_not_ordered": {
        EN: "Our courier was told this was not ordered. If someone at home did order it, we can deliver it again. If not, we will send it back. Which should we do?",
        HG: "Courier ko bataya gaya ki yeh order nahi kiya tha. Agar ghar mein kisi ne order kiya ho to hum dobara deliver kar dete hain, warna wapas bhej denge. Kya karein?",
        HI: "कूरियर को बताया गया कि यह ऑर्डर नहीं किया गया था। अगर घर में किसी ने किया हो तो हम दोबारा डिलीवर कर सकते हैं, नहीं तो वापस भेज देंगे। क्या करें?",
        TA: "இது ஆர்டர் செய்யப்படவில்லை என்று கூரியரிடம் சொல்லப்பட்டது. வீட்டில் யாராவது ஆர்டர் செய்திருந்தால் மீண்டும் டெலிவரி செய்கிறோம், இல்லையென்றால் திருப்பி அனுப்புகிறோம். என்ன செய்யலாம்?"},
    "open_cod": {
        EN: "The cash was not ready last time. You can pay online instead, or keep cash ready and tell us which day and time to come. Which do you prefer?",
        HG: "Pichhli baar cash ready nahi tha. Aap online pay kar sakte hain, ya cash ready rakhein aur bata dein kis din aur time aayein. Kya theek rahega?",
        HI: "पिछली बार नकद तैयार नहीं था। आप ऑनलाइन भुगतान कर सकते हैं, या नकद तैयार रखें और बताएँ कि किस दिन और समय आएँ। क्या ठीक रहेगा?",
        TA: "கடந்த முறை பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்தலாம், அல்லது பணத்தைத் தயாராக வைத்து எந்த நாள், எந்த நேரம் வரலாம் என்று சொல்லுங்கள். எது வசதி?"},
    "stop_line": {
        EN: "Reply STOP to get no more messages.", HG: "Message band karne ke liye STOP likhein.",
        HI: "संदेश बंद करने के लिए STOP लिखें।", TA: "செய்திகளை நிறுத்த STOP என்று அனுப்புங்கள்."},
    "lang_line": {EN: "आप हिंदी में भी लिख सकते हैं। தமிழிலும் எழுதலாம்."},

    # ---- questions
    "ask_when": {
        EN: "Which day and time should we come? For example, \"tomorrow evening\".",
        HG: "Kis din aur kis time aayein? Jaise \"kal shaam\".",
        HI: "किस दिन और किस समय आएँ? जैसे \"कल शाम\"।",
        TA: "எந்த நாள், எந்த நேரம் வரலாம்? உதாரணம்: \"நாளை மாலை\"."},
    "ask_day": {
        EN: "Which day should we come in the {slot}? We can come from today up to {last}, except Sunday.",
        HG: "{slot} mein kis din aayein? Aaj se {last} tak aa sakte hain, Sunday chhod kar.",
        HI: "{slot} में किस दिन आएँ? आज से {last} तक आ सकते हैं, रविवार छोड़कर।",
        TA: "{slot} எந்த நாள் வரலாம்? இன்று முதல் {last} வரை வரலாம், ஞாயிறு தவிர."},
    "ask_slot": {
        EN: "What time on {day}: morning, afternoon or evening?",
        HG: "{day} ko kis time: subah, dopahar ya shaam?",
        HI: "{day} को किस समय: सुबह, दोपहर या शाम?",
        TA: "{day} எந்த நேரம்: காலை, மதியம் அல்லது மாலை?"},
    "sunday": {
        EN: "We do not deliver on Sundays. Would {day} work instead?",
        HG: "Sunday ko delivery nahi hoti. Kya {day} theek rahega?",
        HI: "रविवार को डिलीवरी नहीं होती। क्या {day} ठीक रहेगा?",
        TA: "ஞாயிற்றுக்கிழமை டெலிவரி இல்லை. அதற்குப் பதிலாக {day} சரியா?"},
    "too_far": {
        EN: "We can only book up to {last}. Would {day} work?",
        HG: "Hum sirf {last} tak book kar sakte hain. Kya {day} theek rahega?",
        HI: "हम केवल {last} तक बुक कर सकते हैं। क्या {day} ठीक रहेगा?",
        TA: "{last} வரை மட்டுமே பதிவு செய்ய முடியும். {day} சரியா?"},
    "past_slot": {
        EN: "That time has already passed. Would {day} work?",
        HG: "Woh time nikal chuka hai. Kya {day} theek rahega?",
        HI: "वह समय निकल चुका है। क्या {day} ठीक रहेगा?",
        TA: "அந்த நேரம் கடந்துவிட்டது. {day} சரியா?"},
    "ask_address": {
        EN: "Please send your full address with house number, a landmark and the pincode.",
        HG: "Ghar ke number, landmark aur pincode ke saath poora address bhej dijiye.",
        HI: "कृपया मकान नंबर, लैंडमार्क और पिनकोड के साथ पूरा पता भेजें।",
        TA: "வீட்டு எண், அருகிலுள்ள அடையாளம், பின்கோடு உடன் முழு முகவரியை அனுப்புங்கள்."},
    "ask_line1": {
        EN: "Thanks. What is the house or flat number, and the street or area?",
        HG: "Thanks. Ghar ya flat ka number aur gali ya area bata dijiye.",
        HI: "धन्यवाद। मकान या फ्लैट नंबर और गली या इलाका बता दीजिए।",
        TA: "நன்றி. வீட்டு எண், தெரு அல்லது பகுதியைச் சொல்லுங்கள்."},
    "ask_landmark": {
        EN: "Thanks. Is there a landmark nearby, such as a shop, school or temple?",
        HG: "Thanks. Paas mein koi landmark hai, jaise dukaan, school ya mandir?",
        HI: "धन्यवाद। पास में कोई लैंडमार्क है, जैसे दुकान, स्कूल या मंदिर?",
        TA: "நன்றி. அருகில் கடை, பள்ளி, கோவில் போன்ற அடையாளம் ஏதாவது உள்ளதா?"},
    "name_landmark": {
        EN: "What is it called? For example, \"near SBI ATM\".",
        HG: "Uska naam kya hai? Jaise \"SBI ATM ke paas\".",
        HI: "उसका नाम क्या है? जैसे \"SBI ATM के पास\"।",
        TA: "அதன் பெயர் என்ன? உதாரணம்: \"SBI ATM அருகில்\"."},
    "ask_pincode": {
        EN: "Thanks. What is the 6-digit pincode?", HG: "Thanks. 6 digit ka pincode kya hai?",
        HI: "धन्यवाद। 6 अंकों का पिनकोड क्या है?", TA: "நன்றி. 6 இலக்க பின்கோடு என்ன?"},
    "bad_pincode": {
        EN: "{pin} is not a valid pincode, it needs 6 digits. Could you check and send it again?",
        HG: "{pin} sahi pincode nahi hai, 6 digit chahiye. Check karke dobara bhej dijiye.",
        HI: "{pin} सही पिनकोड नहीं है, 6 अंक चाहिए। कृपया जाँचकर दोबारा भेजें।",
        TA: "{pin} சரியான பின்கோடு அல்ல, 6 இலக்கங்கள் வேண்டும். சரிபார்த்து மீண்டும் அனுப்புங்கள்."},
    "unserviceable": {
        EN: "We do not deliver to pincode {pin}. Could you check it, or send another address we can deliver to?",
        HG: "Pincode {pin} par hum deliver nahi karte. Ek baar check kar lijiye, ya koi aur address bhej dijiye.",
        HI: "पिनकोड {pin} पर हम डिलीवरी नहीं करते। कृपया एक बार जाँच लें, या कोई दूसरा पता भेजें।",
        TA: "{pin} பின்கோடுக்கு நாங்கள் டெலிவரி செய்வதில்லை. சரிபார்க்கவும், அல்லது வேறு முகவரி அனுப்புங்கள்."},
    "choice": {
        EN: "Should we deliver it again, or send it back?", HG: "Dobara deliver karein, ya wapas bhej dein?",
        HI: "दोबारा डिलीवर करें, या वापस भेज दें?", TA: "மீண்டும் டெலிவரி செய்யவா, அல்லது திருப்பி அனுப்பவா?"},
    "ask_change": {
        EN: "No problem. What should I change?", HG: "Koi baat nahi. Kya badalna hai?",
        HI: "कोई बात नहीं। क्या बदलना है?", TA: "பரவாயில்லை. எதை மாற்ற வேண்டும்?"},

    # ---- when a message is not clear: numbers work in any language and on any phone
    "menu": {
        EN: "Reply with a number:\n1. Deliver it again\n2. Change the address\n3. Pay online\n4. Send it back\n5. Talk to a person",
        HG: "Number bhej dijiye:\n1. Dobara deliver karo\n2. Address badalna hai\n3. Online pay karna hai\n4. Wapas bhej do\n5. Kisi se baat karni hai",
        HI: "एक नंबर भेजें:\n1. दोबारा डिलीवर करें\n2. पता बदलना है\n3. ऑनलाइन भुगतान करना है\n4. वापस भेज दो\n5. किसी से बात करनी है",
        TA: "ஒரு எண்ணை அனுப்புங்கள்:\n1. மீண்டும் டெலிவரி வேண்டும்\n2. முகவரி மாற்ற வேண்டும்\n3. ஆன்லைனில் செலுத்துகிறேன்\n4. திருப்பி அனுப்புங்கள்\n5. ஒருவரிடம் பேச வேண்டும்"},
    # ---- buttons in the web chat. Pressing one sends its text, so each must read back as what it says.
    "q_yes": {EN: "Yes", HG: "Haan", HI: "हाँ", TA: "ஆம்"},
    "q_no": {EN: "No, change it", HG: "Nahi, badalna hai", HI: "नहीं, बदलना है", TA: "இல்லை, மாற்ற வேண்டும்"},
    "q_other": {EN: "Another day", HG: "Koi aur din", HI: "कोई और दिन", TA: "வேறு நாள்"},
    "q_no_landmark": {EN: "No landmark", HG: "Koi landmark nahi", HI: "कोई लैंडमार्क नहीं", TA: "இல்லை"},

    # ---- read back before any write
    "c_reattempt": {
        EN: "Delivery on {day}, {slot}", HG: "Delivery {day}, {slot}",
        HI: "डिलीवरी {day}, {slot}", TA: "டெலிவரி {day}, {slot}"},
    "c_address": {
        EN: "New address: {line1}, {landmark}{city} {pincode}", HG: "Naya address: {line1}, {landmark}{city} {pincode}",
        HI: "नया पता: {line1}, {landmark}{city} {pincode}", TA: "புதிய முகவரி: {line1}, {landmark}{city} {pincode}"},
    "landmark_part": {EN: "landmark {x}, ", HG: "landmark {x}, ", HI: "लैंडमार्क {x}, ", TA: "அடையாளம் {x}, "},
    "c_prepaid": {
        EN: "Pay {amount} online instead of cash. You will get the payment link once this is changed",
        HG: "Cash ki jagah {amount} online payment. Change hone ke baad payment link aayega",
        HI: "नकद की जगह {amount} ऑनलाइन भुगतान। बदलने के बाद भुगतान लिंक आएगा",
        TA: "பணத்திற்குப் பதிலாக {amount} ஆன்லைனில் செலுத்துதல். மாற்றியதும் கட்டண இணைப்பு வரும்"},
    "c_rto": {
        EN: "Cancel the delivery and send the parcel back to {brand}", HG: "Delivery cancel karke parcel {brand} ko wapas bhejna",
        HI: "डिलीवरी रद्द करके पार्सल {brand} को वापस भेजना", TA: "டெலிவரியை ரத்து செய்து பார்சலை {brand}-க்கு திருப்பி அனுப்புதல்"},
    "confirm_head": {EN: "Please check:", HG: "Ek baar check kar lijiye:", HI: "कृपया जाँच लें:", TA: "சரிபார்க்கவும்:"},
    "confirm_tail": {
        EN: "Is this correct? Reply YES, or tell me what to change.", HG: "Sahi hai? HAAN likhein, ya batayein kya badalna hai.",
        HI: "क्या यह सही है? हाँ लिखें, या बताएँ क्या बदलना है।", TA: "இது சரியா? ஆம் என்று அனுப்புங்கள், அல்லது எதை மாற்ற வேண்டும் என்று சொல்லுங்கள்."},

    # ---- after the TMS accepted it
    "d_reattempt": {
        EN: "Done. Your delivery is booked for {day}, {slot}. Please keep your phone on.",
        HG: "Ho gaya. Aapki delivery {day}, {slot} ke liye book hai. Phone on rakhiyega.",
        HI: "हो गया। आपकी डिलीवरी {day}, {slot} के लिए बुक है। कृपया फ़ोन चालू रखें।",
        TA: "முடிந்தது. உங்கள் டெலிவரி {day}, {slot} பதிவு செய்யப்பட்டது. போனை ஆன் செய்து வைத்திருங்கள்."},
    "d_address": {
        EN: "Done. Your address is updated and the courier will see it.",
        HG: "Ho gaya. Address update ho gaya hai, courier ko dikh jayega.",
        HI: "हो गया। आपका पता अपडेट हो गया है और कूरियर को दिख जाएगा।",
        TA: "முடிந்தது. உங்கள் முகவரி மாற்றப்பட்டது, கூரியருக்குத் தெரியும்."},
    "d_prepaid": {
        EN: "Done. Your order is now online payment. The payment link will come to you separately.",
        HG: "Ho gaya. Order ab online payment par hai. Payment link aapko alag se aayega.",
        HI: "हो गया। ऑर्डर अब ऑनलाइन भुगतान पर है। भुगतान लिंक आपको अलग से मिलेगा।",
        TA: "முடிந்தது. ஆர்டர் இப்போது ஆன்லைன் கட்டணம். கட்டண இணைப்பு தனியாக வரும்."},
    "d_rto": {
        EN: "Done. The delivery is cancelled and the parcel will go back to {brand}. Sorry for the trouble.",
        HG: "Ho gaya. Delivery cancel ho gayi hai aur parcel {brand} ko wapas jayega. Takleef ke liye maaf kijiye.",
        HI: "हो गया। डिलीवरी रद्द हो गई है और पार्सल {brand} को वापस जाएगा। असुविधा के लिए क्षमा करें।",
        TA: "முடிந்தது. டெலிவரி ரத்து செய்யப்பட்டது, பார்சல் {brand}-க்கு திரும்பிச் செல்லும். சிரமத்திற்கு மன்னிக்கவும்."},
    "offer_slot": {
        EN: "If you want a particular day, just tell me the day and time.", HG: "Agar koi khaas din chahiye to din aur time bata dijiye.",
        HI: "अगर कोई खास दिन चाहिए तो दिन और समय बता दें।", TA: "குறிப்பிட்ட நாள் வேண்டுமானால், நாளையும் நேரத்தையும் சொல்லுங்கள்."},
    "saving": {
        EN: "Thanks, I have noted this. It is still being saved, and I will confirm here once it is done.",
        HG: "Thanks, note kar liya hai. Abhi save ho raha hai, hote hi yahin confirm karunga.",
        HI: "धन्यवाद, मैंने नोट कर लिया है। अभी सेव हो रहा है, होते ही यहीं बताऊँगा।",
        TA: "நன்றி, குறித்துக்கொண்டேன். இன்னும் பதிவாகிக் கொண்டிருக்கிறது, முடிந்ததும் இங்கே உறுதி செய்கிறேன்."},
    "already_booked": {
        EN: "Your delivery is already booked for {day}, {slot}.", HG: "Aapki delivery pehle se {day}, {slot} ke liye book hai.",
        HI: "आपकी डिलीवरी पहले से {day}, {slot} के लिए बुक है।", TA: "உங்கள் டெலிவரி ஏற்கனவே {day}, {slot} பதிவாகியுள்ளது."},
    "all_set": {
        EN: "You are all set. Nothing more is needed.", HG: "Sab ho gaya hai, aur kuch karne ki zaroorat nahi.",
        HI: "सब हो गया है, और कुछ करने की ज़रूरत नहीं।", TA: "எல்லாம் முடிந்தது. வேறு எதுவும் தேவையில்லை."},

    # ---- edges
    "opted_out": {
        EN: "You will not get any more messages from us about deliveries. Sorry for the disturbance.",
        HG: "Ab aapko humari taraf se koi message nahi aayega. Takleef ke liye maaf kijiye.",
        HI: "अब आपको हमारी ओर से कोई संदेश नहीं आएगा। असुविधा के लिए क्षमा करें।",
        TA: "இனி எங்களிடமிருந்து எந்தச் செய்தியும் வராது. தொந்தரவுக்கு மன்னிக்கவும்."},
    "close_polite": {
        EN: "Sorry for the trouble. I will not take more of your time. If you need help with this parcel, reply here and our team will assist you.",
        HG: "Pareshani ke liye maaf kijiye. Aapka aur time nahi lunga. Parcel ke liye madad chahiye ho to yahan likh dijiye, humari team dekhegi.",
        HI: "परेशानी के लिए क्षमा करें। आपका और समय नहीं लूँगा। पार्सल के लिए मदद चाहिए तो यहाँ लिख दें, हमारी टीम देखेगी।",
        TA: "சிரமத்திற்கு மன்னிக்கவும். உங்கள் நேரத்தை இனி எடுக்க மாட்டேன். பார்சல் பற்றி உதவி வேண்டுமானால் இங்கே எழுதுங்கள், எங்கள் குழு உதவும்."},
    "no_promise": {
        EN: "I am not able to change the price or offer anything on it. I can only help with the delivery.",
        HG: "Main price mein koi badlav ya offer nahi de sakta. Sirf delivery mein madad kar sakta hoon.",
        HI: "मैं कीमत में कोई बदलाव या ऑफ़र नहीं दे सकता। केवल डिलीवरी में मदद कर सकता हूँ।",
        TA: "விலையில் மாற்றமோ சலுகையோ என்னால் தர முடியாது. டெலிவரிக்கு மட்டுமே உதவ முடியும்."},
    "redirect": {
        EN: "I can only help with this delivery.", HG: "Main sirf is delivery mein madad kar sakta hoon.",
        HI: "मैं केवल इस डिलीवरी में मदद कर सकता हूँ।", TA: "இந்த டெலிவரி பற்றி மட்டுமே என்னால் உதவ முடியும்."},
    "unclear": {
        EN: "Sorry, I did not get that.", HG: "Sorry, main samajh nahi paya.",
        HI: "माफ़ कीजिए, मैं समझ नहीं पाया।", TA: "மன்னிக்கவும், எனக்குப் புரியவில்லை."},
    "handoff": {
        EN: "I have passed this to our team. Someone will reply to you here.", HG: "Maine yeh humari team ko de diya hai. Koi aapko yahin reply karega.",
        HI: "मैंने यह हमारी टीम को दे दिया है। कोई आपको यहीं जवाब देगा।", TA: "இதை எங்கள் குழுவிடம் கொடுத்துள்ளேன். அவர்கள் இங்கே பதிலளிப்பார்கள்."},
    "later_ok": {
        EN: "Sure, take your time. Reply here with a day and time when you are ready.", HG: "Theek hai, aaram se. Jab ready hon to din aur time yahin bhej dijiye.",
        HI: "ठीक है, आराम से। जब तैयार हों तो दिन और समय यहीं भेज दें।", TA: "சரி, நிதானமாக. தயாரானதும் நாளையும் நேரத்தையும் இங்கே அனுப்புங்கள்."},
    "reminder": {
        EN: "A quick reminder about your {brand} parcel. It may be sent back if we do not hear from you.",
        HG: "Aapke {brand} parcel ke liye ek chhota reminder. Reply nahi aaya to parcel wapas ja sakta hai.",
        HI: "आपके {brand} पार्सल के लिए एक छोटा रिमाइंडर। जवाब नहीं मिला तो पार्सल वापस जा सकता है।",
        TA: "உங்கள் {brand} பார்சல் பற்றி ஒரு நினைவூட்டல். பதில் வரவில்லை என்றால் பார்சல் திரும்பிச் செல்லலாம்."},
    "not_allowed": {
        EN: "I cannot do that for this brand from here, so I have passed it to our team. Someone will reply to you here.",
        HG: "Is brand ke liye yeh main yahan se nahi kar sakta, isliye team ko de diya hai. Koi aapko yahin reply karega.",
        HI: "इस ब्रांड के लिए यह मैं यहाँ से नहीं कर सकता, इसलिए टीम को दे दिया है। कोई आपको यहीं जवाब देगा।",
        TA: "இந்த பிராண்டுக்கு இதை என்னால் செய்ய முடியாது, எனவே எங்கள் குழுவிடம் கொடுத்துள்ளேன். அவர்கள் இங்கே பதிலளிப்பார்கள்."},

    # ---- answers
    "i_who": {
        EN: "I am Dellivery's automated delivery assistant. I will never ask for an OTP, PIN or card number.",
        HG: "Main Dellivery ka automated delivery assistant hoon. Main kabhi OTP, PIN ya card number nahi maangta.",
        HI: "मैं Dellivery का ऑटोमेटेड डिलीवरी असिस्टेंट हूँ। मैं कभी OTP, PIN या कार्ड नंबर नहीं माँगता।",
        TA: "நான் Dellivery-இன் தானியங்கி டெலிவரி உதவியாளர். OTP, PIN, கார்டு எண் எதையும் ஒருபோதும் கேட்க மாட்டேன்."},
    "i_order": {
        EN: "It is your {brand} order: {item}, {amount}. Tracking number {awb}.", HG: "Yeh aapka {brand} order hai: {item}, {amount}. Tracking number {awb}.",
        HI: "यह आपका {brand} ऑर्डर है: {item}, {amount}। ट्रैकिंग नंबर {awb}।", TA: "இது உங்கள் {brand} ஆர்டர்: {item}, {amount}. டிராக்கிங் எண் {awb}."},
    "i_amount": {
        EN: "The amount to pay is {amount}.", HG: "Dena hai {amount}.", HI: "भुगतान की राशि {amount} है।", TA: "செலுத்த வேண்டிய தொகை {amount}."},
    "i_when": {
        EN: "The parcel is with our courier hub and is waiting for a new delivery day.", HG: "Parcel humare courier hub par hai aur naye delivery din ka intezaar hai.",
        HI: "पार्सल हमारे कूरियर हब पर है और नई डिलीवरी तारीख का इंतज़ार है।", TA: "பார்சல் எங்கள் கூரியர் மையத்தில் உள்ளது, புதிய டெலிவரி நாளுக்காகக் காத்திருக்கிறது."},
    "i_why": {
        EN: "The courier recorded: \"{remark}\".", HG: "Courier ne likha tha: \"{remark}\".",
        HI: "कूरियर ने यह दर्ज किया: \"{remark}\"।", TA: "கூரியர் பதிவு செய்தது: \"{remark}\"."},
}

SLOT = {
    "morning": {EN: "morning", HG: "subah", HI: "सुबह", TA: "காலை"},
    "afternoon": {EN: "afternoon", HG: "dopahar", HI: "दोपहर", TA: "மதியம்"},
    "evening": {EN: "evening", HG: "shaam", HI: "शाम", TA: "மாலை"},
}
_EN_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_EN_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DAYS = {EN: _EN_DAYS, HG: _EN_DAYS,
        HI: ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
        TA: ["திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி", "ஞாயிறு"]}
MONTHS = {EN: _EN_MONTHS, HG: _EN_MONTHS,
          HI: ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
          TA: ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"]}


def t(key: str, lang: str, **kw) -> str:
    entry = T[key]
    return entry.get(lang, entry[EN]).format(**kw)


def day_text(d: date, lang: str) -> str:
    return f"{DAYS[lang][d.weekday()]}, {d.day} {MONTHS[lang][d.month - 1]}"


def slot_text(slot: str, lang: str) -> str:
    return SLOT[slot][lang]

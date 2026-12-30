"""Authored customer copy; never translate user-supplied names, landmarks or operator text."""
from typing import Literal

Language = Literal["en", "hi", "hinglish"]

COPY = {
    "existing_pending": ("Your visit is reserved for {date} at {slot}, but not yet confirmed.", "{date} को {slot} का समय आपके लिए रखा है, अभी पुष्टि नहीं हुई है।", "Aapki visit {date} ko {slot} par reserved hai, abhi confirm nahi hui hai."),
    "existing_confirmed": ("Your visit is confirmed for {date} at {slot}.", "{date} को {slot} की आपकी विज़िट पक्की है।", "Aapki visit {date} ko {slot} par confirmed hai."),
    "existing_scheduled": ("Your visit is scheduled for {date} at {slot}.", "{date} को {slot} की आपकी विज़िट तय है।", "Aapki visit {date} ko {slot} par scheduled hai."),
    "none_booked": ("There is no active booking for this visit.", "इस विज़िट की कोई सक्रिय बुकिंग नहीं है।", "Is visit ki koi active booking nahi hai."),
    "unsupported_device": ("We don’t service {device}. Your reservation is for {booked}. Which appliance needs repair?", "हम {device} की मरम्मत नहीं करते। आपकी बुकिंग {booked} के लिए है। किस उपकरण की मरम्मत चाहिए?", "Hum {device} service nahi karte. Aapki booking {booked} ke liye hai. Kaunsa appliance repair karwana hai?"),
    "no_window": ("No eligible slot matches that time.", "उस समय कोई स्लॉट खाली नहीं है।", "Us time koi eligible slot khali nahi hai."),
    "available_info": ("Open hours: {slots}.", "खाली समय: {slots}।", "Available slots: {slots}."),
    "no_capacity": ("No eligible technician has a free hour tomorrow. Let me connect you to our team.", "कल योग्य तकनीशियन का कोई समय खाली नहीं है। मैं आपको टीम से जोड़ता हूँ।", "Kal qualified technician ka koi slot free nahi hai. Main team se connect karta hoon."),
    "no_matching": ("No eligible slot matches that time. Would you like to check other times?", "उस समय कोई स्लॉट खाली नहीं है। क्या दूसरे समय देखूँ?", "Us time koi eligible slot khali nahi hai. Doosre times check karun?"),
    "unchanged": ("I haven't cancelled or changed your visit.", "मैंने आपकी विज़िट रद्द या बदली नहीं है।", "Maine aapki visit cancel ya change nahi ki hai."),
    "greeting": ("Hello, this is Shramii. For tomorrow’s visit, press 1 to confirm, 2 to cancel or 3 to change the time.", "नमस्ते, मैं श्रमी से बोल रहा हूँ। कल की विज़िट पक्की करने के लिए 1, रद्द करने के लिए 2, या समय बदलने के लिए 3 दबाएँ।", "Namaste, Shramii se bol raha hoon. Kal ki visit confirm karne ke liye 1, cancel ke liye 2, ya time change ke liye 3 dabaiye."),
    "problem": ("What’s wrong with the appliance?", "उपकरण में क्या दिक्कत आ रही है?", "Appliance mein kya dikkat aa rahi hai?"),
    "appliance": ("Which appliance needs service?", "किस उपकरण की मरम्मत चाहिए?", "Kaunsa appliance repair karwana hai?"),
    "landmark": ("What landmark is near your address?", "आपके पते के पास कौन-सी पहचान वाली जगह है?", "Aapke address ke paas kaunsa landmark hai?"),
    "slot": ("Which one-hour slot would suit you?", "एक घंटे का कौन-सा समय आपके लिए ठीक रहेगा?", "Ek ghante ka kaunsa slot aapko suit karega?"),
    "invalid": ("Invalid choice. Please press 1, 2 or 3.", "यह विकल्प नहीं है। कृपया 1, 2 या 3 दबाएँ।", "Yeh option nahi hai. Please 1, 2 ya 3 dabaiye."),
    "available": ("Available tomorrow: {slots}. Which slot should I book?", "कल ये समय खाली हैं: {slots}। कौन-सा बुक करूँ?", "Kal ye slots available hain: {slots}. Kaunsa book karun?"),
    "full": ("That hour is full. Available: {slots}. Which would you like?", "वह समय भर गया है। ये खाली हैं: {slots}। कौन-सा ठीक रहेगा?", "Woh slot full hai. Ye available hain: {slots}. Kaunsa theek rahega?"),
    "choose": ("Please pick one of the offered hours.", "बताए गए समय में से एक चुनें।", "Bataye gaye slots mein se ek choose kijiye."),
    "ambiguous": ("What exact one-hour slot do you mean?", "एक घंटे का कौन-सा समय चाहिए?", "Kaunsa exact one-hour slot chahiye?"),
    "confirmed": ("Your visit is confirmed for {slots} tomorrow.", "कल की विज़िट {slots} के लिए पक्की है।", "Kal ki visit {slots} ke liye confirm hai."),
    "rescheduled": ("Your visit is rescheduled for {slots} tomorrow.", "आपकी विज़िट अब कल {slots} पर होगी।", "Aapki visit ab kal {slots} par hogi."),
    "cancelled": ("Your visit is cancelled.", "आपकी विज़िट रद्द हो गई है।", "Aapki visit cancel ho gayi hai."),
    "already": ("Your visit is already cancelled.", "आपकी विज़िट पहले ही रद्द हो चुकी है।", "Aapki visit pehle hi cancel ho chuki hai."),
    "optout": ("We will stop calling you. Your appointment is unchanged.", "अब हम आपको कॉल नहीं करेंगे। आपकी विज़िट नहीं बदली है।", "Ab hum aapko call nahi karenge. Aapki visit unchanged hai."),
    "handoff": ("Let me connect you to a person who can help.", "मैं आपको मदद के लिए हमारी टीम से जोड़ता हूँ।", "Main aapko help ke liye hamari team se connect karta hoon."),
    "unknown": ("I don’t have a verified answer. Let me connect you to our team.", "मेरे पास इसकी पक्की जानकारी नहीं है। मैं आपको हमारी टीम से जोड़ता हूँ।", "Mere paas iska verified answer nahi hai. Main aapko team se connect karta hoon."),
    "hazard": ("Stop using the appliance. Move away from smoke or fire. If in danger call emergency services. I’m connecting you to our team.", "उपकरण इस्तेमाल न करें। धुएँ या आग से दूर जाएँ। खतरा हो तो आपात सेवा को कॉल करें। मैं आपको हमारी टीम से जोड़ता हूँ।", "Appliance use mat kijiye. Dhuein ya aag se door jaiye. Khatra ho to emergency services ko call kijiye. Main team se connect karta hoon."),
    "topic": ("What would you like to change about your visit?", "आप अपनी विज़िट में क्या बदलना चाहते हैं?", "Aap apni visit mein kya change karna chahte hain?"),
    "respect": ("Please keep the conversation respectful. I’m ending the call. Your visit is unchanged.", "कृपया सम्मान से बात करें। कॉल समाप्त कर रहा हूँ। विज़िट नहीं बदली है।", "Please respect se baat kijiye. Call end kar raha hoon. Visit unchanged hai."),
    "feeclarify": ("Do you mean the inspection fee?", "क्या आप जाँच शुल्क की बात कर रहे हैं?", "Kya aap inspection fee ki baat kar rahe hain?"),
    "hangup": ("Call ended. No further booking changes were made.", "कॉल समाप्त हुई। बुकिंग में और बदलाव नहीं हुआ।", "Call end ho gayi. Booking mein aur koi change nahi hua."),
    "accept": ("Operator connected.", "ऑपरेटर जुड़ गए हैं।", "Operator connect ho gaye hain."),
    "decline": ("No operator connected. Your reservation is unchanged.", "ऑपरेटर नहीं जुड़ पाए। आपकी बुकिंग नहीं बदली है।", "Operator connect nahi ho paye. Booking unchanged hai."),
    "stoptransfer": ("Transfer cancelled. Your visit is unchanged.", "ट्रांसफ़र रद्द हुआ। आपकी विज़िट नहीं बदली है।", "Transfer cancel ho gaya. Aapki visit unchanged hai."),
    "checkslot": ("Should I book {slots} for tomorrow?", "क्या कल {slots} का समय बुक करूँ?", "Kal {slots} ka slot book kar doon?"),
    "cancelcheck": ("To cancel this visit, press 2. Otherwise, what would you like to change?", "विज़िट रद्द करने के लिए 2 दबाएँ। नहीं तो बताइए क्या बदलना है?", "Visit cancel karni hai toh 2 dabaiye. Nahi toh kya change karna hai?"),
}


def say(state, key, **values):
    index = {"en": 0, "hi": 1, "hinglish": 2}[state.get("language", "en")]
    return COPY[key][index].format(**values)


def next_question(state):
    for field, key in (("appliance", "appliance"), ("problem_description", "problem"),
                       ("customer_landmark", "landmark"), ("preferred_time_slot", "slot")):
        if not state.get(field):
            return say(state, key)
    return say(state, "topic")

# YouTube MCP Server — Requirements

## Original request (as given)

> MCP सर्वर चाहिए कनेक्टर कि मैं उसको क्लॉड पे कनेक्ट करूँ ना, तो वो मुझे मेरी नीश से रिलेटेड, जैसे मैं एचआर का चैनल बना रही हूँ, तो मैं उसको कनेक्ट करूँ तो मैं उससे पूछ लूँ कि भाई पाकिस्तान इस स्पेसिफिक ऑडियंस, कोई भी ऑडियंस हो सकती है, वो यूएस की भी ऑडियंस हो सकती है, लेकिन मैं उसमें ऑडियंस सेलेक्ट करूँ, उसको कीवर्ड दे दूँ और उसको बोलूँ फॉर एग्जाम्पल मेरा पाकिस्तानी एचआर रिक्रूटर का चैनल है, वट एवर द नेम इज, वो तुम जाओ और जाके सर्च करो यूट्यूब के ऊपर कि कौन सी ट्रेंड वीडियो चली है जिसमें बहुत वायरल कंटेंट गया है एचआर का और वो आउटलेयर परफॉर्म करी है।

## Summary (Roman Urdu)

Aik MCP server (connector) chahiye jo Claude se connect ho, aur:

1. **Niche select** ho sake — misaal ke taur par HR / recruiter channel.
2. **Audience / region select** ho sake — Pakistan, US, ya koi bhi mulk.
3. **Keywords** diye ja sakein — jaise "HR", "recruiter", "job interview tips".
4. Server YouTube par search kare aur batae ke us niche mein kaun si videos
   **trend / viral** hui hain.
5. Khaas tor par **outlier videos** dhoondhe — yani woh videos jinhon ne apne
   channel ke normal performance (subscribers ya average views) se kahin
   zyada perform kiya.

## Open questions

- Kya YouTube search ke liye auth token chahiye? → Sirf **API key** chahiye,
  OAuth token nahi (tafseel chat mein).

## Requirement 2: Keywords (as given)

> देखो, हमारा जो कीवर्ड होना चाहिए ना, वो ऐसा होना चाहिए कि पाकिस्तान में बंदा बैठा हुआ, जैसे ले-ऑफ्स हो रहे हैं बहुत ज़्यादा, तो बंदा कुछ ऐसा टाइप करे कि मैं अपनी सीवी कैसे अच्छे से बेहतर कर सकूँ या इंटरव्यू की प्रिपरेशन कैसे बेहतर कर सकूँ, तो वो उन टिप्स को वो बेसिकली कर रहा हूँ। लेना चाह रहा हूँ कि वो उसकी सीवी अच्छी बन सके, तो कुछ कीवर्ड कुछ ऐसा हो कि क्योंकि बंदा ये तो नहीं लिखेगा ना कि एचआर इंटरव्यू टिप्स या सीवी गाइडेंस, मतलब कुछ इस तरीके से हो कि वो ये चाह रहा हो कि उसकी सीवी उसकी बेहतर हो सके, या समझ रहे हो? जॉब मिल जॉब मिल सके, इसका फाइनल आउटपुट हो कि जॉब मिल सके। और उसमें कीवर्ड के अंदर पाकिस्तान का वर्ड यूज़ मत करना, हमने रीजन पाकिस्तान सेट करी तो काफ़ी है।

### Summary (Roman Urdu)
- Keywords **job dhoondne wale ki zubaan** mein hon, HR ki zubaan mein nahi. Log "HR interview tips" ya "CV guidance" nahi likhte, wo likhte hain "CV kaise banaye", "job kaise milegi".
- Pas-e-manzar: layoffs bohat ho rahe hain, log CV behtar karna aur interview ki tayari karna chahte hain.
- Aakhri maqsad: **job mil jaye**.
- Keywords mein **"Pakistan" ka lafz nahi**. Audience ke liye `region=PK` kaafi hai.
- Keyword list: KEYWORDS.md

## Requirement 3: Long-tail keywords, layoff aur AI ka daur (as given)

> ये कीवर्ड्स नहीं चलेंगे, ये ओल्ड कीवर्ड्स हैं। अब जो कीवर्ड्स चलेंगे पाकिस्तानी मार्केट को देखते हुए और ले ऑफ को देखते हुए, जो ऑडियंस आएगी वो ये टाइप करेगी कि अफेक्टिव रिज्यूमेस फॉर 2027। लॉन्ग कीवर्ड्स चलेंगे, जैसे कि अब थिंक अबाउट कि इंजीनियर ले ऑफ हो चुका है या ले ऑफ होने वाला है या उसका कोई दोस्त ले ऑफ हो गया है कंपनी के अंदर, तो वो यूट्यूब पे या टिकटॉक पे या कहीं पे भी क्या टाइप करेगा कि क्या कहते हैं, ATS फ्रेंडली resume, what AI tools I should add in my resume। इस तरीके के कीवर्ड्स सोचो कि वो ऑडियंस जो फ्रस्ट्रेटेड है, जो डर का खौफ का माहौल है उनके अंदर, वो किस तरीके के कीवर्ड्स टाइप करेगी। आई थिंक लॉन्ग कीवर्ड्स ही काम करेंगे।

### Summary (Roman Urdu)
- Requirement 2 wale chhote/purane keywords ("CV kaise banaye") **nahi chalenge**.
- **Long-tail keywords** chahiye, 2027 ke hisaab se, jaise "effective resumes for 2027".
- Audience: **engineers / professionals** jo layoff ho chuke hain, hone wale hain, ya jin ka koi dost layoff hua hai.
- Un ka mood: **frustration, dar aur khauf**. Keywords wo hon jo aisa insaan YouTube/TikTok par type karta hai,
  jaise "ATS friendly resume", "what AI tools I should add in my resume".
- "Pakistan" ka lafz ab bhi nahi; `region=PK`.

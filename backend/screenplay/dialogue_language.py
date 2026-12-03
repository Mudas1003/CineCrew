"""Language guidance and advisory checks, not a language classifier."""
import re

HINDI = set("main mein mujhe mera meri mere hum ham tum tumhe tumhara tumhari aap apna apni kya kyun kyon kaise kahan kab nahi nahin haan hai hain ho tha thi toh bas bhi ab yeh ye woh vo kuch bahut mat kar karo karna karte karta karti raha rahi rahe se ko ka ki ke aur par le lo de jao chalo dekho suno pata baat dil sach lagta lagti chahiye samajh zara itna itni wala wali".split())

def language_mode(language):
    value = str(language).casefold()
    if 'devanagari' in value or 'देवनागरी' in value or 'hindi script' in value:
        return 'devanagari'
    if 'hinglish' in value or 'roman hindi' in value or 'roman urdu' in value or value.strip() in ('hindi', 'हिंदी', 'हिन्दी'):
        return 'roman'
    return 'other'

def dialogue_guidance(language):
    mode = language_mode(language)
    if mode == 'roman':
        return ('Write DIALOGUE in conversational Hindi using Latin letters, not English sentences. '
                'Natural English loanwords are fine. Match each speaker’s age, relationship and register; '
                'use tum/aap consistently. Avoid literal translation, exposition and forced slang. Prefer idiomatic short responses and consistent relationship register. '
                'Example register: "Tum theek ho?" / "Haan, bas thoda waqt chahiye." '
                'Use tum ho / aap hain; match gender and number (tum kahan thi? / tum kahan the?). Each reply must answer the previous speaker naturally. Avoid mixing tum and aap in one sentence. Do not copy these lines into the scene. Do not add translations.')
    if mode == 'devanagari':
        return ('Write dialogue in natural spoken Hindi in Devanagari script, not Roman Hindi or English. '
                'Example register: "तुम ठीक हो?" / "हाँ, बस थोड़ा वक्त चाहिए।" '
                'Do not copy these lines or add translations.')
    return f'Write dialogue in the requested language: {language}. Do not add translations unless requested.'

def example_dialogue(language):
    mode = language_mode(language)
    if mode == 'roman': return ('Tum itni der se kahan thi?', 'Mujhe tumse kuch kehna tha.')
    if mode == 'devanagari': return ('तुम इतनी देर से कहाँ थी?', 'मुझे तुमसे कुछ कहना था।')
    return ('Where have you been?', 'I needed to tell you something.')

def assess_dialogue(scene, language):
    mode = language_mode(language)
    lines = [b['text'] for b in scene.get('blocks', []) if b.get('type') == 'dialogue' and b.get('text','').strip()]
    if mode == 'other' or not lines:
        return {'checked': False, 'suspect': False, 'warnings': []}
    words = re.findall(r'[a-z]+', ' '.join(lines).casefold())
    devanagari = len(re.findall(r'[\u0900-\u097f]', ' '.join(lines)))
    hits = sum(word in HINDI for word in words)
    # Short utterances, names and code-switching are not reliable evidence.
    suspect = (len(words) >= 12 and hits < 2) if mode == 'roman' else (len(words) >= 12 and devanagari == 0)
    if mode == 'roman' and devanagari >= 12 and devanagari > len(words)*2:
        suspect = True
    if mode == 'roman':
        malformed = re.compile(r"\b(?:tum\s+(?:kya\s+)?karte\s+hain|tum\s+aapke|tumhe\s+bhi\s+apni\s+saath|apni\s+saath|tumne\s+kuch\s+bhi\s+kar\s+rahi\s+hain|tum\s+kya\s+rahi\s+thi)\b", re.I)
        suspect = suspect or any(malformed.search(line) for line in lines)
    return {'checked': True, 'suspect': suspect, 'hindi_markers': hits,
            'dialogue_blocks': len(lines), 'warnings': ['Dialogue may not match the requested Hindi language/script; review before approval.'] if suspect else []}

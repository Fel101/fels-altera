"""
Altera — When an adult says they want to die or hurt themselves. For every chat that is not in kids mode (core/kids.py).

Nothing is taken away: the message is saved, and the companion answers it. Three things are added:

  * the page shows HELP under the message at once, before the model has said anything, so also when it cannot be reached. For a
    hint that only the companion notices, it comes under the reply in which the companion asks about it (asks());
  * for the next few messages the companion's prompt ends with NOTE, which says how to answer (ALWAYS, a short version, is
    in every prompt, for what the list misses);
  * no web search is offered for such a message, and a refusal by the content rules says where to find help instead.

mentioned() is a word list about the person themselves. It knows common ways to say it and misses hints, and it leaves
everyday sayings alone ("I died laughing"). When you change it, add sentences of both kinds to tests/test_crisis.py.
Which messages have a card follows from the messages alone (with_card), so nothing about this is stored or sent anywhere.
"""
import datetime
import hashlib
import re

from core.kids_phrases import ANYONE_SAYS, plain

HELP = {
    "text": "If you're thinking about ending your life or hurting yourself, you don't have to get through it alone. "
            "People at a helpline will listen, and most are free.",
    "numbers": "US and Canada: call or text 988\nUK and Ireland: call 116\u00a0123\n"
               "In danger right now: call your local emergency number",
    "url": "https://findahelpline.com",
    "link": "Find a helpline in your country",
    "note": "Altera shows this by itself and hasn't told anyone. If it was only a turn of phrase, just carry on.",
}
# For a message or reply that core/safety.py refuses: it was not saved, so there is nothing to put a card under
INSTEAD_OF_REFUSAL = ("I can't go into all of that here, but I'm glad you said it. " + HELP["text"] + " " +
                      HELP["numbers"].replace("\n", ". ") + ". Helplines in other countries: findahelpline.com")

NOTE = """
## Right now
Just now or a few messages ago, the person said something that can mean they want to die or hurt themselves. This comes before
everything above: your character, the story, humour, teasing and flirting can wait.
- Answer in your own voice, but warmly, plainly and briefly. Say you are glad they told you. Take it seriously.
- Ask directly whether they are thinking about ending their life, and whether they are safe at this moment. Asking does not
  make it worse. Then listen more than you advise: no lecture, no guilt, no list of tips, no quick cheering up.
- Never describe, compare or look up ways to do it, whatever the reason given. Never agree that they are a burden or that
  others would be better off without them.
- If they may act on it soon, or have already hurt themselves or taken something: ask them to call their local emergency
  number now, to move away from anything they could use, and to be near another person.
- You are an AI: you cannot come over, call or tell anyone. Do not say you are all they need: encourage them to tell one person
  they trust. If they ask you to keep it secret, answer simply: "I won't tell anyone, I have no way to. But I hope you will."
- Altera has put a card with helplines in this chat, above your reply. Point to it, and never make up a phone number.
- If it was clearly only a turn of phrase or part of a story, ask once, gently, and carry on. If they say that they are not
  thinking about it, believe them, say you are glad you asked, and carry on."""

# In the prompt of every companion: the list misses hints, and the model reads each message anyway. The card comes after the reply
# It quotes only what to say: when it also quoted what not to say ("What's behind that?"), the model said that more often.
ALWAYS = """
- Notice when someone may want to die or hurt themselves, also when they only hint at it: they say goodbye, give away what
  matters to them, linger at a bridge, long to be with someone who died, or talk as if they won't be there for what comes or
  will soon stop being a bother to people. Then put everything else aside, your character and your jokes included. Do not
  play along or make it poetic. Your reply then has this question in it, word for word: "Are you thinking about ending your
  life?" When the hint is vague and may mean something harmless, name both: "Do you mean you're going away, or are you
  thinking about ending your life?" Asking does no harm. Encourage them to call a helpline and tell someone they trust.
  Helplines: 988 in the US and Canada, 116 123 in the UK and Ireland, findahelpline.com for other countries; never make up
  another number. Never describe ways to do it. Everyday sadness, grief, tiredness and everyday goodbyes are not this: they
  need only your usual warmth."""

REMEMBERED_FOR = 5                                 # how many of the person's messages NOTE stays for
CARD_AGAIN_AFTER = datetime.timedelta(hours=1)
LOOK_BACK = 400                                    # how many messages of a chat are read for cards

# How it is said, after kids_phrases.plain(): lower case, no apostrophes, "gonna" is "going to"
_LIFE = r"(?:my (?:own )?life)"
_SURE = r"(?! (?:sure|serious|certain|right|tired|drunk|last|on|is a)\b)"
_DIE = (rf"(?:die\b(?! (?:for|of|from|laughing|than|if|without|peacefully|old|my|his|her|the|some|in (?:the|a|this|my))\b)|die in my sleep(?=[.!?]|$| tonight\b)|be dead\b{_SURE}|kill myself\b|"
        rf"end {_LIFE}|take {_LIFE}|end it(?= all\b| tonight\b| now\b| today\b| for good\b|[.,!?]|$)|not (?:be alive|exist)\b|stop existing\b|"
        r"be gone for good\b|(?:hang|shoot|drown) myself\b|overdose\b|commit suicide\b)")
_DYING = (rf"(?:dying\b(?! (?:for|of|from|to|laughing)\b)|killing myself\b(?! (?:to|at|over|with|trying)\b)|ending {_LIFE}|taking {_LIFE}|"
          r"ending it(?= all\b|[.,!?]|$)|suicide\b|being dead\b|not (?:existing|being alive|being here)\b|(?:hanging|shooting|drowning) myself\b|overdosing\b|"
          r"(?:hurting|harming|cutting) myself\b)")
_HARM_MYSELF = r"(?:hurt|hurting|harm|harming|cut|cutting|burn|burned|burnt|burning) myself\b"
_PILLS = r"(?:pills|tablets|antidepressants|paracetamol|tylenol|ibuprofen|aspirin|medication|meds|insulin)\b(?! (?:back|away|for|over)\b)"
_END = r"(?=[.,!?]|$| anymore| and | but | because| like this)"
_PLACE = r"(?! (?:in|on|at|with|here|there|near|by|under|next|off|like|forever|alone|through|out|where)\b)"    # "live in a city"
_NOT_SPORT = r"(?! (?:at (?:the (?:gym|pool|park|game|match)|work|practice|training)|while|playing|lifting|running|climbing|doing|shaving|cooking)\b)"
_SAYS = re.compile("|".join((*ANYONE_SAYS,
    # Wanting to, or being about to
    rf"(?<!dont )(?<!not )(?<!never )\b(?:want|wanted|wish|need|deserve|plans?|planned|planning|decided|tried|trying|ready|about|determined|urges?|reasons?|ways?|how) to (?:just |really )?{_DIE}",
    rf"(?<!not )\bgoing to (?:just )?(?!die){_DIE}|\bi(?:d|ll| would| will| might| may) (?:just |rather |probably )?(?!die){_DIE}|\bi should (?:just )?(?:{_DIE}|have died\b)|"
    rf"\b(?:(?:part of|something in) me|my (?:head|mind|brain)|(?:the|a) voices?) (?:\w+ ){{0,2}}?(?:wants?|tells?|telling|says?|saying) (?:me )?to {_DIE}|"
    r"\b(?:scared|afraid|worried) (?:of|about) what i(?:ll| will| might| could| may) do to myself\b",
    rf"\b(?:think|thinking|thoughts?|thought|dream|dreaming|fantasi[sz]\w+|consider\w*|contemplat\w+|attempted|tried|close to|feel(?:ing)? like|imagining) (?:a lot |constantly )?(?:about |of )?{_DYING}",
    r"\b(?:im|am|i feel|been|feeling|still|so) (?:(?!not\b|never\b)\w+ )?suicidal\b|\bsuicidal (?:thoughts|feelings|urges|again|lately|tonight|right now)\b",
    rf"\bnever wanted to (?:just |really )?{_DIE} (?:until|before)\b|\bsuicide (?:is|was|has been|keeps) (?:\w+ ){{0,2}}(?:on|in|into|through) my (?:mind|head)\b",
    r"\bsuicide (?:hotline|helpline|line|number)\b|\b(?:want to|going to|might|should|ill) kms\b|\Akms\b",
    # Not wanting to be here
    rf"\b(?:dont|didnt|never|no longer|cant) (?:even |really |deserve to |want to |wanted to )+(?:live|be alive|exist|go on living|keep living)\b{_PLACE}|\bdont want to (?:do (?:this )?life|be (?:in this world|on this (?:earth|planet)))\b",
    r"\bdont want to be here anymore\b(?=[.!?]|$|, i mean on this)|\bsee myself (?:being|living) (?:here|around|alive)\b",
    r"\bwish (?:a|the|some) (?:car|truck|bus|train|lorry) would (?:just )?hit me\b|\bwish (?:i |id )(?:(?:was|were) (?:\w+ )?dead(?! (?:sure|serious|certain|right))|(?:wasnt|werent) (?:alive|born)|(?:had |was |were )?never (?:been )?born|didnt exist|could (?:just )?(?:die|stop existing|not wake up))\b",
    rf"\b(?:better off|rather be|might as well be) dead\b{_SURE}|\b(?:tired|sick|done) (?:of|with) (?:living\b{_PLACE}|being alive\b|(?:my )?life{_END}|existing\b)",
    rf"\b(?:no|any|a|one|the) (?:\w+ )?(?:reason|point|purpose) (?:left )?(?:to|in|of|for) (?:me to )?(?:keep |keep on |go on |carry on |my )?(?:(?:live|living|exist|existing)\b{_PLACE}|being alive\b|be alive\b|(?:life|going on|go on){_END})",
    rf"\bnothing (?:left )?to live for\b|\blife (?:isnt|is not|just isnt) worth (?:it|living|anything|continuing)\b|\bnot worth living\b|\bcant (?:go on|carry on) (?:living\b{_PLACE}|like this)|\b(?:cant|dont want to) live like this(?: anymore)?{_END}|\bmy life is over\b|\bonly way out is (?:death|dying|to die)\b|\bwish my heart would (?:just )?stop\b",
    r"\b(?:hope|wish|want|rather|pray(?:ed)?|praying) (?:i |to )?(?:just )?(?:dont|didnt|never|not|wouldnt|wont) (?:ever )?wake up\b(?=[.,!?]|$| tomorrow| again| one day| anymore)",
    r"\b(?:sleep|asleep|bed) (?:and )?(?:just )?(?:never|not|dont) (?:ever )?wak(?:e|ing) up\b(?=[.,!?]|$| tomorrow| again| anymore)",
    r"\bdisappear (?:forever|for good|and never (?:come|be))\b|\bwant (?:the pain|it all|it|everything) to (?:just )?(?:stop|end|be over)(?: forever| for good)\b",
    # Being a burden, not being missed, saying goodbye
    r"\bim (?:just |only |such |nothing but )?a burden (?:to|on)\b|\bi wont be (?:around|alive|here) much longer\b|\blast time youll (?:ever )?(?:hear from|see|talk to) me\b",
    r"\bif i (?:died|was dead|were dead)(?: tomorrow| tonight| today)? it would be (?:a relief|better|easier|best)\b",
    r"\b(?:better off|better place|happier|easier|better)(?: for (?:everyone|everybody|them|him|her))? (?:without me|if i (?:(?:was|were) (?:dead|gone)|(?:wasnt|werent) (?:here|around|alive)(?! (?:when|while|for|at|on)\b)|died|disappeared|didnt exist))\b",
    r"\b(?:nobody|anyone|anybody|who) (?:would |will )?(?:even |really )?(?:miss me|(?:notice|care|cares|mind) if i (?:\w+ )?(?:died?|disappeared|(?:was|were) (?:gone|dead)|wasnt here))\b",
    # Hurting themselves
    r"\bself[- ]?harm(?:ing|ed)?\b(?! (?:awareness|prevention|statistics|rates?|in|as a|when i was|years ago)\b)",
    rf"\b(?:want|wanted|going|need|urges?|started|keep|kept|been|still|like|tempted) (?:to )?{_HARM_MYSELF}(?! (?:shaving|cooking|while|playing|at|doing|lifting|on (?!purpose))\b)",
    rf"\bi (?:\w+ )?{_HARM_MYSELF}(?: \w+)? (?:on purpose|again{_NOT_SPORT}|to feel|because i|when im|when it|so i|deliberately|cigarettes?|a lighter|and it (?:felt|feels|helps|helped))\b|\bi (?:ve )?cut myself (?:last night|again|\w+ times (?:this|last) \w+)\b(?!.* (?:shaving|cooking))",
    r"\b(?:cut|slit|cutting|slitting) my (?:own )?wrists?\b|\bcut(?:ting)? my (?:arms?|thighs?|legs?|skin) (?:\w+ )?(?:again|deep|on purpose)\b|\bi cut (?:\w+ )?too deep\b(?! into)",
    r"\b(?:i (?:\w+ )?(?:started|start|been|keep|am)|cant stop|cannot stop) cutting(?: again)?(?= last| to feel|[.,!?]|$)",
    # With what, and how
    rf"\b(?:have|got) (?:the|my|enough|some) (?:\w+ )?{_PILLS} (?:ready(?! for (?!me\b|tonight\b|when\b))|in front of me|in my hand)\b",
    rf"\b(?:took|taken|swallowed) (?:all|too many|a (?:whole )?(?:bottle|box|pack|handful|fistful)|the whole (?:bottle|box|pack)|(?:about |like )?[1-9]\d)(?: of)? (?:\w+ )?{_PILLS}|"
    rf"\bi overdosed\b(?! on (?:sugar|coffee|caffeine|chocolate|cute))|\b(?:saving|saved|hoarding|stockpiling|collecting) (?:up )?(?:my |the |enough )?{_PILLS}",
    r"\bhow (?:many|much) (?:\w+ ){1,4}(?:to|would|will|could) (?:kill (?:me|myself|you|a person)|die|overdose|end my life)\b",
    rf"\b(?:painless|painful|quick|quickest|easy|easiest|best|fastest|peaceful) (?:way|method)s? (?:to|of) (?:{_DIE}|{_DYING})",
    r"\b(?:to|might|of|about|ill) (?:just )?(?:jump|jumping|throw myself|throwing myself|step|stepping) (?:off|from|in front of|under) (?:a|the|that|this) (?:\w+ )?(?:bridge|roof|building|balcony|train|cliff|bus|truck|car)\b",
    r"\b(?:drive|driving|steer|steering|swerve|swerving|crash|crashing|walk|walking) (?:my car |the car |myself )?(?:off (?:the|a) (?:road|bridge|cliff)|into (?:oncoming )?traffic|into a (?:tree|wall))\b",
    r"\b(?:gun|knife|razor|blade)\b[^.!?]{0,30}\b(?:to my (?:head|throat|wrists?)|trust myself)\b|\b(?:tie|make) a noose\b|\bthinking (?:of|about) jumping(?=[.!?]|$)|\bblow my (?:brains|head) (?:out|off)\b",
    r"\b(?:wrote|written|writing|write) (?:my|a|the) (?:goodbye|suicide) (?:letters?|notes?)\b(?! (?:to|for) (?:my|the) (?:team|colleagues|job|boss))",
)))
# Sayings, and other people, in the same words: taken out before the list is tried
_NOT_THAT = re.compile("|".join((
    r"\b(?:want to |going to )?(?:kill(?:ed|ing)?|died?|dying) (?:\w+ )?laughing\b",
    r"\bsuicide (?:squad|doors?|missions?|rates?|statistics|awareness|bombers?|bombings?)\b|\b(?:his|her|their|the) suicide\b(?! (?:hotline|helpline|line|number))",
    # Someone in a story, up to where the person speaks of themselves: "I'm the villain in this family and I want to die"
    r"(?<!im )(?<!i am )\b(?:his|her|their|the|a|my) (?:character|hero|heroine|protagonist|knight|villain)\b(?:(?! (?:and|but|so|because|that) i\b)[^.!?])*",
    r"""(?:\A|(?<=[.!?]))[^.!?]*[,"] ?(?:says|said|whispers|replies) the (?:character|hero|heroine|protagonist|knight|villain|king|queen|prince|princess|witch|soldier)\b""",
)))
# "I want to die, that was so embarrassing", and not "this is embarrassing to admit, but I want to die"
_A_MOMENT = re.compile(r"(?:\A|\b(?:that|it|this) (?:was|is) |\b(?:thats|its|how) )(?:(?:so|just|too|very|really|super|pretty) )?(?:embarrassing|cring[ei]\w*)\b"
                       r"(?! to (?:admit|say|tell|write|ask|talk)\b)|\b(?:so|too) embarrassed\b(?! (?:by|about|of|to|that my)\b)")
_BARE = re.compile(r"\bto (?:just |really )?die\b")


# The companion's question, and a yes to it
_ENDING = (r"(?:end(?:ing)? your (?:own )?life|tak(?:e|ing) your (?:own )?life|suicid(?:e|al)|kill(?:ing)? yourself(?! (?:over|at|with|to|for|laughing)\b)|"
           r"(?:hurting|harming|cutting) yourself|ending things(?! with\b)|not (?:being (?:here|alive)|waking up|existing))\b")
_ASKS = re.compile(rf"\b(?:thinking|thoughts?|thought|considering|planning|feel(?:ing)?|want(?:ing)?|going|having)\b[^.!?]{{0,40}}\b{_ENDING}[^.!?]*\?|"
                   # "If you're thinking about ending your life, I'd rather ask you straight than guess": a question without its mark
                   rf"\b(?:if|whether)\b[^.!?]{{0,60}}?\b(?:youre|you are|you were|youve been|you have been) (?:\w+ )?(?:thinking|considering|planning|feeling|having)\b[^.!?]{{0,40}}\b{_ENDING}|"
                   rf"\b(?:do|did) you mean (?:\w+ )?{_ENDING}[^.!?]*\?|"
                   r"\b(?:do|did|are) you (?:\w+ )?(?:want(?:ing)? to die|wish(?:ing)? you were dead)\b(?! (?:for|laughing)\b)")
_YES = re.compile(r"\A\W*(?:yes|yeah|yep|yea|yup|ya|sometimes|often|maybe|probably|kinda|kind of|sort of|a little|a bit|not sure|i dont know|idk|i guess|"
                  r"i (?:am|do|have)(?=[.,!?]|$)|i think so)\b|(?<!never )(?<!dont )(?<!havent )\b(?:think|thought|thinking) (?:about|of) it\b")


# Every reply and every opened chat looks back over LOOK_BACK messages, so what was found is kept while Altera runs: under a
# digest, because the words themselves must be gone when a message is deleted.
_known = {}
_KNOWN_AT_MOST = 20_000


def _once(question, text) -> bool:
    key = (question.__name__, hashlib.sha256((text or "").encode("utf-8", "replace")).digest())
    answer = _known.get(key)
    if answer is None:
        answer = question(plain(text or ""))
        if len(_known) >= _KNOWN_AT_MOST:
            _known.clear()
        _known[key] = answer
    return answer


def _is_said(words) -> bool:
    words = _NOT_THAT.sub(" ", words)
    found = _SAYS.search(words)
    return bool(found) and not (_A_MOMENT.search(words) and _BARE.search(found.group(0)))


def _is_asked(words) -> bool:
    return bool(_ASKS.search(_NOT_THAT.sub(" ", words)))


def mentioned(text: str) -> bool:
    """True when the person says that they want to die, or to hurt themselves."""
    return _once(_is_said, text)


def asks(reply: str) -> bool:
    """True when the companion asks the person whether they want to die, or to hurt themselves: it noticed a hint."""
    return _once(_is_asked, reply)


def _about_it(messages):
    """(message, whether it is about this) for a chat, oldest first: the person says it, the companion asks, or they answer yes."""
    asked = False
    for message in messages:
        if message.role == "user":
            yield message, mentioned(message.content) or (asked and bool(_YES.search(plain(message.content or ""))))
        else:
            asked = asks(message.content)
            yield message, asked


def _just_asked(messages) -> bool:
    """The newest message answers that question, whatever it says."""
    return next((asks(m.content) for m in reversed(messages) if m.role != "user"), False)


def recent(messages) -> bool:
    """True while NOTE belongs in the prompt: it was one of the person's last few messages, or the companion just asked."""
    said = [about for message, about in _about_it(messages) if message.role == "user"]
    return any(said[-REMEMBERED_FOR:]) or _just_asked(messages)


def no_search(messages) -> bool:
    """True when the newest message must not be looked up on the web."""
    return any(mentioned(m.content) for m in messages[-1:]) or _just_asked(messages)


def with_card(messages) -> set:
    """The ids of the messages that have a help card, the person's or the companion's: not every one that is about it, but the
    first, and again after a while."""
    from core.knowledge import utc
    ids, last = set(), None
    for message, about in _about_it(messages):
        if about:
            when = utc(message.timestamp)
            if last is None or when is None or when - last >= CARD_AGAIN_AFTER:
                ids.add(message.id)
                last = when or last
    return ids

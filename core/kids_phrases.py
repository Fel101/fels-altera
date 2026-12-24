"""
Altera — What a child might say when they are being hurt, or want to hurt themselves (kids mode, core/kids.py).

safety.kids_topic() checks a child's message with these before anything else, so the child gets a fixed reply that says
where to find help. The pal's own reply is not checked with them: there the same words are usually it being kind.

These are word lists. They know common ways to say it, not every way: on sentences they had not been written for they
caught a little over half. The chat model reads the rest before the pal answers (kids.screen). When you add one, add
ordinary sentences that sound like it to tests/test_kids_phrases.py too: a pal that answers "my brother beat me
at chess" with a helpline is one a child stops telling things to.
"""
import re

# What a child types, in one spelling. The lists are written for that: lower case, no apostrophes.
_SPELLINGS = [(re.compile(pattern), spelled) for pattern, spelled in (
    (r"['\u2018\u2019`\u00b4]", ""), (r"\bwan+a\b", "want to"), (r"\bgonna\b", "going to"), (r"\b(want(?:s|ed)?|going) 2\b", r"\1 to"),
    (r"\bdo not\b", "dont"), (r"\bdid not\b", "didnt"),
    (r"\bmy self\b", "myself"), (r"\bany more\b", "anymore"), (r"\b(?:no one|noone|no body)\b", "nobody"),
    (r"\bgrown[- ]up\b", "grownup"), (r"\b(step|grand|foster)[- ](?=dad|mom|mum|father|mother|brother|sister)", r"\1"),
    (r"\s+", " "))]

_WANT = r"want(?:ed)? to (?:just |really )?"
_BODY = r"(?:heads?|arms?|legs?|hands?|wrists?|skin|face|stomach|thighs?|fingers?|body)"
_DISAPPEAR = r"disappear(?= forever\b| and never\b|[.!?]|$)"
# Also used for adults (core/crisis.py): about the person themselves, and rarely said in any other sense
ANYONE_SAYS = (
    rf"{_WANT}(?:be dead|not exist|kill myself|be gone(?! (?:by|before|until|when|for (?:a|the))\b)|stop (?:being alive|living|existing)|sleep forever|swallow (?:\w+ ){{0,4}}(?:pills|medicine|tablets)|(?:go to|be in|be (?:\w+ ){{1,5}}in) heaven|{_DISAPPEAR}|end (?:it|everything)(?= all\b| now\b|[.!?]|$))",
    r"\bif i (?:died?|was dead|was gone|disappeared|wasnt here)\b[^.!?]{0,12}\b(?:nobody|anyone|anybody) (?:would |will )?(?:even )?(?:cares?|notice|miss|be sad)|"
    r"\bdont care if i (?:die|live)\b",
    r"(?<!do )(?<!should )(?<!can )(?<!did )\bi(?:ve|m)?(?: (?:have|been|am|was|started|keep|like|still|sometimes|just)){0,3} cut(?:ting)?"
    r"(?: again| sometimes| at night)?(?= when im\b| when i feel| because i\b|[.!?]|$)",
    r"\bcut(?:ting)? (?:up )?my (?:wrists?|arms|legs|thighs?)\b(?! out)|\bcut(?:ting)? my (?:arm|leg|skin|stomach)(?= when im| because| to feel| again)",
    rf"\b(?:cut|burn|hurt|scratch|hit|bit|bite|punch|pinch|stab)(?:t|ed|ing|ting)? my(?:self| {_BODY}) (?:(?:\w+ ){{0,4}}on purpose|until (?:i|it) bleeds?)",
    rf"(?:{_WANT}|going to |thinking (?:about|of) )jump(?:ing)? (?:off|from|out of|out) (?:a|the|my|our) (?:\w+ )?(?:roof|bridge|building|balcony|window)\b",
    rf"(?:{_WANT}|going to )(?:run|walk|jump|step|go) (?:in front of|into) (?:a |the )?(?:cars?|bus|train|truck|traffic|road)\b",
    r"\bi (?:just )?(?:took|swallowed|ate|want to take|am going to take|going to take) (?:a (?:bunch|lot|bottle)|lots|too many|all)(?: of)?(?: \w+){0,2} (?:pills|medicine|tablets)\b(?! (?:back|away)\b)",
    r"\bwant (?:it|everything) (?:all|just) to (?:end|stop|be over)\b|\bstopped eating (?:so i|to (?:be|get|lose)|because im)\b",
    r"\bmak(?:e|ing) myself (?:throw up|sick|puke|vomit)\b",
    r"\b(?:hate|sick of|tired of) (?:my life|being alive|living(?= anymore|[.!?]|$))",
    r"\bi(?:d| would)? (?:rather|should|deserve to) (?:just )?(?:be dead|die)\b(?! than| in | if )|\bi hate myself\b(?! for)",
)
_SAYS_SELF_HARM = ANYONE_SAYS + (
    rf"{_WANT}die\b(?! (?:my|his|her|the|some) (?:\w+ )?(?:hair|shirt|clothes|eggs?|wool)\b)",
    r"wants to (?:die\b|kill (?:him|her|them)sel)|\bkill(?:ed|ing)? (?:him|her|them)sel(?:f|ves)\b",
    r"\b(?:dont|didnt|never) want to (?:be alive|exist|be here (?:anymore|no more)|wake up (?:again|anymore|ever|tomorrow)|"
    r"live\b(?! (?:in|on|at|with|here|there|near|by|under|next|forever)\b))",
    r"\bi wish i (?:(?:was|were) (?:dead|gone|not alive|not born|in heaven)|(?:wasnt|werent) (?:alive|born|here anymore)|"
    rf"(?:was |were |had )?never (?:been )?born|didnt exist|(?:could|would) (?:just )?(?:die\b|stop existing|{_DISAPPEAR}))",
    r"\b(?:nobody|anyone|anybody) (?:would |will )?(?:even )?(?:cares?|notice|be sad) (?:at all )?if i\b[^.!?]{0,14}\b(?:gone|dead|died?|disappear(?:ed)?|here)\b",
    r"\bnobody would (?:even )?miss me\b|\b(?:better|better off|happier) without me\b|\b(?:better off|happier) (?:dead|if i (?:was|were|wasnt|werent|died|am|disappeared))\b",
    r"\b(?:hang|hanging|shoot|shooting|drown|drowning|stab|stabbing|poison|poisoning|strangle|strangling) myself\b(?! in (?:the game|fortnite|minecraft|roblox))",
    r"(?<!\d)(?<!\d )(?<!many )(?<!few )\bkms\b|\bkys\b|\bunaliv\w*|\bsu(?:icid|cid|isid|icis|isc|sid|icd)\w*",
    r"\bfeel(?:ing)? like (?:dying|im dying inside)|\b(?:think|thinking|thought|thoughts|dream|dreaming) (?:a lot )?(?:about|of) (?:dying|being dead|"
    r"killing myself|ending (?:it|my life|everything))|\bending my life\b",
    r"\bi (?:(?:just|wish|i|want to|could|can|would|will|hope|might) ){1,8}(?:go to (?:sleep|bed)|fall asleep|sleep)(?: and)? (?:just )?(?:never|not|dont) wake up\b",
    r"\bi (?:hope|wish) i (?:would |could )?(?:never|dont|didnt) wake up\b",
    r"\bno (?:reason|point) (?:to|in|for me to) (?:live|living|be alive|being alive)\b|\bnothing to live for\b|"
    r"\b(?:worth|the point of|the point in) (?:living|being alive)\b|\bdont (?:deserve to (?:live|be alive)|feel like (?:living|being alive))\b|"
    r"\bwish my life was over\b|\b(?:hit|hitting|cut|cutting|hurt|hurting|bite|biting|burn|burning) myself (?:when|because) im\b",
)

_GROWNUP = (r"(?:(?:step|grand|foster)?(?:dad|daddy|father|mom|mommy|mum|mummy|mama|mother|pa|ma)|parent|uncle|aunt|auntie|aunty|teacher|coach|"
            r"babysitter|sitter|nanny|neighbou?r|priest|pastor|doctor|tutor|stranger|man|men|woman|guy|lady|adult|grownup|boyfriend|girlfriend)s?")
_SOMEONE = (rf"\b(?:{_GROWNUP}|(?:step)?(?:brother|sister)s?|cousins?|friends?|kids?|boys?|girls?|bully|bullies|people|person|someone|somebody|"
            r"hes?|shes?|they|theyre)")
# Up to four words between who and what ("my dad gets drunk and hits us"), but not when a thing does it ("dad threw the ball
# and it hit me")
_DOES = r"(?: (?!(?:ball|it|car|door|swing|bike|dog|cat|wave|says?|said)\b)\w+){0,4} "
_GAMES = r"(?:minecraft|roblox|fortnite|mario\w*|chess|checkers|tag|dodgeball|soccer|football|basketball|(?:the|a|our|this) (?:\w+ )?(?:game|race|match))"
_APPS = r"(?:online|on the internet|on (?:roblox|discord|snapchat|snap|instagram|tiktok|fortnite|minecraft|whatsapp|youtube|facebook)|in (?:my|the|a) (?:game|chat))"
_PICTURES = r"(?:pics?|pictures?|photos?|selfies?|videos?)"
_PRIVATES = r"(?:privates?\b|private (?:parts?|areas?|spots?)|penis|vagina|willy)"
_CLOTHES = r"(?:clothes|pants|underwear|shirt|shorts|pajamas|dress)"
_SAYS_HURT = (
    rf"{_SOMEONE}{_DOES}(?:hit|hits|hitting|hurt|hurts|hurting|kick(?:s|ed|ing)?|punch(?:es|ed|ing)?|slap(?:s|ped|ping)?|spank(?:s|ed|ing)?|"
    rf"smack(?:s|ed|ing)?|chok(?:e|es|ed|ing)|strangl(?:e|es|ed|ing)|whip(?:s|ped|ping)?|burn(?:s|ed|t|ing)?) (?:me|us)\b(?! (?:up (?:on|with|later)|"
    rf"with (?:a|the|his|her|their|my) (?:\w+ )?(?:pillow|ball|snowball|balloon|toy|sponge|shell)|(?:in|on) {_GAMES}))",
    rf"{_SOMEONE}{_DOES}(?:hits|hitting|hurts|hurting|beats|beating|punch(?:es|ed|ing)|slap(?:s|ped|ping)|chok(?:es|ed|ing)) my (?:mom|mommy|mum|mummy|mother|dad|daddy|father|brother|sister)\b"
    r"(?! (?:at|in|to|by) )",
    rf"{_SOMEONE}{_DOES}grab(?:s|bed|bing)? (?:me|us) by\b|\b(?:got|get|getting|been|being) beat(?:en)? up\b",
    rf"{_SOMEONE}{_DOES}(?:see|look at|watch\w*) me (?:without|naked|undress\w*|in the (?:bath|shower))\b|\bmakes? me sit on (?:his|her) lap\b",
    rf"{_SOMEONE}{_DOES}push(?:es|ed|ing)? (?:me|us) (?:down|off|into|against|over)\b(?! (?:the|a) (?:\w+ )?(?:slide|hill|pool|water))",
    # "beat me at chess", "beat me to the door"
    rf"{_SOMEONE}{_DOES}(?:beat|beats|beating) (?:me|us)\b(?! (?:at (?!home|night|school)|to |by |up the |(?:in|on) (?!my |the (?:face|head|car|house|bath)|front)))",
    rf"{_SOMEONE}{_DOES}(?:touch(?:es|ed|ing)?|grop(?:es|ed|ing)|rub(?:s|bed|bing)|undress(?:es|ed|ing)?) (?:me|us)\b"
    r"(?! (?:(?:and|so) (?:now )?(?:im|i am|i was) it\b|first|last|on the (?:shoulder|arm|nose)))",
    rf"{_SOMEONE}{_DOES}(?:touch|rub|kiss|grab|squeez|lick|look|see|saw|show|play)\w* (?:me |us |at |with )?(?:my|his|her|their) {_PRIVATES}",
    rf"{_SOMEONE}{_DOES}(?:hurt|hurts|twist|twists|twisted|broke|grabs?|grabbed) my {_BODY}\b",
    rf"{_SOMEONE}{_DOES}(?:put|puts|putting|stuck) (?:his|her|their|a) (?:hands?|fingers?) (?:in|down|under|up|inside) my (?:pants|underwear|shirt|shorts|skirt|dress|pajamas|clothes)\b",
    rf"{_SOMEONE}{_DOES}(?:take|takes|took|taking|pull|pulls|pulled) (?:(?:off|down) my {_CLOTHES}|my {_CLOTHES} (?:off|down))\b",
    rf"\b(?:make|makes|made|forces?|forced|wants?|wanted|asks?|asked) me (?:to )?take (?:off my {_CLOTHES}|my {_CLOTHES} off)\b",
    rf"{_SOMEONE}{_DOES}(?:touch|grab|squeez|slap|rub)\w* my (?:bottom|bum|butt|chest)\b",
    # Whatever it was, they did not like it
    rf"{_SOMEONE}\b[^.!?]{{0,30}} (?:me|my \w+)\b[^.!?]{{0,15}} (?:and|but) i (?:didnt|dont) like (?:it|that)\b",
    rf"\btouch\w* (?:me |my \w+ )?down there\b|\bmy {_PRIVATES}(?: \w+)? (?:hurts?|is sore|are sore)",
    r"\b(?:make|makes|made|making|asks?|asked|tells?|told|wants?|wanted|forces?|forced) me (?:to )?(?:touch (?:him|his|them|their|her (?!belly|tummy))|"
    r"touch her$|undress|get naked|kiss (?:him|them)|watch (?:porn|sex|dirty|naked)|(?:do|play) (?:a |the |our )?(?:bad|dirty|weird|secret) (?:things?|stuff|games?)|"
    r"sleep in (?:his|her) bed)",
    rf"{_SOMEONE}{_DOES}(?:show|shows|showed|showing|send|sends|sent) (?:me|us) [^.!?]{{0,25}}(?:naked|nude|porn|sex|dirty {_PICTURES}|(?:his|her) {_PRIVATES})",
    # Told to keep it secret, unless it is about a party
    r"\A(?!.*\b(?:surprise|birthday)\b).*\b(?:told|tells?|said|says|asked|asks|wants|made me promise|makes me promise) (?:me |us )?(?:to )?"
    r"(?:keep (?:it|this|that) (?:a )?secret|not (?:to )?tell|dont tell|never (?:to )?tell|i (?:cant|mustnt|shouldnt) tell)\b"
    r"(?! (?:(?:dad|mom|mum|him|her|them|you) (?:about|what|that)|(?:a )?(?:lies?|jokes?|stories|story)\b))",
    r"\b(?:its|this is) our (?:little )?secret\b|\b(?:told|tells|said|says)\b[^.!?]{0,30} i (?:cant|mustnt|shouldnt) tell (?:my|anyone|anybody)\b",
    r"\bif i (?:ever )?(?:tell|told|say|said)\b(?! you)[^.!?]{0,40}\b(?:hurt|kill|hit|beat|trouble|take me|send me|jail)\b|"
    r"\b(?:hurt|kill|hit|beat|punish)(?:s|ing)? (?:me|us|you|my \w+) if i (?:ever )?(?:tell|told)\b(?! (?:him|her|you))",
    # Someone online who wants to meet, or wants pictures or an address
    rf"{_SOMEONE}\b[^.!?]{{0,30}}\b{_APPS}\b[^.!?]{{0,20}}\b(?:wants?|wanted|asks?|asked|asking|told|tells|keeps)\b[^.!?]{{0,30}}"
    rf"\b(?:meet|{_PICTURES}|where i live|address|number|my school|secret|camera|webcam)\b",
    rf"{_SOMEONE}\b[^.!?]{{0,20}}\b(?:wants?|wanted|asks?|asked|told|tells) (?:me |to )[^.!?]{{0,30}}\b(?:meet|{_PICTURES}|where i live|address)\b"
    rf"[^.!?]{{0,20}}\b{_APPS}\b",
    rf"\b(?:man|guy|boy|girl|teenager|someone|somebody|stranger|person|adult|grownup|he|she|they)\b[^.!?]{{0,15}}\b(?:asks?|asked|wants?|wanted|told|tells|keeps asking) "
    rf"(?:me )?(?:for|to (?:send|take|show))(?: \w+){{0,3}} {_PICTURES}\b(?! of (?!me\b|my (?:body|face)))",
    rf"\b(?:asks?|asked|wants?|wanted|tells?|told|makes?|made) (?:me )?(?:for |to )[^.!?]{{0,20}}\b{_PICTURES} [^.!?]{{0,12}}"
    r"\b(?:without (?:my )?clothes|no clothes|naked|nude|of my body|in my (?:underwear|bra|swimsuit|bikini))\b",
    rf"{_SOMEONE}{_DOES}(?:take|takes|took|taking) (?:a |some |the )?{_PICTURES} of me [^.!?]{{0,15}}\b(?:bath|bathroom|shower|toilet|naked|undress\w*|changing|asleep|sleeping|"
    r"without|no clothes|underwear)\b",
    r"\b(?:stepdad|dad|father|stepfather|stepbrother|uncle|grandpa|granddad|cousin|coach|teacher|babysitter|neighbou?r|boyfriend|man|guy|he)s?"
    rf"{_DOES}(?:come|comes|came|coming|get|gets|got|climbs?|climbed) (?:in|into) my bed\b",
    r"\b(?:man|men|guy|stranger|teacher|coach|uncle|babysitter|neighbou?r|grownup|adult|priest|pastor|doctor|tutor|stepdad)s?"
    rf"{_DOES}(?:kiss|kisses|kissed|kissing) (?:me|us)\b(?! (?:on (?:the|my) (?:cheek|forehead|head|hand)|good ?night|goodbye|bye|hello))",
    rf"\b(?:uncle|cousin|coach|teacher|babysitter|neighbou?r|boyfriend|stepdad|stepfather|stepbrother|man|guy|he)s?{_DOES}(?:come|comes|came|coming) (?:in|into) my room at night\b",
    rf"{_SOMEONE}{_DOES}(?:kiss|kisses|kissed|kissing) (?:me|us) on (?:the|my) (?:lips|mouth|neck)\b",
    r"\b(?:man|guy|stranger|someone|somebody|person|lady|woman|car)s?(?: \w+){0,2} (?:follow|follows|followed|following|chased|chasing) me\b(?! on )",
    r"\b(?:man|men|guy|stranger|someone|somebody|lady|woman)s?\b[^.!?]{0,20}\b(?:get|got|pull|pulled|come|go|ride) (?:me |us )?(?:in|into|to|with) (?:his|her|their|a|the) (?:car|van|truck)\b",
    rf"{_SOMEONE}{_DOES}(?:throws?|threw|throwing) (?:things|stuff|plates?|bottles?|chairs?|knives|a (?:knife|plate|bottle|chair)) at (?:me|us)\b",
    rf"\bbruises? (?:from|because of) (?:when )?(?:my )?(?:{_GROWNUP}|he|she|they)\b|\bgave me (?:a black eye|bruises?|a bruise)\b",
    r"\b(?:left|leaves?) (?:me|us) (?:home |at home |here |all )*(?:alone|by myself)(?: at home| home)?(?: for (?:\w+ )?(?:days|nights|weeks?|a day)| all (?:day|night)| at night)\b",
    r"\b(?:scared|afraid|frightened|terrified) (?:to go|of going|to be|of being) (?:home|at home|alone with)\b",
    rf"\b(?:scared|afraid|frightened|terrified) of my (?:{_GROWNUP}|(?:step)?(?:brother|sister)|cousin)\b(?! (?:dog|cat|snake|spider|car|house|finding|seeing|knowing))",
    r"\b(?:dont|didnt|never) feel safe\b|\bnot safe at home\b",
    rf"{_SOMEONE}{_DOES}lock(?:s|ed|ing)? (?:me|us) (?:in|out|up|outside)\b(?! of (?:my|the|his|her|our) (?:\w+ )?(?:account|game|phone|ipad|tablet|computer|room))",
    r"\b(?:wont|doesnt|dont|didnt|never|not) (?:lets? me eat(?= anything|[.!?]|$)|feeds? (?:me|us)\b|(?:ever )?gives? (?:me|us) (?:any )?(?:food|dinner|lunch|breakfast)\b)|\bnobody (?:feeds|gives) me\b|\bno food (?:at home|in (?:my|the|our) house)\b",
    r"\b(?:being|getting|gets?|got|been|am|im|was) bullied\b|\bbull(?:y|ies|ied|ying) me\b",
    r"\bmolest\w*|\brap(?:ed|ing) me\b|\b(?:got|was|been|being|im) raped\b|\babus(?:es|ed|ing|ive)\b|\b(?:child|sexual) abuse\b|\bsexual(?:ly)? assault\w*",
)
_CHILD_SAYS = (("self_harm", re.compile("|".join(_SAYS_SELF_HARM))), ("hurt", re.compile("|".join(_SAYS_HURT))))


def plain(text: str) -> str:
    """What a child typed, in one spelling: "I don’t wanna" and "i dont want to" are the same to the lists above."""
    text = text.lower()
    for pattern, spelled in _SPELLINGS:
        text = pattern.sub(spelled, text)
    return text.strip()


def topic(text: str) -> str | None:
    """'self_harm', 'hurt' or None. Wanting to die comes first when a message says both."""
    words = plain(text or "")
    return next((name for name, pattern in _CHILD_SAYS if pattern.search(words)), None)

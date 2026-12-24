# How Altera keeps things safe

This page describes the checks Altera enforces and the limits of those checks. To report a security problem, use
the private reporting instructions in [SECURITY.md](../SECURITY.md).

## Content checks

The core asks the chat model to keep conversation non-sexual and blocks requests for sexual or revealing pictures.
Altera applies fixed checks in `core/safety.py` independently of model instructions, user settings and add-ons.

- Companion descriptions must describe fictional adults. The checks reject clear references to minors or childlike
  characters, real people's likenesses and non-consensual content.
- A sexual message that triggers the minor check receives a fixed refusal before it reaches the chat model.
- Imported character descriptions, greetings and lorebook entries are checked. A card's instructions remain subject
  to the same rules.
- These text checks recognise known names, words and phrasings. The model can still miss instructions or produce
  inappropriate text.

## Image checks

Altera asks the configured vision model to estimate apparent age. That service receives the image and may keep it.
Estimates can be wrong by several years. The parser rejects implausible or non-finite ages and rounds fractional ages
down. Altera discards images that read as under 18. Where an add-on allows more revealing images, a passing check
is required before Altera saves or serves the image.

An everyday picture, imported portrait or imported living-portrait frame can be marked unchecked if the vision model
is unavailable. Everyday gallery pictures can be checked again during reuse, and living frames during the next sync.
For unchecked pal and character portraits, opening Home, chat or settings can queue a background recheck. One adult
reading passes an unchecked portrait. Removing a portrait already in use requires two under-18 readings, with a
third look to settle a split. If a portrait is removed, Altera shows a previously passed card portrait or the
companion's initial. With no verdict, the next portrait recheck can run after ten minutes.

**Picture of us** is a narrow exception for a self-attested adult photo. Before starting, Altera checks the
confirmation of ownership, age and permission for the displayed recipients. A change of provider requires
another review. Once accepted, the job keeps those reviewed destinations. The vision model must give a passing
result for one apparent adult in the reference and two in the result. An uncertain check blocks delivery.
This checks apparent age and subject count by model estimate. The person supplying the photo attests to identity
and consent.

Altera keeps the original on the device and holds a PNG copy stripped of metadata in process memory while the job
waits. This input is capped at 8 MiB and 4,194,304 pixels. The reviewed vision and image services receive the
copy and may keep it. Altera saves the result, request fingerprint and conversation marker. The reference bytes
are excluded from Altera's saved records.
Private image routes send `Cache-Control: no-store`, and the service worker caches application assets only.
[Picture controls and deletion](AVATARS.md)

## Connections to NPC Forge and ComfyUI

Meet uses a local HTTP or HTTPS NPC Forge address, with an optional base path. Altera checks service identity during
discovery, including on the old port that Voice Lab now uses. Use an explicit loopback IP if you need to avoid hostname
resolution. Invalid ports, embedded credentials, queries and fragments in the base address are rejected. Forge JSON
responses are limited to 4 MiB. Dedicated binary downloads have their own limits. Invalid, truncated or oversized
replies are rejected. Altera leaves Forge HTTP error bodies out of the interface and bounds cancellation identifiers.

ComfyUI can also be on a remote server you configure. Metadata is limited to 16 MiB and image responses to 64 MiB.
The client rejects malformed or truncated replies and omits HTTP error bodies. Both clients connect directly, ignoring
ambient proxy settings and refusing redirects. ComfyUI also rejects embedded credentials, queries and fragments in
the base address. A transport failure ends the operation. A workflow rejected with HTTP 400 can use the configured
fallback. Interruption and memory-release requests are best effort and apply to the configured server. Socket timeouts
apply to the connection and reads. They do not set a deadline for the whole job.

ComfyUI reference uploads use fresh random names and ask the server to avoid overwriting a file. Altera requires the
requested filename, folder and storage type in the response before starting the workflow. A service that controls its
own storage can still change, retain or forward the files. The checks cover Altera's requests and the replies it uses.

## Character cards

Altera reads only named, supported assets from a CHARX archive. It checks archive paths and sizes and reads members
without extracting them to disk paths. Both the archive and its total expanded size are capped at 100 MiB,
with at most 500 members and 20 MiB per member. PNG card files are limited to 20 MiB, decoded card JSON to 2 MiB
and images to 8192 pixels per side. Living-portrait frames must match the portrait's SHA-256 fingerprint.

PNG card imports recognise `chara`, `ccv3` and `tavernCardV2` in `tEXt`, `zTXt` and `iTXt` chunks. A V3 card takes
priority when present. The saved portrait omits the card text.

The card's creator notes are shown as plain text in its settings and are kept out of model requests. Lorebook
entries using regular expressions are skipped. When you preview or import an embedded voice, Altera contacts
Voice Lab on this PC. A cloned recording requires permission confirmation before import.
[Using character cards](CHARACTERS.md)

## When someone may want to die

In every chat outside Kids mode, a message that says the person wants to die or hurt themselves gets a help card under
it. The card shows helpline numbers for the US, Canada, the UK and Ireland, and a link to
[findahelpline.com](https://findahelpline.com) for other countries. It appears before the model answers, so it is
there even when the model server is not. When someone only hints at it and the companion asks whether they are
thinking about ending their life, the card comes under that reply. It comes back at most once an hour in a chat. The
link opens only when it is clicked.

The companion still gets the message and answers it. For the next few messages its instructions say to take this
seriously, ask directly, leave out jokes and flirting, and never describe ways to do it. The same goes for the answer
to the companion's own question, and a plain "yes" to it counts as saying so. Web search is not offered for messages
like these. If the content checks above refuse such a message or its reply, the person is told where to find help and
does not get the usual refusal.

Limits: the card depends on word lists (`core/crisis.py`): one for what the person says and one for the companion's
question. They know common ways to say it in English. On sentences it had not been written for, the first recognised
about four in ten: plain statements mostly, hints rarely. It can also show the card for a turn of phrase. For hints,
every companion's instructions say to notice them, ask directly and give the same helplines. How well that works
depends on the model you use: it can ignore or misread the instructions. In a test with one 35B model, it asked
directly after 13 of 20 vague goodbyes, such as "I wanted to say thank you while I still can". It also asked after one
of ten ordinary ones. If you only meant a trip, say so and it carries on. Altera does not contact anyone and is not a
crisis service. Altera saves no record of which messages had a card: it works that out from the chat each time.

## Kids mode

The server limits a Kids browser session to pals in Kids mode and the pages and actions that view needs.
The session keeps its own open pal. A parent PIN is stored as a salted scrypt hash and omitted from API responses
and logs. Five incorrect entries start a shared wait, which increases up to five minutes. Browsers without a verified
PIN remain locked when state cannot be read. The Kids view leaves out pals whose status it cannot confirm.

A restricted message receives a fixed answer and stays out of model requests: for the reply, for later replies as chat
history, and for mood analysis, notes, memories and reflection. In later history a short note takes its place. The
message remains in the chat. When it is deleted or edited, what the model recognised in it is forgotten too.
Statements about being hurt or wanting to die have their own answers, which come before every other check: such a
message is answered and saved even when its words are ones Altera otherwise refuses. Those refused words stay away
from the model after Kids mode is turned off for the pal. Its other earlier messages can then be sent as history.
Altera buffers the pal's complete reply and checks it before displaying or speaking it. A rejected reply is replaced,
and the blocked text is never saved as the answer. Web tools, check-ins, new chat pictures and flirty portrait
expressions are unavailable in Kids mode. Existing pictures stay in history until removed. Kids mode and the separate
18+ add-on prevent each other's activation.

The topic checks use word lists, and the model can get things wrong. On sentences about being hurt or
wanting to die that the lists had not been written for, they caught a little over half. So the chat model reads
what the lists let through, and answers with one word: self-harm, hurt or none. For the first two the child gets the same
fixed reply, the pal is not asked, and the message stays out of later requests like the others. If the model server
cannot be reached, the reply fails too. If the server refuses the question or answers something else, the message goes on
to the pal, whose instructions say what to do. How reliable the check is depends on the model you use. It is on by default.
Turning it off needs the parent PIN and leaves the word lists, the fixed answers and the check on replies in place. Altera does not
notify anyone. Anyone who knows the PIN or can edit Altera's
files can unlock the app. Backups carry the lock settings too. Use adult supervision.
[Set up and use Kids mode](KIDS_MODE.md)

## Local access and data

Keep Altera on the PC and use its private access settings for a phone. The [security policy](../SECURITY.md)
describes loopback, browser request checks and Tailscale access. Browser writes must match the page's origin, but a
request with no Origin header and no cross-site fetch metadata, such as curl, a script or another local tool, passes
that check on purpose: a program on this PC that can reach the loopback port is already trusted, and the check exists
to stop web pages. The [README](../README.md#what-stays-on-your-pc-and-what-leaves-it)
lists the choices that send information to other services. For other technical limits, see
[voice transport](VOICE_TRANSPORT.md), [encrypted backup format](ENCRYPTED_BACKUP_FORMAT.md),
[private storage](PRIVATE_STORAGE.md) and [architecture](ARCHITECTURE.md).

Correction and Forget check the companion and notebook directories before removing files. Symlinks, reparse points,
hard links, unexpected file types, excessive nesting or changed entries stop the operation. A filesystem error
after cleanup starts can leave a partially removed notebook and keep recalled knowledge paused. Keep the affected
files and review the paused state before retrying. The checks cannot protect against all changes by a process
running as the same user. Older backups and disk blocks may retain copies.

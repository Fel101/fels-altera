# Altera user guide

Altera runs on your PC. You can make a pal for everyday chat, import a fictional character, or write a companion
who keeps notes and memories. A chat model is all you need to start. Voices, pictures and phone access are optional.

## Start chatting

1. Install and start Altera using the [quick start](../README.md#start-in-five-minutes).
2. In **Setup**, choose LM Studio or Ollama if you want replies made on this PC. If the server is off, follow the
   app's instructions or choose **Start it for me** when offered. Setup can suggest a model that fits your PC;
   [Choosing a chat model](CHOOSING_A_MODEL.md) shows how seven local models did on Altera's test.
   It asks before downloading one through Ollama. For LM Studio, open the suggested model page and download it there.
3. Choose a model and run the short test. **Listed** means Altera found the model. A test reply tells you it can
   answer. You can run the test again from **Settings → Setup check**.
4. Choose **Finish and choose a starter**. On **Home**, add one of the starter characters, or choose **Make a pal**, give
   them a name and choose a vibe. Open their chat and say hello.

[First-run setup](SETUP.md#the-first-run) also explains how to skip ahead and set up a model later.

## Choose who to talk to

| What you want | Where to start |
| --- | --- |
| An easygoing chat | **Make a pal**. Choose how they sound and what they remember. [Pals](PALS.md) |
| A character from a file or NPC Forge | **Import a character card**, open the card waiting on Home, or add a starter character. [Characters](CHARACTERS.md) |
| A companion with their own background, notes and memories | **Write a companion** or use **Add someone → Meet someone new** with NPC Forge. [Companions](COMPANIONS.md) |
| A chat for a child | Open a pal's **Settings** on Home and choose **Set up kids mode…**. [Kids mode](KIDS_MODE.md) |

To delete someone, open their **Settings** on Home and choose **Delete** at the bottom. Their chats, notes, memories and
pictures in Altera go with them.

## Use chat, memories and saved moments

- **Stop** ends a reply in progress. You can review any partial text. **Regenerate** keeps the old answer until a new
  one is ready. If the browser disconnects, reopen the chat to see how far the reply got.
- A long chat opens with its newest messages. Choose **Show earlier messages** at the top for the ones before. If you
  scroll up while a reply arrives, the page stays where you are, and **Latest** takes you back to the end.
- `**bold**`, `*an action*`, `` `code` ``, headings and lists are shown formatted, in replies and in your own messages.
  **Copy** and **Edit** give the text as it was written.
- **Search** finds words in saved chats. Use date, conversation and speaker filters to narrow the results. Web search
  is a separate, optional feature. It sends search terms to the provider you choose.
- **Remember** saves a fact from a message. Use **Memory** to see where a fact came from, correct it or ask Altera
  to forget it. Corrections and forgetting can stop older chat from being used in future replies while keeping the
  visible conversation. [Memory controls](MEMORY_CONTROLS.md)
- **Our story** saves moments you choose and review. An imagined scene is marked separately from a real exchange.
  Optional reflection can suggest notes based on your messages. [Our story and reflection](OUR_STORY.md)
- **Check-ins** can leave a message from a companion while Altera and your model are running. Open the inbox to read
  or dismiss it, or add it to your chat. [Check-ins and rituals](PRESENCE.md)
- **Reply settings** change how long or varied your replies are. [Reply settings](REPLY_SETTINGS.md)

### Move a chat between Altera and SillyTavern

1. In SillyTavern, open **Manage chat files** and export a solo chat as JSONL.
2. In Altera, open the person you want to receive it. Choose **Chats**, select the file, and choose **Preview import**.
3. Review the speakers, message count and anything the import will skip. Choose **Import as new chat**, then **Open chat**.
   Use the same list to return to the previous conversation.

Altera keeps the displayed messages in file order, including Unicode, line breaks and ISO or Unix-millisecond timestamps.
Unsupported dates appear without a time. The preview reports alternate replies, attachments, hidden rows and metadata
that will be skipped. Importing saves history without sending a new message. Choose a solo chat with up to 10,000
text messages and an 8 MiB file. Importing an identical file for the same person points to the existing copy.

To go the other way, open the conversation in Altera and choose **Chats → Export this chat (.jsonl)**. In SillyTavern,
open the destination character and import the file from **Manage chat files**. The download contains saved chat text,
which is readable by anyone with a copy. [SillyTavern chat file guide](https://docs.sillytavern.app/usage/core-concepts/chatfilemanagement/)

### Ask about a screenshot

Use **Ask about a screenshot** by the chat composer, or paste one image into the composer. Choose a PNG or JPEG,
or select a window or screen in **Capture one frame**. The browser releases the capture after taking the frame.
Review the preview and model address, ask your question, and choose **Send screenshot and question** with a
vision-capable model. **Discard** clears an unsent preview.

For a text-only model, choose **Local OCR for text** and **Extract text locally**. Windows uses an installed OCR
language through Windows OCR. Other systems can use Tesseract on the Altera host's PATH. Edit the extracted text
before choosing **Send reviewed text and question**. Use vision for details that depend on the image, such as the
colour or selected state of a control.

The model receives the question and the reviewed evidence. Altera saves the question, any reviewed OCR text you
send, and the answer in the originating chat. An accepted request can finish there after you close the preview.
The screenshot is held in memory during processing. A remote
model may retain what you send. For another answer about the same image, open **Ask about a screenshot** again.
Images can be up to 8 MiB, 4 megapixels and 4096 pixels per side. Screen captures are resized to fit.

## Add a voice, a picture or your phone

| What you want | Where to start |
| --- | --- |
| Hear replies | Start Voice Lab and choose **Use Voice Lab for speech**, or install Altera's local Kokoro voice. [Voice](VOICE.md#a-local-voice) |
| Talk instead of type | Allow the microphone in your browser and install the local speech-recognition model. **Voice notes** lets you review a recording and its transcript before sending. [Microphone and voice notes](VOICE.md) |
| Talk hands-free | Turn on Voice, then choose **Call** below the chat. Speak, pause, and the reply plays; talk over it to interrupt. **Hang up** releases the microphone. [Call a companion](VOICE.md#call-a-companion) |
| Give them a face | Open their settings on Home to add a picture or have NPC Forge paint one. [Portraits](PORTRAITS.md) |
| Ask a companion for a picture in chat | Set up ComfyUI, open a companion with a portrait, and use the camera button. [Avatars and pictures](AVATARS.md) |
| Chat from your phone | Follow the private Tailscale setup on your PC and phone. [Android and Tailscale](ANDROID_TAILSCALE.md) |

## Keep a backup

Open **Settings → Privacy & Data → Backup and restore** to make a password-protected backup. Download a copy to
another drive and keep the password or recovery key separately. Altera's working files and ordinary chat exports
are readable by anyone who can open them. [Backup and restore](BACKUP_AND_RESTORE.md) · [Private storage](PRIVATE_STORAGE.md)

Review drafts when reopening an older tab or after restoring a backup. Your browser can keep a draft offline,
and Altera and the selected model need to be reachable before you can chat again.

[What stays on your PC and what leaves it](../README.md#what-stays-on-your-pc-and-what-leaves-it) lists the features
that send information to another service. [Responsible use](responsible-use.md) covers voice consent, licences and
AI labels. [How Altera keeps things safe](SAFETY.md) explains content checks, Kids mode and their limits.

## Troubleshooting

| If this happens | Try this |
| --- | --- |
| Altera will not start | Run `start.bat` from a terminal to read the error. Check [setup](SETUP.md) for help. |
| The model is missing or gives no reply | Open **Settings → Setup check**. Start the server you chose and select one of its downloaded models. |
| You cannot hear speech or use the microphone | Check the Voice switch, the speech service and your browser's sound and microphone permissions. [Voice](VOICE.md) |
| A memory needs review | Choose **Sources** to see the original message, then correct or forget it, or rebuild automatic memories. [Memory controls](MEMORY_CONTROLS.md) |
| A reply is slow | Open **Reply diagnostics** to see where the wait is. [Reply diagnostics](DIAGNOSTICS.md) |
| You see Backup recovery | Keep your backup folder and follow the on-screen instructions for the marked recovery archive. [Interrupted restore](BACKUP_AND_RESTORE.md#interrupted-restore-and-recovery) |
| You see an older page after updating | Close Altera's other tabs and reopen it. |

When reporting a bug, include the version from the top of Settings and an error message from `data/altera.log`
with anything personal removed. Use the [private reporting instructions](../SECURITY.md) for a security problem.
See the [changelog](../CHANGELOG.md) for version changes.

## Technical references

- [Architecture](ARCHITECTURE.md), [API reference](API_REFERENCE.md) and [storage schema](Database_Schema.md)
- [Encrypted backup format](ENCRYPTED_BACKUP_FORMAT.md), [voice transport](VOICE_TRANSPORT.md) and
  [local memory embeddings](LOCAL_EMBEDDINGS.md)
- [Contributing](../CONTRIBUTING.md)

## Licensing

Altera is released under the MIT License: see [LICENSE](../LICENSE). This repository holds only Altera's own code and content. Everything else is installed or downloaded onto your machine from its original source and keeps its own licence and terms.

**Python packages.** What `requirements.txt` installs, including the packages those bring with them, is under permissive licences (MIT, BSD, Apache-2.0, ISC, PSF, ZPL), with three exceptions. edge-tts is LGPL-3.0, certifi is MPL-2.0, and tqdm and orjson contain MPL-2.0 parts. Altera uses all of them unmodified.

**The local voice** (`voice/`, optional). Kokoro and misaki are Apache-2.0 and PyTorch is BSD-3-Clause. For English pronunciation, misaki also installs phonemizer-fork (GPL-3.0-or-later), espeakng-loader (which bundles the espeak-ng library, GPL-3.0-or-later) and num2words (LGPL). These go into `voice/.venv` only and run in the voice service's own process. Altera does not ship them. If you redistribute a `voice/.venv`, the GPL's terms apply to it.

**Models.** None ships with Altera. MiniLM and Whisper are downloaded by `setup.bat --models`, Kokoro and spaCy's English model by `voice\setup.bat`, and Silero comes inside a package:

- Kokoro-82M and its voices: Apache-2.0.
- spaCy's en_core_web_sm, which misaki uses for English pronunciation: MIT.
- The faster-whisper speech-recognition models: MIT.
- all-MiniLM-L6-v2, used for memory search: Apache-2.0.
- Silero VAD, which ships inside the faster-whisper package: MIT.

**The built-in picture engines.** SenseNova U1.6 and MOSS-Image Edit run in your ComfyUI, from files you put there
yourself ([which files](AVATARS.md#the-built-in-engines-sensenova-u16-and-moss-image-edit)): the U1.6 checkpoint and its
8-step LoRA, and MOSS-Image's SFT checkpoint, its edit LoRA, the Qwen3.5-9B text encoder and the FLUX.2 small VAE, all
Apache-2.0 ([MOSS-Image's licence](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT/blob/main/LICENSE)).
The prompt enhancer some SenseNova templates offer is a separate model under a different licence, and Altera does not use
it. Altera 1.1 and earlier used Mage-Flow-Edit, which Microsoft released for research only.

Chat models and other image checkpoints are your choice, so check each one's licence yourself. The workflow in `content/workflows/` names the models it expects but does not include them.

**Online services.** OpenRouter, OpenAI and Microsoft's online voices (edge-tts) are covered by those providers' terms, not by a licence. Using one sends your text to that provider.

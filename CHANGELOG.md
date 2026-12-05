# Changelog

What changed in each version of Altera, for the people using it. The version is shown at the bottom of Settings.

## 1.2.3 (2026-12-05)

Fixes from a second test on an NVIDIA laptop (RTX 5070, 8 GB).

- **A busy port no longer stops a new install, as 1.2.2 meant.** Setup writes `config.yaml` before Altera first starts,
  so 1.2.2 never took a free port by itself. Altera now counts its very first start from its saved conversations
  (there are none yet), so a new install from Setup.exe or the ZIP takes the first free port from 8775 to 8799 when
  another program has 8767.
- **Two Alteras no longer share a port on Windows.** A second Altera could start on a port another one was already
  using, and the browser then reached either of them. Altera now checks the port is really free first, and stops with
  the usual message if it isn't.
- **The port message appears once** in the console window, not twice.
- **Voice and a chat model on 32 GB.** [Voice](docs/VOICE.md#a-local-voice) explains why a reply can come without its
  voice while a local chat model is loaded.

## 1.2.2 (2026-12-05)

Fixes from a test on an NVIDIA laptop (RTX 5070, 8 GB).

- **A busy port no longer stops a new install.** If another program already uses port 8767 the first time Altera
  starts, Altera takes a free port between 8775 and 8799 and keeps it in `config.yaml`. After that, or for a port you
  chose, Altera says which program holds the port and how to give Altera another one, in its message box instead of
  "Open launcher.log".
- **Someone from NPC Forge brings their voice.** Importing a character from NPC Forge now offers the voice NPC Forge
  gives them: open their **Settings** on Home and choose **Review card voice**, the same review as a card's voice. NPC
  Forge asks Voice Lab for a Cast voice's file only then, so importing stays quick. A voice made from a person's
  recording still comes only from NPC Forge's own card dialog, which asks for permission and sends the card to Altera's
  inbox. A voice you chose before stays until you choose another.

## 1.2.1 (2026-12-02)

Pictures that keep less of your request and say plainly that an AI made them.

- **A picture no longer keeps its request.** ComfyUI used to write the whole request into each picture file: the scene,
  the companion's description and the names of the reference pictures. Altera now saves only the picture. The pictures
  you already have are cleaned once, the next time Altera starts.
- **Pictures are labelled as made by AI.** Each one carries the same label NPC Forge gives its pictures, and it names
  SenseNova U1.6 when that built-in engine drew it.

## 1.2.0 (2026-12-01)

A new built-in picture engine whose licence covers what you make with it, and a Delete button where you would look for it.

- **SenseNova U1.6 draws the pictures in chat.** It replaces Mage-Flow-Edit, which Microsoft released for research only.
  SenseNova U1.6 is Apache-2.0. It draws the picture, looks at it and corrects it, up to five times. With a starter
  character it kept the face, hair and age from the portrait in a cafe, on a beach and in a park. A picture took about
  20 s on a 32 GB GPU (30 s for the first) and used about 18 GB of video memory.
  [The built-in engine](docs/AVATARS.md#the-built-in-engine-sensenova-u16)
- **It needs two new files in ComfyUI.** If you make pictures in chat, add the SenseNova U1.6 checkpoint and its 8-step
  LoRA. NPC Forge 1.2's **Set up ComfyUI** offers them as **Pictures and edits with SenseNova U1.6**, and Settings names
  any that ComfyUI does not have. Your `config.yaml` needs no change. The Mage-Flow files can be deleted: Altera no
  longer reads them.
- **Quality changes only the size.** SenseNova's 8-step LoRA sets its own steps and guidance, so the `cfg` setting is no
  longer used. A workflow you chose for a level still runs as before, and falls back to SenseNova when it cannot run.
- **Living portraits follow NPC Forge 1.2.** NPC Forge 1.2 replaced its built-in Mage-Flow with MOSS-Image. A pal whose
  redraw engine was set to Mage-Flow now shows MOSS-Image on Home and uses it.
- **Delete is in each person's settings.** On Home, open someone's **Settings** and choose **Delete** at the bottom, then
  **Delete for good**. In a chat, **Settings → People & photos → Delete** does the same for the person whose chat is open.
  It deletes their chats, notes, memories and pictures in Altera and cannot be undone. Before, the only way was
  **Remove** under **Manage companions and pictures**.

## 1.1.0 (2026-11-30)

Talk hands-free, bring chats over from SillyTavern, read a card in another language, ask about a screenshot, and a
chat that fits a phone.

- **Call.** Choose **Call** below the chat to talk hands-free. Speak, pause for about a second, and Altera transcribes
  your words on this PC, sends them and plays the reply. Talk over a reply to interrupt it. **Hang up** releases the
  microphone. It needs Voice on and the local microphone models from Setup. Headphones help with speaker echo.
  [Call a companion](docs/VOICE.md#call-a-companion)
- **Chats.** The new **Chats** button opens a companion's saved conversations, so you can go back to an earlier one. It
  also exports a conversation as a SillyTavern chat file and imports a SillyTavern solo chat as a new conversation, after
  showing what it will import and what it will skip. On a phone, Chats is in the menu.
  [Move a chat between Altera and SillyTavern](docs/README.md#move-a-chat-between-altera-and-sillytavern)
- **Card text in another language.** In an imported character's settings on Home, **Card text** shows the card's
  description, personality and greeting, and **Show translation** asks your chat model for one of eight languages. The
  translation is for reading only: chat still uses the card as written.
  [Reading a card in another language](docs/CHARACTERS.md#reading-a-card-in-another-language)
- **Ask about a screenshot.** Paste, choose or capture one screenshot and ask about it. A vision model sees the picture
  with its metadata removed. For a text-only model, Altera reads the text on this PC first, and you review it before
  it is sent. [Ask about a screenshot](docs/README.md#ask-about-a-screenshot)
- **The chat fits a phone.** At 360 to 480 pixels wide, the chat header keeps its buttons, **Leave kids view** stays a
  readable button, and the message box keeps room to type.
- **Tighter limits on the model's tools.** A reply stops after three rounds of tool use and four calls in a round, reading a web
  page follows each redirect itself and checks the new address before connecting, and the workspace drawer refuses Windows stream names and aliased paths.
- The README opens with a short demo of adding a starter and chatting.
- [How Altera keeps things safe](docs/SAFETY.md#local-access-and-data) says that programs on this PC pass the browser
  request check on purpose.

## 1.0.1 (2026-11-27)

Fixes after 1.0.0, a safer Setup, and an easier first chat.

- **Setup keeps Altera working when a download fails.** The memory and microphone models and the local Kokoro voice are
  unticked unless you tick them. Altera is installed and ready for text chat before any of them starts; if one fails, Setup
  names it, Altera still opens, and running Setup again with that download ticked tries it again.
- **The first chat comes first.** After you connect a chat model, **Finish and choose a starter** takes you to the starter
  characters. Adding one opens a text chat with them, with a link to check the connection if there is no reply, and after
  the first reply Altera says where to choose a voice.
- **No cloned voices at the optional levels.** While an optional content level is on, Altera does not speak with a Voice Lab
  voice cloned from a person's recording, nor with a Cast voice whose origin Voice Lab does not report (Voice Lab 1.0.0
  and older). The reply stays as text and says why. Voices designed from words and the models' own voices still speak.
- An Altera that Setup.exe installed says to run Setup again and tick the local voice, or to use Voice Lab, where it said
  to run `voice\setup.bat`.
- Choosing a model names the LFM Open License's limit: free for companies under US$10 million in annual revenue.
- The issue forms match the other Fel's Studio apps', and questions go to Discussions.

## 1.0.0 (2026-11-26)

The first release. Altera is a companion app that runs on your own PC. You chat with pals and characters you make,
through a chat model you run yourself in LM Studio or Ollama, and the conversations, memories and notes stay in a folder
on your machine.

- **A Windows installer.** `FelsAltera-Setup-1.0.0.exe` brings its own Python, so nothing else needs installing first.
  It can also set up the memory and microphone models and the local Kokoro voice. In Settings, **Check for updates**
  finds a newer release when you ask, **Update now** installs it, and **Undo** goes back to the version before.
  [Windows setup and updates](docs/SETUP.md#windows-installer)
- **Help getting a chat model running.** Setup tells "not installed" apart from "installed but its server is off", and
  can start LM Studio's or Ollama's server after you say yes. It suggests one of the two models that did best on
  Altera's model test, Gemma 4 12B or LFM3 1.7B, by this PC's memory, and with Ollama it can download it, with
  progress and Stop. [Choosing a chat model](docs/CHOOSING_A_MODEL.md) has the test's results.
- **Two starter characters.** Ottilie Mere and Lorraine Malone, made with NPC Forge, are offered on Home with their
  pictures and a voice designed for Voice Lab. Nothing is added until you choose **Add**, and adding one goes through
  the same checks as importing a card.
- **Part of Fel's Studio,** four free apps that work together:
  - pals can speak with a ready voice from [Voice Lab](https://github.com/Fel101/fels-voice-lab), including the
    voices cast there from your own recordings, with each voice's licence shown;
  - characters sent from [NPC Forge](https://github.com/Fel101/fels-npc-forge) wait on Home as character cards, with
    their portrait, expressions, living portrait and voice, until you import or dismiss them;
  - **Meet someone new** rolls a companion in NPC Forge's Modern life setting, with a choice of gender;
  - the apps share the GPU: a light in the header shows which app is using it, and a reply waits, with a line saying
    why, while NPC Forge has the GPU to itself.
- **A new port.** New installs use `http://127.0.0.1:8767`. An existing `config.yaml` keeps its port, so a phone set up
  through Tailscale keeps working.
- **Everything in Altera itself is non-sexual.** Kids mode, the parent PIN and the kids view are as before. A setting
  from earlier copies of the source that is not part of the core now belongs to a separate add-on, and your saved
  data is kept.
- **Docs in plain words.** The [user guide](docs/README.md) was rewritten, with a page on
  [how Altera keeps things safe](docs/SAFETY.md) and one on [responsible use](docs/responsible-use.md).

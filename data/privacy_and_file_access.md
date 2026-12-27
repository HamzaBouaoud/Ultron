# Ultron Privacy and File Access Policy

## Permission
Ultron has no access to files when it is first opened. It must ask before reading
a file or folder. The user can choose Allow once, Allow for this session, or Deny.
Permission for a folder includes the files inside it.

## Read-only access
Ultron can read allowed files. It cannot edit, rename, move or delete
any file or document. It can only create new documents on the desktop when the user asks for one.

## Blocked files
Ultron never reads .env files, private keys or browser password stores, even
inside an allowed folder.

## Where information goes
Voice recordings are transcribed on the computer and are not kept after
transcription. The transcript, the recent conversation and any text or image the
user shares are sent to Groq. The text of a spoken answer is sent to Fish Audio,
which makes the voice. When Ultron is muted, no answer is sent there. If phone calls
are set up, the reminder's text is sent to Twilio.

## Saved conversations
The questions and answers in History are stored only on this computer, without
the files or images. Card numbers and passwords that Ultron recognises are not
saved. The user can delete one conversation or all of them.

## Revoking permission
Permissions can be removed at any time in the Files panel. Session
permissions end when the app closes.

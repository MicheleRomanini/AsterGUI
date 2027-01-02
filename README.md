# AsterGUI

A lightweight desktop Asterisk configuration editor for a home-network router.
It uses Python's standard library and the system OpenSSH client; it does not
need Paramiko or other Python packages.

## Run

```bash
python3 AsterGUI.py
```

Requires Python 3 with Tkinter, the OpenSSH `ssh` client, and an Asterisk router
reachable over SSH. The router defaults to the detected gateway, user `root`,
and a blank password field.

## Use

1. Enter the router's SSH password and choose **Load configuration** once.
   AsterGUI loads `pjsip.conf` and the related Asterisk files used by the
   editor. PJSIP is required; unavailable optional files are reported and their
   controls remain unavailable. The Extensions page lists local endpoints and
   supports Add, Edit, Duplicate, and Remove. Edit groups authentication,
   dialplan context, codecs, DTMF, NAT, media, registrations, caller ID,
   voicemail notification, and pickup groups in one scrollable form. Duplicate
   asks for a new SIP password.
2. Use the `?` buttons for option explanations and exact manual file/section
   locations. The Common features page edits transfer/pickup settings in
   `features.conf` and parking-lot settings in `res_parking.conf`. Its
   voicemail section lists and supports adding, editing, and removing mailbox
   definitions in `voicemail.conf`; set the related PJSIP `mailboxes` option
   for message-waiting notifications. Dialplan rules in `extensions.conf` are
   exposed in Text View only because pattern and priority ordering cannot
   safely be treated as ordinary key/value fields.
3. Use **Check configuration** for basic cross-file, codec, feature-code, and
   parking checks. **Save & Reload** stages the feature forms and updates only
   changed files. PJSIP saves verify server codecs and linked auth/AOR/transport
   objects. Reload results are reported; failed reloads report the error and
   restore that file's backup. If a later file fails, the message identifies
   files already applied. `res_parking.conf` requires a manual reload, while
   `asterisk.conf` requires an Asterisk restart. **Discard & reload** discards
   local edits and fetches the files from the router again.

The Advanced text tab has direct file buttons for all loaded configs. Its
PJSIP editing path preserves comments, `#include` lines, unrelated sections,
and unchanged repeated options. Passwords and file contents remain in memory
only. OpenSSH's `accept-new` policy trusts the first host key seen for a router
and checks it on later connections, so verify the router's identity through a
trusted channel before connecting. Remote backups use the `.astergui.bak`
suffix alongside each configuration.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

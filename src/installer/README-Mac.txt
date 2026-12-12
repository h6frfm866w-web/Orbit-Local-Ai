NYVORRA v1.2 FOR MAC
=================

FREE SOFTWARE, PROVIDED AS IS, WITH NO WARRANTY. USE AT YOUR OWN RISK.
Terms and privacy: https://h6frfm866w-web.github.io/Orbit-Local-Ai/

Access levels: Nyvorra, Beta (free, adds pictures and videos: Settings, Join
Beta), Alpha and Admin (need a NYV- code). Fix my PC is for Windows only.
To install, double-click "Install Nyvorra.command" (or "Install Orbit.command":
they are the same file).

Nyvorra is an AI app that runs on your own Mac. It chats, writes code, draws
pictures and short videos, makes songs, builds apps (like a file organizer),
searches the web, makes games (browser games and whole Roblox games), designs
3D-printable STL models, and has a task manager. You can use
it from your phone over your home Wi-Fi too.

Needs: a Mac with an Apple chip (M1 or newer), macOS 14 Sonoma or newer, about
15 GB of free space, and internet for the install (about 10 GB of downloads).
Intel Macs work too, but without pictures.


INSTALL (once, about 20 to 60 minutes)
--------------------------------------
1. Move this whole Nyvorra folder where you want to keep it, for example your
   home folder or Documents. Don't move it after installing.
2. Double-click "Install Orbit.command".

   The Mac will probably say "Apple could not verify Install Orbit.command
   is free of malware". That's normal for apps that aren't sold through
   Apple: Nyvorra isn't signed with a paid Apple developer certificate. To
   open it anyway:
     a. Click Done.
     b. Open System Settings, then Privacy & Security.
     c. Scroll down to Security. It says "Install Orbit.command" was
        blocked. Click Open Anyway, then Open Anyway again, and type your
        Mac password.
   (Another way: open Terminal, type  bash  and a space, drag
   "Install Orbit.command" into the Terminal window, and press Return.)

   If the Mac asks whether Terminal may use your Downloads or Documents
   folder, click Allow.
   Already have Nyvorra on this Mac? The installer finds it and just updates it
   (seconds, no downloads).
3. Wait for "All done". It downloads Python, the AI engine and the models.
   You can run it again any time to finish downloads that didn't complete.
   You only see the Apple warning once: the installer marks the rest of
   Nyvorra as safe, so the Nyvorra app opens normally afterwards.


START NYVORRA
-----------
Open Nyvorra from Launchpad, Spotlight, or the Nyvorra icon on your desktop. A
Terminal window opens (that's Nyvorra's engine, keep it open) and Nyvorra opens in
your browser. To quit, close the Terminal window.
The first time, the Mac asks whether Python may accept incoming network
connections. Click Allow, so your phone can connect. It may also ask whether
Terminal may find devices on your local network. Click Allow, so Nyvorra can
find your PC (for updates and pictures). Missed it? System Settings, Privacy
& Security, Local Network, and turn on Terminal.


THE MODELS (menu at the top of the chat, fastest to strongest)
----------------------------------------------------------------
  Vyra      Picks for you.
  On your Mac:
  Zyp       Fastest.
  Tavi      Smart and quick. Can look at pictures.
  Codyx     Code, games, Roblox and 3D.
  Brontix   The biggest model your Mac can run. Smarter, but slower. On a Mac
            with 8 GB it's slow, because it barely fits.
  Online (free Ollama account, Settings, Online, Connect):
  Vortan, Draxis, Omnyx   Much smarter than the Mac models. Omnyx is the
            strongest your free plan allows.

On a Mac with 8 GB, Vortan, Draxis and Omnyx are the best choice for big jobs
like Roblox games and 3D models, because they run online and don't use the
Mac's memory.


MODES
-----
  Chat, Code, Imagine (pictures and videos), Music, Game (browser or Roblox),
  3D and App. They work the same as on the PC. The 3D engine (OpenSCAD) downloads itself the first
  time you make a 3D model. Pictures take about a minute each on an 8 GB Mac
  (Best quality takes about 3 minutes, because it adds a detail pass).
  Short picture ideas are turned into detailed prompts automatically, which
  makes much better pictures (Settings, Pictures, to turn that off).


PICTURES
--------
Nyvorra sets up pictures by itself (the picture model and the safe-picture
filter, about 3 GB). You don't need to download anything:
  - If your PC has Nyvorra with pictures and is on the same Wi-Fi, the Mac
    copies them from the PC in a minute or two. Keep Nyvorra open on the PC.
  - Otherwise the Mac downloads them (5 to 20 minutes). If the internet drops
    out, it carries on where it stopped, and tries again by itself every 20
    minutes until it's done.
  - Or bring them over yourself, for example on a USB stick: copy the folders
    "image" and "safety" from the "models" folder inside Nyvorra on the PC into
    the "models" folder inside Nyvorra on the Mac. Nyvorra finds them by itself.
You can see how far it got in Imagine, under the message box.
Pick a style for each picture: Auto, Real, Anime or Cartoon. Every picture is
checked by the safe-picture filter, in every style. Ideas the filter would hide
are stopped straight away instead of after drawing, and Improve prompt turns an
idea into a family-friendly one.


SONGS AND VIDEOS
----------------
Songs need a graphics card or a Mac with 16 GB, so on a Mac with 8 GB your PC
makes them: open Nyvorra on the PC (same Wi-Fi), go to Music mode on the Mac and
press "Use <your PC>", then press Allow on the PC. After that, songs and videos
you make on the Mac are made on the PC and come back to the Mac.
Without the PC, the Mac makes small videos itself (a few minutes each, no
sound).


APPS
----
App mode builds small apps that open in their own window, like a file
organizer. They never delete files (they move them to a "Removed by app"
folder) and every change can be undone. My apps lists them.


UPDATES
-------
Nyvorra checks its website (GitHub) for updates by itself. You can also
download an update file (Orbit-<version>.zip) from the website, then in Nyvorra
open Settings, Updates, press "Install an update file" and pick it. Nyvorra checks the file is a real Nyvorra
update, tests it, installs it and restarts by itself (about 10 seconds).
Your other computers with Nyvorra on the same Wi-Fi (like your PC) then update
themselves, now or the next time they're on. Your chats, pictures and
settings stay. The old files are kept in app/backup-<old version>.

IF SOMETHING GOES WRONG
-----------------------
- installer/install-log.txt     what the installer did
- app/data/ollama.log           the AI engine
- app/data/selftest.json        Nyvorra's own checks each time it starts
- app/data/update-log.txt       every update Nyvorra installed or refused
- Moved the folder? Run Install Orbit.command again.

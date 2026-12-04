Reachy Mini Lite SDK — ARM64 Ubuntu 22.04

Installed: reachy-mini 1.15.1, Python 3.12.16, GStreamer 1.28.9.
The environment is isolated from Ubuntu's Python and GStreamer libraries.
Keep this ReachyMini folder in its current location; the environment uses absolute paths.

DESKTOP CONTROLS
Open Reachy Mini Controls from the desktop or applications menu. Select Turn on in the robot
panel to connect and wake Reachy. Turn off stops a running app, puts Reachy
to sleep and stops the motor service. The Lite power switch controls wall power. The panel shows USB devices and the live
3D pose when connected. Select a tool beside the robot to open Apps, Camera &
audio, Pose, Moves or Settings. On narrow windows the tools appear below it.

FIRST RUN
1. Open the desktop shortcut "Reachy Mini USB Setup" and enter your Ubuntu
   administrator password. This installs USB rules and adds you to dialout.
2. Log out of Ubuntu and back in, then unplug/replug the robot USB data cable.
3. Open "Reachy Mini Lite - Motors". Keep its terminal open.
4. Open "Reachy Mini SDK" and run:
       python examples/check_connection.py

The Motors shortcut starts the service without automatically waking the robot.
The connection example only reads positions; it does not command movement.
The local REST API is at http://127.0.0.1:8000/docs while the service is running.

CAMERA AND AUDIO
The Camera & audio tab opens the Lite camera over USB. It can record a short
WAV, play a WAV through Reachy, and adjust microphone and speaker levels.
Show sound direction reads speech direction from the microphone array until
you close the meter or switch tabs. The arrow appears during detected speech.
The motor service starts with --no-media. Local catalog apps using SDK 1.15.1
can open the Lite USB camera and audio directly after the next motor service
restart. Leaving the Camera & audio tab closes its preview and releases the
USB camera for apps. From Apps, select Installed, choose reachy_media_check,
and click Start to check each device through the SDK.
Apps that explicitly disable media keep that setting. Remote WebRTC streaming
requires additional GStreamer plugins.
Guide: https://huggingface.co/docs/reachy_mini/SDK/gstreamer-installation

USE FROM AN EXISTING BASH TERMINAL
Source activate.sh from this folder, then use python or reachy-mini-daemon.
SDK guide: https://huggingface.co/docs/reachy_mini/SDK/quickstart

USB setup changes /etc/udev/rules.d/99-reachy-mini.rules and your dialout group
membership. If an existing rules file is found, it is backed up before replacement.
No system Python packages or Ubuntu GStreamer packages were changed.

VERIFIED
SDK import and Python dependency check passed. A mock daemon started,
served its status endpoint, and accepted an SDK WebSocket connection with
joint-position reads. The user verified USB joint readings, wake-up and antenna motion.
Desktop checks captured a 1920 × 1080 camera frame and stereo microphone audio.
The USB driver reported active speaker playback and the user confirmed audibility.
The local daemon launcher routes bundled wake/sleep sounds to Reachy at the
SDK choreography cues. These sounds require a fresh daemon process.

RELEASING AN UPDATE
Prepend a release to RELEASE_NOTES.txt with the new version on its own first
line, followed by the date and user-visible changes. Keep older entries below.
Run ./build-ubuntu-app.sh to build the package, then ./install-ubuntu-app.sh
to install that release. The window reads the notes bundled with its own copy.

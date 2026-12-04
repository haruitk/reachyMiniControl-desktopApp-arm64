# Reachy Mini Controls for Ubuntu ARM64

A desktop app for the USB Reachy Mini Lite. It includes motor controls, a live 3D model and USB camera preview, microphone and speaker tools, app management, and Hugging Face account linking.

## Build and install

This source checkout targets an already prepared Reachy Mini SDK directory with the layout described in [README.txt](README.txt). The desktop package uses that directory for the robot daemon, SDK environment, and robot assets. See [release notes](RELEASE_NOTES.txt) for version history.

From the prepared source directory on Ubuntu ARM64, build the native model renderer, package the app, and install it.

```sh
cc -O2 -fPIC -shared mesh_render.c -o mesh_render.so -lm
./build-ubuntu-app.sh
./install-ubuntu-app.sh
```

The generated Debian package is written to the parent directory. The installed launcher accepts `REACHY_MINI_HOME` for an alternate prepared SDK directory. The standalone desktop shortcut templates reference the original workstation's SDK path.

The app icon comes from Pollen Robotics’ reachy-mini-desktop-app and is distributed under the Apache License 2.0.

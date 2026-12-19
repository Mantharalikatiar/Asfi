[app]
title = Asfi
package.name = asfi
package.domain = org.asfi

source.dir = .
source.include_exts = py,png,kv
source.exclude_dirs = bin,.buildozer,.github,__pycache__,tests

version = 1.0
requirements = python3,kivy==2.3.0

orientation = portrait
fullscreen = 0

icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/presplash.png
android.presplash_color = #000000

# Works on older phones (Android 5.0+)
android.minapi = 21
android.api = 33
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = True

# Pinned for a repeatable build
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1

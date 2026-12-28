#!/usr/bin/env bash
# Build the beta app and install it on the phone, over Wi-Fi or USB, keeping its data.
# Set ANDROID_SERIAL to choose a device when several are connected.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"
# The system Java may lack a compiler, so prefer the JDK kept beside the SDK.
if [[ -z "${JAVA_HOME:-}" && -x "$HOME/Android/jdk/bin/javac" ]]; then
    export JAVA_HOME="$HOME/Android/jdk"
fi
adb="$(command -v adb || echo "$ANDROID_HOME/platform-tools/adb")"
apk=app/build/outputs/apk/debug/app-debug.apk

./gradlew :app:assembleDebug
version="$(sed -n 's/.*versionName = "\(.*\)".*/\1/p' app/build.gradle.kts)"
named="app/build/outputs/immersion-tools-$version.apk"
cp "$apk" "$named"
apk="$named"

# A paired phone connects by itself, a few seconds after adb starts.
serial="${ANDROID_SERIAL:-}"
"$adb" start-server
for _ in {1..10}; do
    [[ -n "$serial" ]] && break
    serial="$("$adb" devices | awk '$2 == "device" && !found { print $1; found = 1 }')"
    [[ -n "$serial" ]] || sleep 1
done

if [[ -z "$serial" ]]; then
    "$adb" devices -l >&2
    cat >&2 <<MSG
The app was built, but no phone was found. On the phone, check that
Developer options > Wireless debugging is on and that it is on the same Wi-Fi
as this computer, or plug it in with USB debugging on. Then run this again.
APK: $PWD/$apk
MSG
    exit 1
fi

# Never uninstall to get past an error here: that erases the books and settings.
"$adb" -s "$serial" install -r "$apk"
echo "Installed on $("$adb" -s "$serial" shell getprop ro.product.model | tr -d '\r')."

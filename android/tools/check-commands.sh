#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/tests
# Android includes org.json. Supply an equivalent implementation to the host JVM only.
lib=build/tests/json.jar
if [[ ! -f "$lib" ]]; then
    curl -fsSL https://repo.maven.apache.org/maven2/org/json/json/20240303/json-20240303.jar -o "$lib"
fi
echo "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed  $lib" | sha256sum -c -
javac -encoding UTF-8 --release 17 -cp "$lib" -d build/tests \
    app/src/main/java/dev/abhilab/jarvis/PhoneCommands.java tests/PhoneCommandChecks.java \
    app/src/main/java/dev/abhilab/jarvis/BriefingSources.java tests/BriefingChecks.java
java -cp "$lib:build/tests" dev.abhilab.jarvis.PhoneCommandChecks
java -cp "$lib:build/tests" dev.abhilab.jarvis.BriefingChecks

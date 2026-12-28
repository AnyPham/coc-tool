#!/bin/bash
# Dựng app: ./dung.sh [tác vụ gradle...]
cd "$(dirname "$0")" && export JAVA_HOME="C:/Program Files/Java/jdk-17"
G=$(ls -d ~/.gradle/wrapper/dists/gradle-8.5-bin/*/gradle-8.5/bin/gradle)
"$G" --console=plain "${@:-:app:assembleDebug}" > dung.log 2>&1; grep -E "^e:|^w:.*error|BUILD|FAILED|What went wrong" -A3 dung.log | head -40

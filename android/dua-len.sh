#!/bin/bash
# Dựng bản cho điện thoại (arm64) rồi đưa lên thẻ (tag) apk. Thẻ đó mỗi lần là một tệp mới, không giữ bản cũ cho khỏi nặng.
# Đẩy xong nhánh main thì GitHub tự lấy tệp này kèm vào trang tải. Khóa ký nằm ở máy này (~/.android/debug.keystore): mất khóa thì ai cài rồi phải gỡ ra cài lại.
cd "$(dirname "$0")" || exit 1
APK=app/build/outputs/apk/release/app-release.apk
rm -f "$APK"
./dung.sh -Pphone :app:assembleRelease
[ -f "$APK" ] || exit 1
SIZE=$(stat -c %s "$APK")
echo "$((SIZE / 1000000)) MB"
[ "$1" = "thu" ] && exit 0
BOX=$(mktemp -d)
split -b 45M "$APK" "$BOX/coc-tool.apk."   # GitHub chỉ nhận tệp dưới 100 MB, lúc gom vào trang tải thì nối lại
sed -n 's/.*versionCode = \([0-9]*\).*/\1/p' app/build.gradle.kts > "$BOX/ban.txt"
[ -s "$BOX/ban.txt" ] || exit 1   # app xem số này để biết có bản mới
NAME=$(git config user.name) MAIL=$(git config user.email) URL=$(git remote get-url origin) WHO=$(git config credential.https://github.com.username)
cd "$BOX" && git init -q && git config user.name "$NAME" && git config user.email "$MAIL" && git config credential.https://github.com.username "$WHO" \
    && git add . && git commit -qm "App Android, bản $(cat ban.txt)" && git push -qf "$URL" HEAD:refs/tags/apk && echo "Đã đưa lên."
rm -rf "$BOX"

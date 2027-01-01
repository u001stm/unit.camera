set -eu
cd "$(dirname "$0")"
: "${JARS:?set JARS to an absolute empty tools directory}"
mkdir -p "$JARS"
while read -r digest file; do
 case "$file" in
  android-all*) group=org/robolectric; artifact=android-all ;;
  kotlin-*) group=org/jetbrains/kotlin; artifact=${file%-*} ;;
  kotlinx-*) group=org/jetbrains/kotlinx; artifact=${file%-*} ;;
  annotations*) group=org/jetbrains; artifact=annotations ;;
  trove4j*) group=org/jetbrains/intellij/deps; artifact=trove4j ;;
  *) exit 1 ;;
 esac
 version=${file#"$artifact"-}
 curl -fsSL "https://repo.maven.apache.org/maven2/$group/$artifact/${version%.jar}/$file" -o "$JARS/$file"
done < jars.sha256
here=$(pwd)
(cd "$JARS" && sha256sum -c "$here/jars.sha256")

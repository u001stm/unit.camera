set -eu
cd "$(dirname "$0")"
: "${JARS:?directory with pinned Maven jars required}"
here=$(pwd)
(cd "$JARS" && sha256sum -c "$here/jars.sha256")
out=$(mktemp -d)
java -cp "$JARS/*" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect -classpath "$JARS/kotlin-stdlib-2.1.10.jar:$JARS/android-all-14-robolectric-10818077.jar" src/main/java/unit/camera/*.kt Check.kt -d "$out"
java -cp "$out:$JARS/*" CheckKt

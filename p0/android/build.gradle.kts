plugins {
    id("com.android.application") version "8.7.3"
    id("org.jetbrains.kotlin.android") version "2.1.10"
}
android {
    namespace="unit.camera"
    compileSdk=35
    defaultConfig { minSdk=26; targetSdk=35; versionCode=1; versionName="0.1" }
}

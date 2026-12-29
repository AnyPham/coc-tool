import java.util.Properties

plugins { id("com.android.application"); id("org.jetbrains.kotlin.android"); id("com.chaquo.python") }

val game = project.findProperty("game") ?: "com.farlightgames.pgame.gp.vn"   // -Pgame=... để thử với game giả
val here = Properties().apply { rootProject.file("local.properties").inputStream().use(::load) }

android {
    namespace = "vn.coctool"
    compileSdk = 34
    defaultConfig {
        applicationId = "vn.coctool"
        minSdk = 30   // từ Android 11 dịch vụ Trợ năng mới chụp được màn hình
        targetSdk = 35   // thấp hơn Android đang dùng quá 2 bậc thì Play Protect cảnh báo lúc cài
        versionCode = 13
        versionName = "1.3"
        buildConfigField("String", "GAME", "\"$game\"")
        manifestPlaceholders["game"] = game
        ndk { abiFilters += if (project.hasProperty("phone")) listOf("arm64-v8a") else listOf("arm64-v8a", "x86_64") }
    }
    buildTypes { release { signingConfig = signingConfigs.getByName("debug") } }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { buildConfig = true }
    lint { checkReleaseBuilds = false }
    sourceSets["main"].assets.srcDir(layout.buildDirectory.dir("gom"))
}

val gom by tasks.registering(Exec::class) {
    commandLine("$rootDir/../.venv/Scripts/python.exe", "-X", "utf8", "$rootDir/gom.py", layout.buildDirectory.dir("gom").get().asFile.path, game)
}
tasks.named("preBuild") { dependsOn(gom) }

chaquopy {
    defaultConfig {
        version = "3.10"
        buildPython(here.getProperty("python"))
        pip { install("numpy==1.26.2"); install("opencv-python==4.5.1.48") }
    }
}

dependencies { implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0") }

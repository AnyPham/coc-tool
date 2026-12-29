import java.util.Properties

plugins { id("com.android.application"); id("org.jetbrains.kotlin.android"); id("com.chaquo.python") }

val game = project.findProperty("game") ?: "com.farlightgames.pgame.gp.vn"   // -Pgame=... để thử với game giả
val va = project.findProperty("va") ?: "https://raw.githubusercontent.com/AnyPham/coc-tool/"   // -Pva=http://127.0.0.1:8000/ để thử bản vá để ở máy này
val here = Properties().apply { rootProject.file("local.properties").inputStream().use(::load) }

android {
    namespace = "vn.coctool"
    compileSdk = 34
    defaultConfig {
        applicationId = "vn.coctool"
        minSdk = 30   // từ Android 11 dịch vụ Trợ năng mới chụp được màn hình
        targetSdk = 35   // thấp hơn Android đang dùng quá 2 bậc thì Play Protect cảnh báo lúc cài
        versionCode = 16   // chỉ tăng khi phần Kotlin đổi, và phải bằng số bản mới nhất trong coc/cac-ban.json; phần Python thì có bản vá
        versionName = "1.6"
        buildConfigField("String", "GAME", "\"$game\"")
        buildConfigField("String", "VA", "\"$va\"")
        manifestPlaceholders["game"] = game
        manifestPlaceholders["clear"] = "$va".startsWith("http:")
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

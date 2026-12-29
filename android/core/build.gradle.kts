import java.net.URI
import java.security.MessageDigest

plugins {
    id("org.jetbrains.kotlin.jvm")
}

kotlin {
    compilerOptions { jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17 }
}
java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

dependencies {
    api("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.11.0")
    implementation("org.jsoup:jsoup:1.24.1")
    implementation("com.atilika.kuromoji:kuromoji-ipadic:0.9.0")
    // The app brings the Android build of this; the tests run the desktop one.
    compileOnly("com.microsoft.onnxruntime:onnxruntime:1.32.0")
    testImplementation("com.microsoft.onnxruntime:onnxruntime:1.32.0")
    testImplementation(kotlin("test"))
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.11.0")
    compileOnly("org.json:json:20250517") // part of Android
    testImplementation("org.json:json:20250517")
}

/** The OCR models, too big for git. Downloaded once to android/models and checked. */
val ocrModels by tasks.registering {
    val source = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx"
    val models = mapOf(
        "PP-OCRv6/det/PP-OCRv6_det_small.onnx" to "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f",
        "PP-OCRv6/rec/PP-OCRv6_rec_small.onnx" to "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884",
        "PP-OCRv5/rec/latin_PP-OCRv5_rec_mobile.onnx" to "b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a",
    )
    val folder = rootProject.file("models/ocr")
    inputs.property("models", models)
    outputs.dir(folder)
    outputs.upToDateWhen { models.keys.all { folder.resolve(it.substringAfterLast('/')).exists() } }
    doLast {
        fun sha256(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        for ((path, checksum) in models) {
            val file = folder.resolve(path.substringAfterLast('/'))
            if (file.exists() && sha256(file.readBytes()) == checksum) continue
            val bytes = URI("$source/$path").toURL().openStream().use { it.readBytes() }
            check(sha256(bytes) == checksum) { "$path is not the expected file" }
            file.writeBytes(bytes)
        }
    }
}

// The desktop app's lists, so that both apps count words alike.
tasks.processResources {
    from(rootProject.file("../src/immersion_app/words")) { into("words") }
}

tasks.test {
    dependsOn(ocrModels)
    inputs.dir(rootProject.file("models/ocr"))
    // Optional, to try real books: a folder with *.epub, and *.json made from PDFs.
    System.getenv("BOOKS")?.let { systemProperty("books", it) }
    systemProperty("ocr.models", rootProject.file("models/ocr").path)
    maxHeapSize = "1g"
    useJUnitPlatform()
    // Shared with the desktop app's pytest suite: both must build the same cards.
    val fixture = rootProject.file("../tests/fixtures/mining_parity.json")
    inputs.file(fixture)
    systemProperty("parity.fixture", fixture.path)
    val counting = rootProject.file("../tests/fixtures/counting_parity.json")
    inputs.file(counting)
    systemProperty("counting.fixture", counting.path)
    val log = rootProject.file("../tests/fixtures/log_parity.json")
    inputs.file(log)
    systemProperty("log.fixture", log.path)
}

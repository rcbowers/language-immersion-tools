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
    implementation("com.atilika.kuromoji:kuromoji-ipadic:0.9.0")
    testImplementation(kotlin("test"))
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.11.0")
    testImplementation("org.json:json:20250517")
}

tasks.test {
    useJUnitPlatform()
    // Shared with the desktop app's pytest suite: both must build the same cards.
    val fixture = rootProject.file("../tests/fixtures/mining_parity.json")
    inputs.file(fixture)
    systemProperty("parity.fixture", fixture.path)
}

pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode = RepositoriesMode.FAIL_ON_PROJECT_REPOS
    repositories {
        google()
        mavenCentral()
        maven("https://maven.ghostscript.com") {
            content { includeGroup("com.artifex.mupdf") }
        }
        maven("https://jitpack.io") {
            content { includeGroup("com.github.ankidroid") }
        }
    }
}
rootProject.name = "immersion-tools"
include(":app", ":core")

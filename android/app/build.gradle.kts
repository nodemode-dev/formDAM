import groovy.json.JsonSlurper

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

val repoRoot: File = rootDir.parentFile
val packageVersion = (JsonSlurper().parse(File(repoRoot, "frontend/package.json")) as Map<*, *>)["version"] as String
val appVersion = (findProperty("formdamVersion") as String?)?.takeIf { it.isNotBlank() } ?: packageVersion
val numbers = appVersion.substringBefore('-').split('.').map { it.toIntOrNull() ?: 0 } + listOf(0, 0, 0)
val stagedPython = File(rootDir, "staged/python")
val stagedPrograms = File(rootDir, "staged/jniLibs")
val wheels = File(rootDir, "staged/wheels")
fun signing(name: String): String? = listOf("FORMAI_ANDROID_$name", "FORMDAM_ANDROID_$name", "FORMPDF_ANDROID_$name")
    .firstNotNullOfOrNull { key -> System.getenv(key)?.takeIf { it.isNotBlank() } }
val keystore = signing("KEYSTORE")?.takeIf { File(it).isFile }

android {
    namespace = "ai.nodemode.formdam"
    compileSdk = 35

    defaultConfig {
        applicationId = "ai.nodemode.dam"
        minSdk = 34
        targetSdk = 35
        versionCode = numbers[0] * 1_000_000 + numbers[1] * 1_000 + numbers[2]
        versionName = appVersion
        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }

    signingConfigs {
        if (keystore != null) {
            create("release") {
                storeFile = File(keystore)
                storePassword = signing("KEYSTORE_PASSWORD")
                keyAlias = signing("KEY_ALIAS")
                keyPassword = signing("KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName(if (keystore != null) "release" else "debug")
        }
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    packaging {
        jniLibs {
            useLegacyPackaging = true
        }
    }

    sourceSets {
        getByName("main") {
            jniLibs.srcDir(stagedPrograms)
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

chaquopy {
    defaultConfig {
        version = "3.13"
        pip {
            options("--find-links", wheels.absolutePath)
            install("-r", File(repoRoot, "backend/requirements_android.txt").absolutePath)
        }
        extractPackages("app", "formdam_res")
    }
    sourceSets {
        getByName("main") {
            setSrcDirs(listOf(stagedPython.absolutePath))
        }
    }
}

dependencies {
    implementation("androidx.appcompat:appcompat:1.7.1")
    implementation("androidx.activity:activity-ktx:1.10.1")
    implementation("androidx.webkit:webkit:1.14.0")
}

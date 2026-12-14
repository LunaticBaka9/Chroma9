import java.io.FileInputStream
import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val keystorePropsFile = rootProject.file("keystore.properties")
val keystoreProps = Properties().apply {
    if (keystorePropsFile.isFile) {
        FileInputStream(keystorePropsFile).use { load(it) }
    }
}

val fixedStorePath = (keystoreProps.getProperty("storeFile")
    ?: System.getenv("LOFI_KEYSTORE_PATH"))?.trim().orEmpty()
val fixedStorePassword = (keystoreProps.getProperty("storePassword")
    ?: System.getenv("LOFI_STORE_PASSWORD"))?.trim().orEmpty()
val fixedKeyAlias = (keystoreProps.getProperty("keyAlias")
    ?: System.getenv("LOFI_KEY_ALIAS"))?.trim().orEmpty()
val fixedKeyPassword = (keystoreProps.getProperty("keyPassword")
    ?: System.getenv("LOFI_KEY_PASSWORD"))?.trim().orEmpty()

val fixedKeystoreFile = if (fixedStorePath.isNotEmpty()) {
    val direct = file(fixedStorePath)
    if (direct.isFile) direct else rootProject.file(fixedStorePath)
} else null

val hasFixedKeystore = fixedKeystoreFile != null &&
    fixedKeystoreFile.isFile &&
    fixedStorePassword.isNotEmpty() &&
    fixedKeyAlias.isNotEmpty() &&
    fixedKeyPassword.isNotEmpty()

android {
    namespace = "com.lofistudio.android"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.lunaticbaka.chroma9"
        minSdk = 26
        targetSdk = 35
        versionCode = 3
        versionName = "0.2.0-chroma9"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    applicationVariants.all {
        val variantName = name
        outputs.all {
            val outImpl = this as? com.android.build.gradle.internal.api.BaseVariantOutputImpl
            if (outImpl != null) {
                outImpl.outputFileName = if (variantName == "release") {
                    "Chroma9.apk"
                } else {
                    "Chroma9-$variantName.apk"
                }
            }
        }
    }

    signingConfigs {
        getByName("debug") {
            enableV1Signing = true
            enableV2Signing = true
            enableV3Signing = true
        }
        if (hasFixedKeystore) {
            create("lofiFixed") {
                storeFile = fixedKeystoreFile
                storePassword = fixedStorePassword
                keyAlias = fixedKeyAlias
                keyPassword = fixedKeyPassword
                enableV1Signing = true
                enableV2Signing = true
                enableV3Signing = true
            }
        }
    }

    buildTypes {
        debug {
            if (hasFixedKeystore) {
                signingConfig = signingConfigs.getByName("lofiFixed")
            }
        }
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            if (hasFixedKeystore) {
                signingConfig = signingConfigs.getByName("lofiFixed")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(composeBom)

    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.activity:activity-compose:1.9.3")

    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")

    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")

    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test:core-ktx:1.6.1")
}

package com.lofistudio.android

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import com.lofistudio.android.ui.StudioScreen
import com.lofistudio.android.ui.theme.LoFiStudioTheme
import com.lofistudio.android.viewmodel.StudioViewModel

class MainActivity : ComponentActivity() {

    private val studioViewModel: StudioViewModel by viewModels()

    // Primary: Android Photo Picker (Android 13+ / AndroidX fallback)
    private val pickVisualMediaLauncher = registerForActivityResult(
        ActivityResultContracts.PickMultipleVisualMedia(20)
    ) { uris ->
        handlePickedUris(uris)
    }

    // Fallback: SAF Document Picker supporting images & videos across all devices/containers
    private val openDocumentsLauncher = registerForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments()
    ) { uris ->
        handlePickedUris(uris)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        setContent {
            LoFiStudioTheme {
                StudioScreen(
                    viewModel = studioViewModel,
                    onImportClick = { launchNativeMediaPicker() }
                )
            }
        }
    }

    private fun launchNativeMediaPicker() {
        // Prefer SAF OpenMultipleDocuments so persistable URI read permissions work reliably
        // across Photo Picker and desktop/container Android environments (e.g. Droidloom).
        runCatching {
            openDocumentsLauncher.launch(arrayOf("image/*", "video/*"))
        }.onFailure {
            runCatching {
                pickVisualMediaLauncher.launch(
                    PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo)
                )
            }
        }
    }

    private fun handlePickedUris(uris: List<Uri>) {
        if (uris.isEmpty()) return
        uris.forEach { uri ->
            runCatching {
                contentResolver.takePersistableUriPermission(
                    uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION
                )
            }
        }
        studioViewModel.importUris(this, uris)
    }
}

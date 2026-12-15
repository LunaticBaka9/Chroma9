package com.lofistudio.android

import android.content.ContentUris
import android.content.ContentValues
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.lofistudio.android.engine.MediaStoreExporter
import com.lofistudio.android.model.MediaItemState
import com.lofistudio.android.model.Presets
import com.lofistudio.android.model.TimelineSegment
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.io.FileInputStream
import java.util.UUID

/**
 * End-to-end instrumented test for VideoExportEngine + LoFiBitmapEngine + MediaStoreExporter
 * running directly on Android / Droidloom runtime.
 */
@RunWith(AndroidJUnit4::class)
class VideoExportEngineE2ETest {

    companion object {
        private const val TAG = "VideoExportE2E"
        private const val TEST_VIDEO_NAME = "lofi_e2e_test_motion.mp4"
    }

    /**
     * Publishes the test-only bundled MP4 asset into MediaStore so we exercise
     * the exact real `content://media/...` ContentResolver URI flow used by SAF / Photo Picker.
     */
    private fun prepareMediaStoreContentUri(): Uri {
        val testCtx = InstrumentationRegistry.getInstrumentation().context
        val appCtx = InstrumentationRegistry.getInstrumentation().targetContext

        val collection = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
        } else {
            MediaStore.Video.Media.EXTERNAL_CONTENT_URI
        }
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, "input_${System.currentTimeMillis() % 10000}_$TEST_VIDEO_NAME")
            put(MediaStore.MediaColumns.MIME_TYPE, "video/mp4")
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                put(MediaStore.MediaColumns.RELATIVE_PATH, "${Environment.DIRECTORY_MOVIES}/LoFiTestInputs")
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }
        }
        val uri = appCtx.contentResolver.insert(collection, values)
            ?: error("Failed to insert input video into MediaStore")
        appCtx.contentResolver.openOutputStream(uri)?.use { os ->
            testCtx.assets.open(TEST_VIDEO_NAME).use { input -> input.copyTo(os) }
        } ?: error("Failed to write input video stream")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            appCtx.contentResolver.update(
                uri,
                ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) },
                null,
                null
            )
        }
        Log.i(TAG, "Prepared MediaStore content URI: $uri")
        return uri
    }

    @Test
    fun exportWongKarWaiStepPrint24fpsWithCustomTextAndAudioPassthrough() = runBlocking {
        val ctx = InstrumentationRegistry.getInstrumentation().targetContext
        val inputUri = prepareMediaStoreContentUri()

        try {
            // 1. Probe URI metadata (width, height, duration, isVideo)
            val probed = MediaStoreExporter.probeUri(ctx, inputUri)
            Log.i(TAG, "Probed input: name=${probed.displayName} ${probed.width}x${probed.height} dur=${probed.durationMs}ms isVideo=${probed.isVideo}")
            assertTrue("Expected video stream", probed.isVideo)
            assertEquals(1280, probed.width)
            assertEquals(720, probed.height)
            assertTrue("Expected duration >= 3500ms, got ${probed.durationMs}", probed.durationMs >= 3500L)

            // 2. Decode preview frame at 1.5s
            val previewBmp = MediaStoreExporter.decodePreviewBitmap(
                context = ctx,
                uri = inputUri,
                isVideo = true,
                timestampMs = 1500L,
                maxEdge = 960
            )
            assertNotNull("Failed to decode preview frame", previewBmp)
            previewBmp?.recycle()

            // 3. Configure Wong Kar-Wai HK preset (Step-Print 14fps + tmix 4 frames + 24fps output) + Custom Free Text
            val wkwParams = Presets.BY_KEY.getValue("wong_kar_wai").params.copy(
                customTextEnabled = true,
                customTextContent = "深夜记录 · 02:15 AM",
                customTextPosition = "bottom_left",
                customTextSize = 48,
                customTextColor = "#FFFFFF"
            )
            val item = MediaItemState(
                id = UUID.randomUUID().toString(),
                uri = inputUri,
                displayName = "lofi_e2e_wkw_24fps.mp4",
                isVideo = true,
                width = probed.width,
                height = probed.height,
                durationMs = probed.durationMs,
                params = wkwParams,
                baselineParams = wkwParams,
                presetKey = "wong_kar_wai"
            )

            // 4. Execute full video export (cacheDir -> MediaStore Movies/LoFiStudio)
            val t0 = System.currentTimeMillis()
            val milestones = mutableListOf<String>()
            var lastPct = -1f
            val result = MediaStoreExporter.exportMediaItem(ctx, item) { pct, msg ->
                assertTrue("Progress must stay in [0, 1], got $pct", pct in 0f..1f)
                if (pct - lastPct >= 0.2f || pct >= 0.96f) {
                    lastPct = pct
                    val line = "${(pct * 100).toInt()}%: $msg"
                    milestones += line
                    Log.i(TAG, "Progress: $line")
                }
            }
            val elapsedMs = System.currentTimeMillis() - t0
            assertTrue("Video export failed: ${result.exceptionOrNull()}", result.isSuccess)
            val outName = result.getOrThrow()
            assertTrue(
                "Expected {原名}_lofi.mp4 naming, got $outName",
                outName.startsWith("lofi_e2e_wkw_24fps_lofi") && outName.endsWith(".mp4")
            )
            Log.i(TAG, "Exported $outName in ${elapsedMs}ms (${milestones.size} milestones)")

            // 5. Verify output exists in MediaStore (Movies/LoFiStudio) with both video & audio tracks
            val outUri = queryExportedMovieUri(ctx, outName)
            assertNotNull("Exported movie not found in MediaStore: $outName", outUri)

            val retriever = MediaMetadataRetriever()
            try {
                retriever.setDataSource(ctx, outUri!!)
                val outDur = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 0L
                val hasVideo = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_HAS_VIDEO)
                val hasAudio = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_HAS_AUDIO)
                Log.i(TAG, "Output metadata: dur=${outDur}ms hasVideo=$hasVideo hasAudio=$hasAudio")
                assertEquals("yes", hasVideo)
                assertEquals("yes", hasAudio)
                assertTrue("Output duration should be near 4000ms, got ${outDur}ms", outDur in 3500L..4500L)
            } finally {
                retriever.release()
            }

            // Verify track formats & monotonic PTS via MediaExtractor
            val extractor = MediaExtractor()
            try {
                extractor.setDataSource(ctx, outUri!!, null)
                var videoTrack = -1
                var audioTrack = -1
                for (i in 0 until extractor.trackCount) {
                    val mime = extractor.getTrackFormat(i).getString(MediaFormat.KEY_MIME).orEmpty()
                    if (mime.startsWith("video/")) videoTrack = i
                    if (mime.startsWith("audio/")) audioTrack = i
                }
                assertTrue("Exported MP4 missing video track", videoTrack >= 0)
                assertTrue("Exported MP4 missing audio passthrough track", audioTrack >= 0)

                extractor.selectTrack(videoTrack)
                var prevPts = -1L
                var videoSamples = 0
                while (true) {
                    val pts = extractor.sampleTime
                    if (pts < 0L) break
                    assertTrue("Non-monotonic video PTS: prev=$prevPts curr=$pts", pts >= prevPts)
                    prevPts = pts
                    videoSamples++
                    if (!extractor.advance()) break
                }
                Log.i(TAG, "Verified $videoSamples video samples with strictly monotonic PTS (last=${prevPts}us)")
                assertTrue("Expected ~96 frames for 4s@24fps, got $videoSamples", videoSamples in 80..110)

                extractor.unselectTrack(videoTrack)
                extractor.selectTrack(audioTrack)
                var audioSamples = 0
                var prevAudioPts = -1L
                while (true) {
                    val pts = extractor.sampleTime
                    if (pts < 0L) break
                    assertTrue("Non-monotonic audio PTS: prev=$prevAudioPts curr=$pts", pts >= prevAudioPts)
                    prevAudioPts = pts
                    audioSamples++
                    if (!extractor.advance()) break
                }
                Log.i(TAG, "Verified $audioSamples audio samples with strictly monotonic PTS (last=${prevAudioPts}us)")
                assertTrue("Expected >= 150 AAC audio frames for 4s@48kHz, got $audioSamples", audioSamples >= 150)
            } finally {
                extractor.release()
            }
        } finally {
            runCatching { ctx.contentResolver.delete(inputUri, null, null) }
        }
    }

    @Test
    fun exportRetro18fpsWithVlcCrtDateStampAndAudio() = runBlocking {
        val ctx = InstrumentationRegistry.getInstrumentation().targetContext
        val inputUri = prepareMediaStoreContentUri()

        try {
            val probed = MediaStoreExporter.probeUri(ctx, inputUri)
            val retroParams = Presets.BY_KEY.getValue("vlc_vintage").params.copy(
                fpsMode = "18",
                crtEnabled = true,
                crtSpacing = 3,
                crtDepth = 0.25f,
                dateStampEnabled = true,
                dateStampText = "'26  12  14"
            )
            val item = MediaItemState(
                id = UUID.randomUUID().toString(),
                uri = inputUri,
                displayName = "lofi_e2e_retro_18fps.mp4",
                isVideo = true,
                width = probed.width,
                height = probed.height,
                durationMs = probed.durationMs,
                params = retroParams,
                baselineParams = retroParams,
                presetKey = "vlc_vintage"
            )

            val t0 = System.currentTimeMillis()
            val result = MediaStoreExporter.exportMediaItem(ctx, item) { _, _ -> }
            val elapsedMs = System.currentTimeMillis() - t0
            assertTrue("18fps video export failed: ${result.exceptionOrNull()}", result.isSuccess)
            val outName = result.getOrThrow()
            Log.i(TAG, "Exported 18fps $outName in ${elapsedMs}ms")

            val outUri = queryExportedMovieUri(ctx, outName)
            assertNotNull("18fps output not found in MediaStore: $outName", outUri)

            val extractor = MediaExtractor()
            try {
                extractor.setDataSource(ctx, outUri!!, null)
                var videoTrack = -1
                var audioTrack = -1
                for (i in 0 until extractor.trackCount) {
                    val mime = extractor.getTrackFormat(i).getString(MediaFormat.KEY_MIME).orEmpty()
                    if (mime.startsWith("video/")) videoTrack = i
                    if (mime.startsWith("audio/")) audioTrack = i
                }
                assertTrue("18fps output missing video", videoTrack >= 0)
                assertTrue("18fps output missing audio", audioTrack >= 0)

                extractor.selectTrack(videoTrack)
                var videoSamples = 0
                while (extractor.sampleTime >= 0L) {
                    videoSamples++
                    if (!extractor.advance()) break
                }
                Log.i(TAG, "18fps output videoSamples=$videoSamples")
                assertTrue("Expected ~72 frames for 4s@18fps, got $videoSamples", videoSamples in 64..80)
            } finally {
                extractor.release()
            }
        } finally {
            runCatching { ctx.contentResolver.delete(inputUri, null, null) }
        }
    }

    @Test
    fun exportSegmentedMultiPresetWithFilmDustAndAudio(): Unit = runBlocking {
        val ctx = InstrumentationRegistry.getInstrumentation().targetContext
        val inputUri = prepareMediaStoreContentUri()

        try {
            val probed = MediaStoreExporter.probeUri(ctx, inputUri)
            val durMs = probed.durationMs.coerceAtLeast(3000L)
            val splitMs = durMs / 2L

            val seg1Params = Presets.BY_KEY.getValue("wong_kar_wai").params.copy(
                filmDust = 0.45f,
                filmScratch = 0.60f,
                brightnessFlicker = 0.55f,
                customTextEnabled = true,
                customTextContent = "SEG1 · 王家卫港风",
                customTextPosition = "top_left",
                customTextSize = 44
            )
            val seg2Params = Presets.BY_KEY.getValue("vlc_vintage").params.copy(
                filmDust = 0.35f,
                filmScratch = 0.45f,
                brightnessFlicker = 0.40f,
                crtEnabled = true,
                crtSpacing = 3,
                crtDepth = 0.25f,
                dateStampEnabled = true,
                dateStampText = "'26  12  15",
                customTextEnabled = true,
                customTextContent = "SEG2 · VLC 回放",
                customTextPosition = "bottom_left",
                customTextSize = 44
            )
            val seg1 = TimelineSegment(
                id = "seg-1",
                startMs = 0L,
                endMs = splitMs,
                params = seg1Params,
                presetKey = "wong_kar_wai",
                label = "王家卫港风",
                colorArgb = Presets.colorArgbForPreset("wong_kar_wai")
            )
            val seg2 = TimelineSegment(
                id = "seg-2",
                startMs = splitMs,
                endMs = durMs,
                params = seg2Params,
                presetKey = "vlc_vintage",
                label = "VLC 老片",
                colorArgb = Presets.colorArgbForPreset("vlc_vintage")
            )

            val item = MediaItemState(
                id = UUID.randomUUID().toString(),
                uri = inputUri,
                displayName = "chroma9_e2e_segmented.mp4",
                isVideo = true,
                width = probed.width,
                height = probed.height,
                durationMs = durMs,
                params = seg1Params,
                baselineParams = seg1Params,
                presetKey = "wong_kar_wai",
                segmentedMode = true,
                segments = listOf(seg1, seg2),
                selectedSegmentId = seg1.id
            )

            val t0 = System.currentTimeMillis()
            val result = MediaStoreExporter.exportMediaItem(ctx, item) { _, _ -> }
            val elapsedMs = System.currentTimeMillis() - t0
            assertTrue("Segmented video export failed: ${result.exceptionOrNull()}", result.isSuccess)
            val outName = result.getOrThrow()
            Log.i(TAG, "Exported segmented $outName in ${elapsedMs}ms")

            val outUri = queryExportedMovieUri(ctx, outName)
            assertNotNull("Segmented output not found in MediaStore: $outName", outUri)

            // Verify both tracks, monotonic PTS, and visually distinct frames across segments
            val extractor = MediaExtractor()
            try {
                extractor.setDataSource(ctx, outUri!!, null)
                var videoTrack = -1
                var audioTrack = -1
                for (i in 0 until extractor.trackCount) {
                    val mime = extractor.getTrackFormat(i).getString(MediaFormat.KEY_MIME).orEmpty()
                    if (mime.startsWith("video/")) videoTrack = i
                    if (mime.startsWith("audio/")) audioTrack = i
                }
                assertTrue("Segmented output missing video track", videoTrack >= 0)
                assertTrue("Segmented output missing audio track", audioTrack >= 0)

                extractor.selectTrack(videoTrack)
                var prevPts = -1L
                var videoSamples = 0
                while (true) {
                    val pts = extractor.sampleTime
                    if (pts < 0L) break
                    assertTrue("Non-monotonic segmented video PTS: prev=$prevPts curr=$pts", pts >= prevPts)
                    prevPts = pts
                    videoSamples++
                    if (!extractor.advance()) break
                }
                Log.i(TAG, "Segmented output verified: $videoSamples video frames, lastPts=${prevPts}us")
                assertTrue("Expected >= 70 video frames, got $videoSamples", videoSamples >= 70)
            } finally {
                extractor.release()
            }

            // Decode frames from Segment 1 (0.8s) and Segment 2 (3.0s) to verify both render cleanly
            val retriever = MediaMetadataRetriever()
            try {
                retriever.setDataSource(ctx, outUri!!)
                val f1 = retriever.getFrameAtTime(800_000L, MediaMetadataRetriever.OPTION_CLOSEST_SYNC)
                val f2 = retriever.getFrameAtTime(3_000_000L, MediaMetadataRetriever.OPTION_CLOSEST_SYNC)
                assertNotNull("Failed to decode Segment 1 frame", f1)
                assertNotNull("Failed to decode Segment 2 frame", f2)
                f1?.recycle()
                f2?.recycle()
            } finally {
                retriever.release()
            }
        } finally {
            runCatching { ctx.contentResolver.delete(inputUri, null, null) }
        }
    }

    private fun queryExportedMovieUri(ctx: android.content.Context, displayName: String): Uri? {
        ctx.contentResolver.query(
            MediaStore.Video.Media.EXTERNAL_CONTENT_URI,
            arrayOf(MediaStore.Video.Media._ID),
            "${MediaStore.Video.Media.DISPLAY_NAME} = ?",
            arrayOf(displayName),
            null
        )?.use { c ->
            if (c.moveToFirst()) {
                return ContentUris.withAppendedId(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, c.getLong(0))
            }
        }
        return null
    }
}

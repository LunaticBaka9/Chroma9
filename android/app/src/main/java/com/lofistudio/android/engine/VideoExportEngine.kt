package com.lofistudio.android.engine

import android.content.Context
import android.graphics.Bitmap
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.media.MediaMuxer
import android.net.Uri
import android.os.Build
import com.lofistudio.android.model.FilterParams
import com.lofistudio.android.model.TimelineSegment
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import java.io.File
import java.nio.ByteBuffer
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * Native Android H.264 video exporter using MediaMetadataRetriever + MediaCodec + MediaMuxer.
 * Supports Wong Kar-Wai Step-Print FPS + tmix weighted multi-frame blending and original audio passthrough.
 */
object VideoExportEngine {

    suspend fun exportVideoToCache(
        context: Context,
        inputUri: Uri,
        params: FilterParams,
        outputCacheFile: File,
        segments: List<TimelineSegment>? = null,
        onProgress: (Float, String) -> Unit
    ) {
        val p = params.clamped()
        val activeSegments = segments?.takeIf { it.isNotEmpty() }?.sortedBy { it.startMs }
        val retriever = MediaMetadataRetriever()
        try {
            retriever.setDataSource(context, inputUri)
            val durMs = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 3000L
            val rawW = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH)?.toIntOrNull() ?: 1280
            val rawH = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)?.toIntOrNull() ?: 720
            val rot = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION)?.toIntOrNull() ?: 0
            val (srcW, srcH) = if (rot == 90 || rot == 270) rawH to rawW else rawW to rawH

            // Cap longest edge to 1920 (keeps 720p/1080p native while capping 4K for mobile MediaCodec safety)
            val maxEdge = 1920
            val scale = if (max(srcW, srcH) > maxEdge) maxEdge.toFloat() / max(srcW, srcH) else 1f
            val outW = max(16, (((srcW * scale).roundToInt() / 16) * 16).coerceAtLeast(16))
            val outH = max(16, (((srcH * scale).roundToInt() / 16) * 16).coerceAtLeast(16))

            // Prepare extractor to inspect source FPS and optional audio track
            val audioExtractor = MediaExtractor()
            var sourceAudioTrack = -1
            var audioFormat: MediaFormat? = null
            var detectedSrcFps = 24
            try {
                audioExtractor.setDataSource(context, inputUri, null)
                for (i in 0 until audioExtractor.trackCount) {
                    val tf = audioExtractor.getTrackFormat(i)
                    val mime = tf.getString(MediaFormat.KEY_MIME) ?: ""
                    if (mime.startsWith("video/") && tf.containsKey(MediaFormat.KEY_FRAME_RATE)) {
                        runCatching {
                            detectedSrcFps = tf.getInteger(MediaFormat.KEY_FRAME_RATE).coerceIn(12, 60)
                        }
                    } else if (mime.startsWith("audio/") && sourceAudioTrack < 0) {
                        sourceAudioTrack = i
                        audioFormat = tf
                    }
                }
            } catch (_: Exception) {
                sourceAudioTrack = -1
            }

            val anyStepPrint = if (activeSegments != null) {
                activeSegments.any { it.params.stepPrintEnabled }
            } else {
                p.stepPrintEnabled
            }
            val outFps = when {
                p.fpsMode == "24" -> 24
                p.fpsMode == "18" -> 18
                anyStepPrint -> 24
                else -> detectedSrcFps
            }
            val frameRing = ArrayDeque<IntArray>()

            val durationSec = (durMs / 1000.0).coerceAtLeast(0.5)
            val totalOutFrames = max(1, (durationSec * outFps).roundToInt())

            val format = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, outW, outH).apply {
                setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
                setInteger(MediaFormat.KEY_BIT_RATE, (outW * outH * 4).coerceIn(2_000_000, 12_000_000))
                setInteger(MediaFormat.KEY_FRAME_RATE, outFps)
                setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
            }

            val encoder = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
            encoder.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
            val inputSurface = encoder.createInputSurface()
            encoder.start()

            val muxer = MediaMuxer(outputCacheFile.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            var videoTrackIndex = -1
            var audioTrackIndex = -1
            var muxerStarted = false

            val bufferInfo = MediaCodec.BufferInfo()
            var lastSampleIdx = -1
            var lastSegmentKey: String? = null
            var cachedBlendedBitmap: Bitmap? = null
            var writtenVideoFrames = 0L
            val frameDurationUs = 1_000_000L / outFps.toLong()

            fun drainEncoder(endOfStream: Boolean) {
                if (endOfStream) encoder.signalEndOfInputStream()
                while (true) {
                    val outIdx = encoder.dequeueOutputBuffer(bufferInfo, 10_000)
                    when {
                        outIdx == MediaCodec.INFO_TRY_AGAIN_LATER -> {
                            if (!endOfStream) break
                        }
                        outIdx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                            videoTrackIndex = muxer.addTrack(encoder.outputFormat)
                            if (audioFormat != null) {
                                try {
                                    audioTrackIndex = muxer.addTrack(audioFormat)
                                } catch (_: Exception) {
                                    audioTrackIndex = -1
                                }
                            }
                            muxer.start()
                            muxerStarted = true
                        }
                        outIdx >= 0 -> {
                            val encoded = encoder.getOutputBuffer(outIdx)
                            if (encoded != null && bufferInfo.size > 0 && muxerStarted &&
                                (bufferInfo.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0
                            ) {
                                encoded.position(bufferInfo.offset)
                                encoded.limit(bufferInfo.offset + bufferInfo.size)
                                bufferInfo.presentationTimeUs = writtenVideoFrames * frameDurationUs
                                writtenVideoFrames++
                                muxer.writeSampleData(videoTrackIndex, encoded, bufferInfo)
                            }
                            encoder.releaseOutputBuffer(outIdx, false)
                            if ((bufferInfo.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) break
                        }
                    }
                }
            }

            try {
                for (outIdx in 0 until totalOutFrames) {
                    currentCoroutineContext().ensureActive()
                    val tSec = outIdx.toDouble() / outFps.toDouble()
                    val tMs = (tSec * 1000.0).toLong()

                    val hitSeg = activeSegments?.let { TimelineSegment.resolveAt(it, tMs) }
                    val segKey = if (activeSegments != null) (hitSeg?.id ?: "__gap__") else "__global__"
                    val frameParams = if (activeSegments != null) {
                        hitSeg?.params?.clamped() ?: FilterParams()
                    } else {
                        p
                    }
                    if (segKey != lastSegmentKey) {
                        lastSegmentKey = segKey
                        frameRing.clear()
                        lastSampleIdx = -1
                    }

                    val segSampleFps = if (frameParams.stepPrintEnabled) frameParams.stepFps.coerceIn(10, 24) else outFps
                    val segTmixWeights = if (frameParams.stepPrintEnabled) frameParams.parsedTmixWeights() else floatArrayOf(1f)
                    val sampleIdx = (tSec * segSampleFps).toInt()

                    if (sampleIdx != lastSampleIdx || cachedBlendedBitmap == null) {
                        lastSampleIdx = sampleIdx
                        val sampleUs = ((sampleIdx.toDouble() / segSampleFps.toDouble()) * 1_000_000.0)
                            .toLong()
                            .coerceIn(0L, max(0L, durMs * 1000L - 1000L))
                        val rawFrame = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
                            retriever.getScaledFrameAtTime(
                                sampleUs,
                                MediaMetadataRetriever.OPTION_CLOSEST,
                                outW,
                                outH
                            )
                        } else {
                            retriever.getFrameAtTime(sampleUs, MediaMetadataRetriever.OPTION_CLOSEST)
                        }
                        if (rawFrame != null) {
                            val fitted = if (rawFrame.width != outW || rawFrame.height != outH) {
                                Bitmap.createScaledBitmap(rawFrame, outW, outH, true).also { rawFrame.recycle() }
                            } else {
                                rawFrame
                            }
                            val frameToGrade = if (frameParams.stepPrintEnabled && segTmixWeights.size > 1) {
                                val pix = IntArray(outW * outH)
                                fitted.getPixels(pix, 0, outW, 0, 0, outW, outH)
                                fitted.recycle()
                                frameRing.addLast(pix)
                                while (frameRing.size > segTmixWeights.size) frameRing.removeFirst()
                                blendTmix(frameRing, segTmixWeights, outW, outH)
                            } else {
                                fitted
                            }
                            val rendered = LoFiBitmapEngine.render(
                                source = frameToGrade,
                                rawParams = frameParams,
                                srcFullWidth = srcW,
                                srcFullHeight = srcH,
                                frameIndex = outIdx,
                                videoTimeSec = tSec.toFloat(),
                                isVideoExport = true,
                                skipPostOverlays = true
                            ).bitmap
                            if (frameToGrade !== rendered) frameToGrade.recycle()
                            cachedBlendedBitmap?.recycle()
                            cachedBlendedBitmap = rendered
                        }
                    }

                    val frameBmp = cachedBlendedBitmap ?: continue
                    val surfaceCanvas = inputSurface.lockCanvas(null)
                    try {
                        surfaceCanvas.drawBitmap(frameBmp, 0f, 0f, null)
                        // Stamp per-frame Film Dust + CustomText + DateStamp on EVERY output frame
                        // so dust jumps randomly even across Step-Print repeated frames!
                        LoFiBitmapEngine.drawPostOverlays(
                            canvas = surfaceCanvas,
                            w = outW,
                            h = outH,
                            p = frameParams,
                            frameIndex = outIdx,
                            videoTimeSec = tSec.toFloat(),
                            isVideoExport = true
                        )
                    } finally {
                        inputSurface.unlockCanvasAndPost(surfaceCanvas)
                    }
                    drainEncoder(false)

                    val pct = ((outIdx + 1).toFloat() / totalOutFrames.toFloat()).coerceIn(0f, 0.95f)
                    onProgress(pct, "正在编码视频帧 ${outIdx + 1}/$totalOutFrames")
                }

                drainEncoder(true)

                // Copy audio track if present (skip negative AAC priming samples & enforce monotonic PTS)
                if (muxerStarted && sourceAudioTrack >= 0 && audioTrackIndex >= 0) {
                    onProgress(0.96f, "正在封装音频轨...")
                    audioExtractor.selectTrack(sourceAudioTrack)
                    audioExtractor.seekTo(0L, MediaExtractor.SEEK_TO_CLOSEST_SYNC)
                    val audioBuf = ByteBuffer.allocateDirect(256 * 1024)
                    val aInfo = MediaCodec.BufferInfo()
                    var lastAudioPts = -1L
                    val maxAudioPtsUs = durMs * 1000L + 250_000L
                    while (true) {
                        audioBuf.clear()
                        val size = audioExtractor.readSampleData(audioBuf, 0)
                        if (size < 0) break
                        val rawPts = audioExtractor.sampleTime
                        if (rawPts < 0L) {
                            // AAC priming/encoder-delay frame before t=0: advance instead of aborting!
                            if (!audioExtractor.advance()) break
                            continue
                        }
                        if (rawPts > maxAudioPtsUs) break
                        val pts = if (lastAudioPts >= 0L && rawPts <= lastAudioPts) lastAudioPts + 1L else rawPts
                        lastAudioPts = pts
                        val srcFlags = audioExtractor.sampleFlags
                        aInfo.offset = 0
                        aInfo.size = size
                        aInfo.presentationTimeUs = pts
                        aInfo.flags = if ((srcFlags and MediaExtractor.SAMPLE_FLAG_SYNC) != 0) {
                            MediaCodec.BUFFER_FLAG_KEY_FRAME
                        } else {
                            0
                        }
                        audioBuf.position(0)
                        audioBuf.limit(size)
                        muxer.writeSampleData(audioTrackIndex, audioBuf, aInfo)
                        if (!audioExtractor.advance()) break
                    }
                }
            } finally {
                cachedBlendedBitmap?.recycle()
                try { encoder.stop() } catch (_: Exception) {}
                try { encoder.release() } catch (_: Exception) {}
                try { inputSurface.release() } catch (_: Exception) {}
                try { audioExtractor.release() } catch (_: Exception) {}
                if (muxerStarted) {
                    try { muxer.stop() } catch (_: Exception) {}
                }
                try { muxer.release() } catch (_: Exception) {}
            }
        } finally {
            try { retriever.release() } catch (_: Exception) {}
        }
    }

    private fun blendTmix(ring: ArrayDeque<IntArray>, weights: FloatArray, w: Int, h: Int): Bitmap {
        val count = ring.size
        val out = IntArray(w * h)
        // Align weights to the most recent `count` frames
        val wSlice = FloatArray(count)
        var wSum = 0f
        for (i in 0 until count) {
            val wi = weights[weights.size - count + i]
            wSlice[i] = wi
            wSum += wi
        }
        for (i in 0 until count) wSlice[i] /= wSum.coerceAtLeast(1e-5f)

        val frames = ring.toList()
        for (px in out.indices) {
            var r = 0f; var g = 0f; var b = 0f
            for (fi in 0 until count) {
                val c = frames[fi][px]
                val wt = wSlice[fi]
                r += ((c shr 16) and 0xFF) * wt
                g += ((c shr 8) and 0xFF) * wt
                b += (c and 0xFF) * wt
            }
            out[px] = (0xFF shl 24) or
                (r.roundToInt().coerceIn(0, 255) shl 16) or
                (g.roundToInt().coerceIn(0, 255) shl 8) or
                b.roundToInt().coerceIn(0, 255)
        }
        return Bitmap.createBitmap(out, w, h, Bitmap.Config.ARGB_8888)
    }
}

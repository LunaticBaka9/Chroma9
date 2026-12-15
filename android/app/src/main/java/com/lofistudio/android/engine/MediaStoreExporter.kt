package com.lofistudio.android.engine

import android.content.ContentValues
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.provider.OpenableColumns
import com.lofistudio.android.model.FilterParams
import com.lofistudio.android.model.MediaItemState
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * Handles SAF/PhotoPicker URI metadata probing, downsampled preview bitmap decoding,
 * and cache-first export -> MediaStore gallery publication.
 */
object MediaStoreExporter {

    data class ProbedMedia(
        val displayName: String,
        val isVideo: Boolean,
        val width: Int,
        val height: Int,
        val durationMs: Long
    )

    suspend fun probeUri(context: Context, uri: Uri): ProbedMedia = withContext(Dispatchers.IO) {
        val resolver = context.contentResolver
        val mime = resolver.getType(uri).orEmpty().lowercase()
        val displayName = queryDisplayName(context, uri) ?: "media_${System.currentTimeMillis()}"
        val isVideo = mime.startsWith("video/") ||
            displayName.lowercase().let {
                it.endsWith(".mp4") || it.endsWith(".mkv") || it.endsWith(".mov") || it.endsWith(".webm")
            }

        if (isVideo) {
            val retriever = MediaMetadataRetriever()
            try {
                retriever.setDataSource(context, uri)
                val rawW = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH)?.toIntOrNull() ?: 1280
                val rawH = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)?.toIntOrNull() ?: 720
                val rot = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION)?.toIntOrNull() ?: 0
                val dur = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 0L
                val (w, h) = if (rot == 90 || rot == 270) rawH to rawW else rawW to rawH
                ProbedMedia(displayName, true, max(2, w), max(2, h), dur)
            } finally {
                try { retriever.release() } catch (_: Exception) {}
            }
        } else {
            val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, opts) }
            var w = opts.outWidth.coerceAtLeast(2)
            var h = opts.outHeight.coerceAtLeast(2)
            val orientation = readExifOrientation(context, uri)
            if (orientation == ExifInterface.ORIENTATION_ROTATE_90 || orientation == ExifInterface.ORIENTATION_ROTATE_270) {
                val tmp = w; w = h; h = tmp
            }
            ProbedMedia(displayName, false, w, h, 0L)
        }
    }

    suspend fun decodePreviewBitmap(
        context: Context,
        uri: Uri,
        isVideo: Boolean,
        timestampMs: Long = 0L,
        maxEdge: Int = 960
    ): Bitmap? = withContext(Dispatchers.IO) {
        if (isVideo) {
            val retriever = MediaMetadataRetriever()
            try {
                retriever.setDataSource(context, uri)
                val frame = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
                    retriever.getScaledFrameAtTime(
                        timestampMs * 1000L,
                        MediaMetadataRetriever.OPTION_CLOSEST_SYNC,
                        maxEdge,
                        maxEdge
                    )
                } else {
                    retriever.getFrameAtTime(timestampMs * 1000L, MediaMetadataRetriever.OPTION_CLOSEST_SYNC)
                }
                frame?.let { scaleDownIfNeeded(it, maxEdge) }
            } catch (_: Exception) {
                null
            } finally {
                try { retriever.release() } catch (_: Exception) {}
            }
        } else {
            decodeImageWithExif(context, uri, maxEdge)
        }
    }

    suspend fun exportMediaItem(
        context: Context,
        item: MediaItemState,
        onProgress: (Float, String) -> Unit
    ): Result<String> = withContext(Dispatchers.IO) {
        val rawName = item.displayName.trim()
        val hasDot = rawName.lastIndexOf('.') > 0
        val stem = (if (hasDot) rawName.substringBeforeLast('.') else rawName)
            .ifBlank { "media_${System.currentTimeMillis()}" }
        val origExt = if (hasDot) rawName.substringAfterLast('.').lowercase() else ""

        val (outExt, mimeType, imageFormat) = if (item.isVideo) {
            Triple("mp4", "video/mp4", null)
        } else {
            when (origExt) {
                "png" -> Triple("png", "image/png", Bitmap.CompressFormat.PNG)
                "webp" -> Triple(
                    "webp",
                    "image/webp",
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                        Bitmap.CompressFormat.WEBP_LOSSY
                    } else {
                        @Suppress("DEPRECATION")
                        Bitmap.CompressFormat.WEBP
                    }
                )
                "jpeg" -> Triple("jpeg", "image/jpeg", Bitmap.CompressFormat.JPEG)
                else -> Triple("jpg", "image/jpeg", Bitmap.CompressFormat.JPEG)
            }
        }

        val outFileName = "${stem}_lofi.${outExt}"
        val cacheFile = File(context.cacheDir, "tmp_${System.nanoTime()}_${outFileName}")

        try {
            val savedName = if (item.isVideo) {
                onProgress(0.05f, "准备导出视频: ${item.displayName}")
                VideoExportEngine.exportVideoToCache(
                    context = context,
                    inputUri = item.uri,
                    params = item.params,
                    outputCacheFile = cacheFile,
                    segments = if (item.segmentedMode && item.segments.isNotEmpty()) item.segments else null,
                    onProgress = onProgress
                )
                onProgress(0.98f, "正在写入相册 (Movies/LoFiStudio)...")
                publishToMediaStore(context, cacheFile, outFileName, mimeType, isVideo = true)
            } else {
                onProgress(0.15f, "正在解码高清图片...")
                val fullBmp = decodeImageWithExif(context, item.uri, maxEdge = 2560)
                    ?: return@withContext Result.failure(IllegalStateException("无法读取原图"))
                onProgress(0.55f, "正在渲染 Lo-Fi 滤镜...")
                val rendered = LoFiBitmapEngine.render(
                    source = fullBmp,
                    rawParams = item.params,
                    srcFullWidth = item.width,
                    srcFullHeight = item.height,
                    isVideoExport = false
                ).bitmap
                if (fullBmp !== rendered) fullBmp.recycle()
                onProgress(0.82f, "正在写入缓存...")
                FileOutputStream(cacheFile).use { fos ->
                    val fmt = imageFormat ?: Bitmap.CompressFormat.JPEG
                    val quality = if (fmt == Bitmap.CompressFormat.PNG) 100 else 94
                    rendered.compress(fmt, quality, fos)
                }
                rendered.recycle()
                onProgress(0.95f, "正在写入相册 (Pictures/LoFiStudio)...")
                publishToMediaStore(context, cacheFile, outFileName, mimeType, isVideo = false)
            }
            onProgress(1.0f, "导出完成: $savedName")
            Result.success(savedName)
        } catch (e: Exception) {
            Result.failure(e)
        } finally {
            cacheFile.delete()
        }
    }

    private fun publishToMediaStore(
        context: Context,
        cacheFile: File,
        displayName: String,
        mimeType: String,
        isVideo: Boolean
    ): String {
        val resolver = context.contentResolver
        val collection = if (isVideo) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            } else {
                MediaStore.Video.Media.EXTERNAL_CONTENT_URI
            }
        } else {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            } else {
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI
            }
        }

        val relPath = if (isVideo) {
            "${Environment.DIRECTORY_MOVIES}/LoFiStudio"
        } else {
            "${Environment.DIRECTORY_PICTURES}/LoFiStudio"
        }

        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, displayName)
            put(MediaStore.MediaColumns.MIME_TYPE, mimeType)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                put(MediaStore.MediaColumns.RELATIVE_PATH, relPath)
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }
        }

        val targetUri = resolver.insert(collection, values)
            ?: throw IllegalStateException("MediaStore 创建相册条目失败")

        try {
            resolver.openOutputStream(targetUri)?.use { os ->
                FileInputStream(cacheFile).use { fis -> fis.copyTo(os) }
            } ?: throw IllegalStateException("无法打开 MediaStore 输出流")

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val done = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
                resolver.update(targetUri, done, null, null)
            }
            return queryDisplayName(context, targetUri) ?: displayName
        } catch (e: Exception) {
            resolver.delete(targetUri, null, null)
            throw e
        }
    }

    private fun decodeImageWithExif(context: Context, uri: Uri, maxEdge: Int): Bitmap? {
        val resolver = context.contentResolver
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null

        var sample = 1
        val longest = max(bounds.outWidth, bounds.outHeight)
        while (longest / (sample * 2) >= maxEdge) sample *= 2

        val decodeOpts = BitmapFactory.Options().apply {
            inSampleSize = sample
            inPreferredConfig = Bitmap.Config.ARGB_8888
        }
        val raw = resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, decodeOpts) }
            ?: return null

        val orientation = readExifOrientation(context, uri)
        val rotated = applyExifOrientation(raw, orientation)
        return scaleDownIfNeeded(rotated, maxEdge)
    }

    private fun readExifOrientation(context: Context, uri: Uri): Int {
        return try {
            context.contentResolver.openInputStream(uri)?.use {
                ExifInterface(it).getAttributeInt(
                    ExifInterface.TAG_ORIENTATION,
                    ExifInterface.ORIENTATION_NORMAL
                )
            } ?: ExifInterface.ORIENTATION_NORMAL
        } catch (_: Exception) {
            ExifInterface.ORIENTATION_NORMAL
        }
    }

    private fun applyExifOrientation(bmp: Bitmap, orientation: Int): Bitmap {
        val m = Matrix()
        when (orientation) {
            ExifInterface.ORIENTATION_ROTATE_90 -> m.postRotate(90f)
            ExifInterface.ORIENTATION_ROTATE_180 -> m.postRotate(180f)
            ExifInterface.ORIENTATION_ROTATE_270 -> m.postRotate(270f)
            ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> m.preScale(-1f, 1f)
            ExifInterface.ORIENTATION_FLIP_VERTICAL -> m.preScale(1f, -1f)
            else -> return bmp
        }
        val out = Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, m, true)
        if (out !== bmp) bmp.recycle()
        return out
    }

    private fun scaleDownIfNeeded(bmp: Bitmap, maxEdge: Int): Bitmap {
        val longest = max(bmp.width, bmp.height)
        if (longest <= maxEdge) return bmp
        val sf = maxEdge.toFloat() / longest.toFloat()
        val nw = max(2, (bmp.width * sf).roundToInt())
        val nh = max(2, (bmp.height * sf).roundToInt())
        val scaled = Bitmap.createScaledBitmap(bmp, nw, nh, true)
        if (scaled !== bmp) bmp.recycle()
        return scaled
    }

    private fun queryDisplayName(context: Context, uri: Uri): String? {
        val fromResolver = try {
            context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(0) else null
            }
        } catch (_: Exception) {
            null
        }
        if (!fromResolver.isNullOrBlank()) return fromResolver
        return uri.lastPathSegment
            ?.substringAfterLast('/')
            ?.substringAfterLast(':')
            ?.takeIf { it.isNotBlank() }
    }
}

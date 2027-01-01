package unit.camera

import android.app.Activity
import android.app.PendingIntent
import android.content.Intent
import android.hardware.usb.*
import android.mtp.MtpDevice
import android.mtp.MtpConstants
import android.os.Bundle
import android.widget.*
import java.io.File
import java.security.MessageDigest

object SonyUsb {
    fun mode(vid:Int,pid:Int) = when {
        vid!=0x054c -> "unsupported"
        pid==0x09e7 -> "MTP"
        pid==0x0a6b -> "PC Remote HOLD"
        else -> "unsupported"
    }
    fun vendorCapture(fd:Int): Nothing {
        require(fd>=0)
        error("HOLD: qualified NDK/libgphoto2 fd adapter absent")
    }
}

class UsbActivity: Activity() {
    private val usb by lazy { getSystemService(UsbManager::class.java) }
    private lateinit var status:TextView
    private fun camera()=usb.deviceList.values.single {
        SonyUsb.mode(it.vendorId,it.productId)!="unsupported"
    }
    override fun onCreate(state:Bundle?) {
        super.onCreate(state)
        val box=LinearLayout(this).apply { orientation=LinearLayout.VERTICAL }
        status=TextView(this)
        box.addView(status)
        val input=EditText(this).apply { hint="MTP JPEG handle (decimal)" }
        box.addView(input)
        fun button(title:String, action:()->Unit) {
            box.addView(Button(this).apply {
                text=title
                setOnClickListener { runCatching(action).onFailure { status.text="HOLD" } }
            })
        }
        button("Allow one connected A7R II") {
            val d=camera()
            status.text=SonyUsb.mode(d.vendorId,d.productId)
            if(!usb.hasPermission(d)) usb.requestPermission(d,
                PendingIntent.getBroadcast(this,1,Intent("unit.camera.PERMISSION").setPackage(packageName),
                    PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
        }
        button("Read one existing JPEG to private storage") {
            val handle=input.text.toString().toInt()
            val d=camera()
            check(usb.hasPermission(d) && d.productId==0x09e7)
            Thread {
                val result=runCatching { read(d,handle) }.getOrElse { "HOLD" }
                runOnUiThread { status.text=result }
            }.start()
        }
        setContentView(box)
    }
    private fun read(d:UsbDevice,handle:Int):String {
        val iface=(0 until d.interfaceCount).map { d.getInterface(it) }
            .single { it.interfaceClass==UsbConstants.USB_CLASS_STILL_IMAGE }
        val directions=(0 until iface.endpointCount).map { iface.getEndpoint(it) }
            .filter { it.type==UsbConstants.USB_ENDPOINT_XFER_BULK }.map { it.direction }
        require(directions.containsAll(listOf(UsbConstants.USB_DIR_IN,UsbConstants.USB_DIR_OUT)))
        val mtp=MtpDevice(d)
        val conn=requireNotNull(usb.openDevice(d))
        try {
            check(mtp.open(conn))
            val info=requireNotNull(mtp.getObjectInfo(handle))
            require(info.format==MtpConstants.FORMAT_EXIF_JPEG && info.compressedSizeLong in 1L..33554432L)
            val thumbnail=mtp.getThumbnail(handle)
            val bytes=requireNotNull(mtp.getObject(handle,info.compressedSizeLong.toInt()))
            require(bytes.size.toLong()==info.compressedSizeLong)
            fun digest(b:ByteArray)=MessageDigest.getInstance("SHA-256").digest(b)
            val hash=digest(bytes)
            val tmp=File.createTempFile("mtp",".part",filesDir)
            tmp.outputStream().use { it.write(bytes);it.fd.sync() }
            check(digest(tmp.readBytes()).contentEquals(hash))
            val name=hash.joinToString("") { "%02x".format(it) }+".jpg"
            val target=File(filesDir,name)
            synchronized(this) { check(!target.exists() && tmp.renameTo(target)) }
            return "Stored $name / thumbnail ${thumbnail?.size ?: 0} bytes. Identity HOLD"
        } finally { mtp.close();conn.close() }
    }
}

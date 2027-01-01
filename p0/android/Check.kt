import unit.camera.SonyUsb
fun main(){
 check(SonyUsb.mode(0x054c,0x09e7)=="MTP")
 check(SonyUsb.mode(0x054c,0x0a6b)=="PC Remote HOLD")
 check(SonyUsb.mode(0,0x09e7)=="unsupported")
 check(runCatching { SonyUsb.vendorCapture(3) }.isFailure)
 println("4 host checks passed")
}

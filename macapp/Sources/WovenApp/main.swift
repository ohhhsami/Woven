import AppKit
import CoreAudio

// Check the same device lookup WebKit does before accepting drawing work.
// Keep it out of the app process so even a hung driver can be timed out.
if CommandLine.arguments.dropFirst().first == "--check-audio-device" {
    var address = AudioObjectPropertyAddress(
        mSelector: kAudioHardwarePropertyDefaultOutputDevice,
        mScope: kAudioObjectPropertyScopeGlobal,
        mElement: kAudioObjectPropertyElementMain)
    var device = AudioDeviceID(kAudioObjectUnknown)
    var size = UInt32(MemoryLayout.size(ofValue: device))
    let status = AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject),
                                            &address, 0, nil, &size, &device)
    exit(status == noErr ? EXIT_SUCCESS : EXIT_FAILURE)
}

// Plain main.swift bootstrap (no @main): create the shared application,
// attach the delegate, run. LSUIElement=true in Info.plist makes the app
// start as a menubar agent; AppDelegate flips activation policy to .regular
// while an editor window is open.
let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.run()

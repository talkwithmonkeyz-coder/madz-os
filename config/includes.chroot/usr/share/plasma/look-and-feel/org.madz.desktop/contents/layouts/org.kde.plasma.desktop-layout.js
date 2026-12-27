// Madz OS layout "Glass": macOS-style top menu bar + floating glass dock,
// with a Windows 11 style Start menu and search at the left of the dock.
// Animated "Madz Live" wallpaper by default; static aurora image kept as fallback
// (switch in System Settings > Wallpaper > Madz OS / Image if a GPU is weak).
var wp = "file:///usr/share/wallpapers/MadzOS/contents/images/3840x2160.jpg";
desktopsForActivity(currentActivity()).forEach(function (d) {
    // pre-seed the image group so switching back to "Image" shows the aurora
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", wp);
    // active plugin: animated Madz Live
    d.wallpaperPlugin = "org.madz.livewallpaper";
});

// ---- top menu bar (macOS): logo menu, app's global menu | clock | tray
var top = new Panel();
top.location = "top";
top.height = Math.round(gridUnit * 1.5);
top.floating = false;
top.opacity = "adaptive";   // adaptiveOpacityEnabled: neat translucent bar
var logo = top.addWidget("org.kde.plasma.kicker");            // compact "M" system menu
logo.currentConfigGroup = ["General"];
logo.writeConfig("icon", "madz-logo");
top.addWidget("org.kde.plasma.appmenu");                       // File / Edit / View of the active app
top.addWidget("org.kde.plasma.panelspacer");
top.addWidget("org.kde.plasma.systemtray");
// macOS Control Center: two-toggle icon left of the clock -> madz-control (also Meta+A)
var cc = top.addWidget("org.kde.plasma.icon");
cc.currentConfigGroup = ["General"];
cc.writeConfig("url", "file:///usr/share/applications/madz-control.desktop");
var clock = top.addWidget("org.kde.plasma.digitalclock");
clock.currentConfigGroup = ["Appearance"];
clock.writeConfig("showDate", "true");
clock.writeConfig("dateDisplayFormat", "BesideTime");
clock.writeConfig("customDateFormat", "ddd d MMM");
clock.writeConfig("dateFormat", "custom");
// same size as the rest of the bar (automatic sizing stretched it to the full bar height)
clock.writeConfig("autoFontAndSize", "false");
clock.writeConfig("fontFamily", "Inter");
clock.writeConfig("fontWeight", "600");
clock.writeConfig("fontSize", "10");
// a little air, so the time does not touch the screen edge
var edge = top.addWidget("org.kde.plasma.panelspacer");
edge.currentConfigGroup = ["General"];
edge.writeConfig("expanding", "false");
edge.writeConfig("length", "8");

// ---- floating glass dock (macOS) with Start + search (Windows 11)
var dock = new Panel();
dock.location = "bottom";
// in proportion to this screen: netbook 40, Full HD 64, 4K 91. screen_fit.py uses the same
// formula to follow later resolution changes.
function madzDock(w, h) {
    return Math.round(Math.max(40, Math.min(Math.max(40, h * 0.062), Math.max(64, h * 0.042), w / 21)));
}
var scr = screenGeometry(dock.screen);
dock.height = scr && scr.width >= 100 ? madzDock(scr.width, scr.height) : Math.round(gridUnit * 3.6);
dock.floating = true;
dock.opacity = "adaptive";
dock.lengthMode = "fit";
dock.alignment = "center";
dock.hiding = "dodgewindows";

var start = dock.addWidget("org.kde.plasma.kickoff");          // Start menu
start.currentConfigGroup = ["General"];
start.writeConfig("icon", "madz-logo");
start.writeConfig("favoritesDisplay", "0");
start.writeConfig("applicationsDisplay", "1");
start.writeConfig("showActionButtonCaptions", "false");
start.writeConfig("favoritesPortedToKAstats", "false");
start.writeConfig("favorites", [
    "madz-nexus.desktop", "madz-jarvis.desktop", "madz-hub.desktop", "madz-easy.desktop", "madz-control.desktop", "madz-widgets.desktop", "madz-spotlight.desktop", "madz-terminal.desktop", "madz-editor.desktop", "madz-security-console.desktop", "madz-hackpad.desktop", "madz-vpn.desktop", "madz-phone.desktop", "madz-voice.desktop", "firefox-esr.desktop", "org.kde.dolphin.desktop",
    "madz-vision.desktop", "madz-theme.desktop", "madz-timemachine.desktop", "madz-mesh.desktop", "madz-android.desktop", "madz-faceunlock.desktop",
    "madz-clip.desktop", "madz-share.desktop", "madz-box.desktop", "madz-recon.desktop", "madz-caido.desktop", "madz-ctf.desktop", "madz-pentest.desktop",
    "libreoffice-writer.desktop", "libreoffice-calc.desktop", "libreoffice-impress.desktop",
    "thunderbird.desktop", "org.kde.haruna.desktop", "org.wireshark.Wireshark.desktop", "org.kde.elisa.desktop", "gimp.desktop",
    "org.kde.kcalc.desktop", "org.kde.kclock.desktop", "org.kde.kweather.desktop",
    "org.kde.discover.desktop", "systemsettings.desktop", "org.kde.plasma-systemmonitor.desktop",
    "org.keepassxc.KeePassXC.desktop"
]);
dock.addWidget("org.kde.milou");                               // search
dock.addWidget("org.kde.plasma.marginsseparator");
var tasks = dock.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
// Madz Silk 2.0: a calm dock with only the everyday essentials (macOS-style).
// Everything else lives in Start / Spotlight, so the dock never feels crowded.
tasks.writeConfig("launchers", [
    "applications:org.kde.dolphin.desktop",
    "applications:firefox-esr.desktop",
    "applications:madz-nexus.desktop",
    "applications:madz-jarvis.desktop",
    "applications:madz-terminal.desktop",
    "applications:madz-editor.desktop",
    "applications:thunderbird.desktop",
    "applications:madz-phone.desktop",
    "applications:libreoffice-writer.desktop",
    "applications:org.kde.elisa.desktop",
    "applications:org.kde.discover.desktop",
    "applications:systemsettings.desktop",
    "applications:madz-easy.desktop"
]);
tasks.writeConfig("iconSpacing", "1");
tasks.writeConfig("maxStripes", "1");
tasks.writeConfig("indicateAudioStreams", "true");
dock.addWidget("org.kde.plasma.marginsseparator");
var trash = dock.addWidget("org.kde.plasma.trash");            // Trash at the end, like macOS

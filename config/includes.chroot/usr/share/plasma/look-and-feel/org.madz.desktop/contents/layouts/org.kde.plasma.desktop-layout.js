// Madz OS layout "Glass": macOS-style top menu bar + floating glass dock,
// with a Windows 11 style Start menu and search at the left of the dock.
// Animated "Madz Live" wallpaper by default; static aurora image kept as fallback
// (switch in System Settings > Wallpaper > Madz OS / Image if a GPU is weak).
var wp = "file:///usr/share/wallpapers/MadzOS/contents/images/3840x2160.png";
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

// ---- floating glass dock (macOS) with Start + search (Windows 11)
var dock = new Panel();
dock.location = "bottom";
dock.height = Math.round(gridUnit * 3.4);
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
    "madz-hub.desktop", "madz-spotlight.desktop", "madz-terminal.desktop", "madz-editor.desktop", "madz-security-console.desktop", "madz-hackpad.desktop", "madz-vpn.desktop", "madz-phone.desktop", "madz-voice.desktop", "firefox-esr.desktop", "org.kde.dolphin.desktop", "madz-jarvis.desktop",
    "madz-hub.desktop", "madz-control.desktop", "madz-widgets.desktop", "madz-spotlight.desktop", "madz-terminal.desktop", "madz-editor.desktop", "madz-security-console.desktop", "madz-hackpad.desktop", "madz-vpn.desktop", "madz-voice.desktop", "firefox-esr.desktop", "org.kde.dolphin.desktop", "madz-jarvis.desktop",
    "madz-vision.desktop", "madz-theme.desktop", "madz-timemachine.desktop", "madz-mesh.desktop", "madz-android.desktop", "madz-faceunlock.desktop",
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
tasks.writeConfig("launchers", [
    "applications:org.kde.dolphin.desktop",
    "applications:firefox-esr.desktop",
    "applications:madz-hub.desktop",
    "applications:madz-spotlight.desktop",
    "applications:madz-terminal.desktop",
    "applications:madz-editor.desktop",
    "applications:madz-jarvis.desktop",
    "applications:madz-security-console.desktop",
    "applications:madz-hackpad.desktop",
    "applications:madz-vpn.desktop",
    "applications:libreoffice-writer.desktop",
    "applications:thunderbird.desktop",
    "applications:org.kde.haruna.desktop",
    "applications:org.wireshark.Wireshark.desktop",
    "applications:madz-phone.desktop",
    "applications:org.kde.discover.desktop",
    "applications:systemsettings.desktop"
]);
tasks.writeConfig("iconSpacing", "2");
tasks.writeConfig("maxStripes", "1");
tasks.writeConfig("indicateAudioStreams", "true");
dock.addWidget("org.kde.plasma.marginsseparator");
var trash = dock.addWidget("org.kde.plasma.trash");            // Trash at the end, like macOS
